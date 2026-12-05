from __future__ import annotations

from pathlib import Path

import pytest

from diagnostic_assist.catalogue.build import CatalogueConfig
from diagnostic_assist.catalogue.embedding import CharNgramEmbedder
from diagnostic_assist.domain import Case, load_cases
from diagnostic_assist.extraction import CaseExtraction, LabelledCase, RecordedExtractor, label_case
from diagnostic_assist.parts import SkuPartCatalog
from diagnostic_assist.pipeline import STAND_IN_CONFIG, LabelRun, build_catalogues, label_cases

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def sample_cases() -> list[Case]:
    return load_cases(ROOT / "sample_cases.json")


@pytest.fixture(scope="session")
def parts(sample_cases: list[Case]) -> SkuPartCatalog:
    return SkuPartCatalog.from_cases(sample_cases)


@pytest.fixture(scope="session")
def extractor() -> RecordedExtractor:
    return RecordedExtractor(ROOT / "data" / "recorded_extractions.json")


@pytest.fixture(scope="session")
def sample_run(sample_cases, extractor, parts) -> LabelRun:
    return label_cases(sample_cases, extractor, parts)


@pytest.fixture(scope="session")
def embedder() -> CharNgramEmbedder:
    return CharNgramEmbedder()


@pytest.fixture(scope="session")
def config() -> CatalogueConfig:
    return STAND_IN_CONFIG


@pytest.fixture(scope="session")
def sample_catalogues(sample_run, embedder, parts, config):
    return build_catalogues(sample_run.labelled, embedder, parts, config, extractor_version="test")


def make_case(
    case_id: str,
    notes: str,
    parts_replaced: tuple[str, ...] = (),
    family: str = "Air Compressor CX",
    equipment_type: str = "CX-450",
    created_at: str = "2026-01-01T00:00:00Z",
) -> Case:
    return Case(
        case_id=case_id,
        equipment_family=family,
        equipment_type=equipment_type,
        created_at=created_at,
        language="en",
        customer_description="Machine has a problem.",
        technician_notes=notes,
        parts_replaced=list(parts_replaced),
        resolution_text=None,
    )


def make_extraction(
    part: str | None,
    evidence: str = "",
    location: str = "",
    outcome: str = "fixed",
    root_cause_parts: tuple[str, ...] = (),
    observations: tuple[dict, ...] = (),
    repair_action: str = "replace",
) -> CaseExtraction:
    root_cause = (
        {"part": part, "location": location, "failure_mode": "failed_unspecified", "evidence": evidence}
        if part
        else None
    )
    return CaseExtraction.model_validate(
        {
            "outcome": outcome,
            "root_cause": root_cause,
            "root_cause_parts": list(root_cause_parts),
            "repair_action": repair_action,
            "observations": list(observations),
            "symptom_summary_en": "Machine has a problem.",
        }
    )


def labelled(
    case_id: str,
    part: str,
    skus: tuple[str, ...] = (),
    location: str = "",
    family: str = "Air Compressor CX",
    parts_catalog: SkuPartCatalog | None = None,
) -> LabelledCase:
    """A valid, fixed case whose notes literally contain the evidence."""
    evidence = f"{part} failed"
    case = make_case(case_id, notes=f"Found {evidence}. Replaced.", parts_replaced=skus, family=family)
    catalog = parts_catalog or SkuPartCatalog(model_tokens={"CX", "450", "CX450"})
    return label_case(case, make_extraction(part, evidence, location, root_cause_parts=skus), catalog)
