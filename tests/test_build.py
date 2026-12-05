from datetime import datetime, timezone

import pytest
from conftest import labelled

from diagnostic_assist.catalogue.build import CatalogueConfig, build_family_catalogue, component_name
from diagnostic_assist.catalogue.distance import component_distance
from diagnostic_assist.catalogue.model import ReviewKind
from diagnostic_assist.parts import SkuPartCatalog

CX, AP, CH = "Air Compressor CX", "Aerial Platform AP", "Water Chiller CH"
PARTS = SkuPartCatalog(model_tokens={"CX", "450", "CX450"})


def cause_of(catalogues, family, case_id):
    return catalogues[family].cause_by_case()[case_id]


# --- On the sample -------------------------------------------------------------------------


def test_same_cause_across_languages(sample_catalogues):
    # "Main contactor coil open" (EN) and "Hauptschuetz defekt" (DE).
    assert cause_of(sample_catalogues, CX, "C-48211") == cause_of(sample_catalogues, CX, "C-48377")
    # "Valve plate worn" (EN) and "Piastra valvole usurata" (IT).
    assert cause_of(sample_catalogues, CX, "C-48899") == cause_of(sample_catalogues, CX, "C-49266")


def test_same_cause_across_types_and_names(sample_catalogues):
    # "mechanical seal" on a CH-350 and "seal" on a CH-200, tied by the shared part class.
    cause_id = cause_of(sample_catalogues, CH, "C-49511")
    assert cause_of(sample_catalogues, CH, "C-49590") == cause_id
    cause = next(c for c in sample_catalogues[CH].causes if c.cause_id == cause_id)
    assert cause.support_by_type == {"CH-350": 1.0, "CH-200": 1.0}


def test_seal_kit_and_cylinder_replacement_stay_apart(sample_catalogues):
    assert cause_of(sample_catalogues, AP, "C-48604") != cause_of(sample_catalogues, AP, "C-48755")


def test_temporary_fix_joins_the_seal_cause_at_half_weight(sample_catalogues):
    seal = cause_of(sample_catalogues, AP, "C-48604")
    assert cause_of(sample_catalogues, AP, "C-48801") == seal
    assert next(c for c in sample_catalogues[AP].causes if c.cause_id == seal).support == 1.5


def test_different_parts_on_the_same_assembly_stay_apart(sample_catalogues):
    # Valve plate assembly vs a single reed: different part on the van.
    assert cause_of(sample_catalogues, CX, "C-48899") != cause_of(sample_catalogues, CX, "C-49437")


def test_non_diagnoses_are_excluded_with_a_reason(sample_catalogues):
    excluded = {e.case_id: e for e in sample_catalogues[CX].excluded}
    assert set(excluded) == {"C-49118", "C-49203", "C-49301"}
    assert "no-fault-found rate" in excluded["C-49301"].reasons[0]
    assert sample_catalogues[CX].outcome_counts["no_fault_found"] == 1


def test_build_is_deterministic(sample_run, embedder, parts, config):
    when = datetime(2026, 12, 1, tzinfo=timezone.utc)
    first = build_family_catalogue(CX, sample_run.labelled, embedder, parts, config, "v", when)
    second = build_family_catalogue(CX, sample_run.labelled, embedder, parts, config, "v", when)
    assert first.model_dump_json() == second.model_dump_json()


def test_refuses_a_threshold_tuned_for_another_embedder(sample_run, embedder, parts):
    other = CatalogueConfig(embedder_name="cohere.embed-v4:0/clustering", merge_threshold=0.3)
    with pytest.raises(ValueError, match="re-tune"):
        build_family_catalogue(CX, sample_run.labelled, embedder, parts, other, "v")


# --- Review queue, on constructed cases -----------------------------------------------------


def kinds(catalogue):
    return {item.kind for item in catalogue.review}


def test_similar_names_with_different_parts_are_flagged(embedder, config):
    cases = [labelled("A", "main contactor", ("CONTACTOR-M1",)), labelled("B", "main contactor", ("CONTACTOR-M2",))]
    catalogue = build_family_catalogue(CX, cases, embedder, PARTS, config, "v")
    assert len(catalogue.causes) == 2
    assert len({c.cause_id for c in catalogue.causes}) == 2
    assert ReviewKind.PARTS_FORCED_SPLIT in kinds(catalogue)


def test_shared_part_with_dissimilar_names_is_flagged(embedder, config):
    cases = [labelled("A", "battery", ("BATT-95AH",)), labelled("B", "alternator", ("BATT-95AH",))]
    catalogue = build_family_catalogue(CX, cases, embedder, PARTS, config, "v")
    assert len(catalogue.causes) == 1
    assert ReviewKind.PARTS_FORCED_MERGE in kinds(catalogue)


def test_chained_parts_conflict_is_flagged(embedder, config):
    cases = [
        labelled("A", "main contactor", ("CONTACTOR-M1",)),
        labelled("B", "main contactor", ("CONTACTOR-M1", "FUSE-F1")),
        labelled("C", "main fuse", ("FUSE-F1",)),
    ]
    catalogue = build_family_catalogue(CX, cases, embedder, PARTS, config, "v")
    assert ReviewKind.CONSTRAINT_CONFLICT in kinds(catalogue)


@pytest.mark.parametrize(("offset", "expected"), [(+0.01, ReviewKind.NEAR_MERGE), (-0.01, ReviewKind.NEAR_SPLIT)])
def test_decisions_close_to_the_threshold_are_flagged(embedder, offset, expected):
    cases = [labelled("A", "valve plate"), labelled("B", "reed valve")]
    d = float(component_distance([component_name(cases[0])], [component_name(cases[1])], embedder, 0.7)[0, 0])
    config = CatalogueConfig(embedder.name, merge_threshold=d + offset, part_weight=0.7)
    catalogue = build_family_catalogue(CX, cases, embedder, PARTS, config, "v")
    assert expected in kinds(catalogue)
