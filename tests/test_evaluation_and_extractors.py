import json

import pytest
from pydantic import ValidationError

from diagnostic_assist.evaluation import b_cubed, evaluate, load_gold
from diagnostic_assist.extraction import BedrockExtractor, CaseExtraction, ExtractionError
from diagnostic_assist.extraction.extractors import bedrock_batch_record, parse_batch_output
from diagnostic_assist.extraction.prompt import TOOL_NAME

from conftest import ROOT


def test_b_cubed_perfect():
    assert b_cubed({"a": "x", "b": "x", "c": "y"}, {"a": "1", "b": "1", "c": "2"}).f() == 1.0


def test_b_cubed_over_merge_costs_precision_not_recall():
    result = b_cubed({"a": "x", "b": "x", "c": "x"}, {"a": "1", "b": "1", "c": "2"})
    assert result.recall == 1.0
    assert result.precision == pytest.approx((2 / 3 + 2 / 3 + 1 / 3) / 3)


def test_b_cubed_over_split_costs_recall_not_precision():
    result = b_cubed({"a": "x", "b": "y"}, {"a": "1", "b": "1"})
    assert result.precision == 1.0 and result.recall == 0.5


def test_sample_against_gold(sample_run, sample_catalogues):
    report = evaluate(sample_run.labelled, sample_catalogues, load_gold(ROOT / "data" / "gold_causes.json"))
    assert report.outcome_accuracy == 1.0
    assert report.clustering.f(0.5) == 1.0


def test_unknown_failure_mode_is_rejected():
    with pytest.raises(ValidationError):
        CaseExtraction.model_validate(
            {
                "outcome": "fixed",
                "root_cause": {"part": "x", "failure_mode": "exploded", "evidence": "abc"},
                "repair_action": "replace",
                "symptom_summary_en": "s",
            }
        )


class FakeBedrock:
    def __init__(self, tool_input):
        self.tool_input = tool_input
        self.request = None

    def converse(self, **request):
        self.request = request
        return {"output": {"message": {"content": [{"toolUse": {"name": TOOL_NAME, "input": self.tool_input}}]}}}


def test_bedrock_extractor_forces_the_tool_and_parses(sample_cases):
    recorded = json.loads((ROOT / "data" / "recorded_extractions.json").read_text())
    client = FakeBedrock(recorded["C-48211"])
    extraction = BedrockExtractor(client, "eu.anthropic.small-model").extract(sample_cases[0])
    assert extraction.root_cause.part == "main contactor"
    assert client.request["toolConfig"]["toolChoice"] == {"tool": {"name": TOOL_NAME}}
    assert client.request["inferenceConfig"]["temperature"] == 0.0


def test_bedrock_extractor_rejects_schema_violations(sample_cases):
    with pytest.raises(ExtractionError):
        BedrockExtractor(FakeBedrock({"outcome": "fixed"}), "m").extract(sample_cases[0])


def test_batch_record_round_trip(sample_cases):
    case = sample_cases[0]
    record = bedrock_batch_record(case)
    assert record["recordId"] == case.case_id
    assert case.case_id not in json.dumps(record["modelInput"])  # the model never sees IDs
    recorded = json.loads((ROOT / "data" / "recorded_extractions.json").read_text())
    output = {"modelOutput": {"content": [{"type": "tool_use", "name": TOOL_NAME, "input": recorded[case.case_id]}]}}
    assert parse_batch_output(case, output).outcome.value == "fixed"
