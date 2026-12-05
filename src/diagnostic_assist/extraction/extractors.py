"""Extractors: turn one ``Case`` into one ``CaseExtraction``.

Three implementations, one interface:

* ``BedrockExtractor`` - the daily path (~500 cases/day), one synchronous Converse call per
  case with a forced tool call so the output is schema-shaped. Written, not exercised here:
  there are no AWS credentials in this repo.
* ``bedrock_batch_record`` - the backfill path. 100k cases go through Bedrock batch inference
  (JSONL in S3, half the on-demand price, results within a day) using the same prompt and schema.
* ``RecordedExtractor`` - replays stored responses. Used for the sample data and in tests,
  the way an HTTP cassette is used.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Protocol

from pydantic import ValidationError

from ..domain import Case
from .prompt import PROMPT_VERSION, SYSTEM_PROMPT, TOOL_DESCRIPTION, TOOL_NAME, render_case
from .schema import CaseExtraction


class ExtractionError(RuntimeError):
    """The model returned nothing usable. The case is queued for retry, never silently dropped."""


class Extractor(Protocol):
    version: str

    def extract(self, case: Case) -> CaseExtraction: ...


def _tool_schema() -> dict[str, Any]:
    return CaseExtraction.model_json_schema()


def _parse(case: Case, tool_input: dict[str, Any]) -> CaseExtraction:
    try:
        return CaseExtraction.model_validate(tool_input)
    except ValidationError as exc:
        raise ExtractionError(f"{case.case_id}: output failed schema validation: {exc}") from exc


class BedrockExtractor:
    """Synchronous extraction through the Bedrock Converse API.

    ``client`` is a ``boto3.client("bedrock-runtime", region_name="eu-central-1")``. Use a
    small, fast model: the task is reading and classifying, not reasoning, and ~500 cases a day
    costs cents. Temperature 0 so that a re-run of the same prompt version is comparable.
    Throttling and retries are handled by botocore's adaptive retry mode configured on the client.
    """

    def __init__(self, client: Any, model_id: str) -> None:
        self._client = client
        self._model_id = model_id
        self.version = f"{model_id}|{PROMPT_VERSION}"

    def extract(self, case: Case) -> CaseExtraction:
        response = self._client.converse(
            modelId=self._model_id,
            system=[{"text": SYSTEM_PROMPT}],
            messages=[{"role": "user", "content": [{"text": render_case(case)}]}],
            toolConfig={
                "tools": [
                    {
                        "toolSpec": {
                            "name": TOOL_NAME,
                            "description": TOOL_DESCRIPTION,
                            "inputSchema": {"json": _tool_schema()},
                        }
                    }
                ],
                "toolChoice": {"tool": {"name": TOOL_NAME}},
            },
            inferenceConfig={"temperature": 0.0, "maxTokens": 1024},
        )
        for block in response["output"]["message"]["content"]:
            if "toolUse" in block:
                return _parse(case, block["toolUse"]["input"])
        raise ExtractionError(f"{case.case_id}: model did not call {TOOL_NAME}")


def bedrock_batch_record(case: Case, max_tokens: int = 1024) -> dict[str, Any]:
    """One JSONL line for a Bedrock batch-inference job (Anthropic model input format).

    Results come back keyed by ``recordId`` and are parsed with the same ``_parse`` path
    (see ``parse_batch_output``), so backfill and daily labels go through identical validation.
    """
    return {
        "recordId": case.case_id,
        "modelInput": {
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": max_tokens,
            "temperature": 0.0,
            "system": SYSTEM_PROMPT,
            "messages": [{"role": "user", "content": render_case(case)}],
            "tools": [{"name": TOOL_NAME, "description": TOOL_DESCRIPTION, "input_schema": _tool_schema()}],
            "tool_choice": {"type": "tool", "name": TOOL_NAME},
        },
    }


def parse_batch_output(case: Case, record: dict[str, Any]) -> CaseExtraction:
    """Parse one line of batch output for ``case``."""
    if "error" in record:
        raise ExtractionError(f"{case.case_id}: batch record failed: {record['error']}")
    for block in record["modelOutput"]["content"]:
        if block.get("type") == "tool_use":
            return _parse(case, block["input"])
    raise ExtractionError(f"{case.case_id}: model did not call {TOOL_NAME}")


class RecordedExtractor:
    """Replays stored model responses keyed by ``case_id``.

    The file holds tool inputs exactly as the model would return them. For the sample they
    were written to match what ``SYSTEM_PROMPT`` asks for; once Bedrock is wired up, they are
    replaced by real recorded responses, which then also serve as regression fixtures for prompt
    changes.
    """

    def __init__(self, path: str | Path, version: str = f"recorded|{PROMPT_VERSION}") -> None:
        self._responses: dict[str, dict[str, Any]] = json.loads(Path(path).read_text(encoding="utf-8"))
        self.version = version

    def extract(self, case: Case) -> CaseExtraction:
        try:
            tool_input = self._responses[case.case_id]
        except KeyError:
            raise ExtractionError(f"{case.case_id}: no recorded response") from None
        return _parse(case, tool_input)
