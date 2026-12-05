from datetime import datetime, timezone

from conftest import labelled

from diagnostic_assist.catalogue.assign import CauseAssigner
from diagnostic_assist.catalogue.build import build_family_catalogue
from diagnostic_assist.catalogue.versioning import carry_over_ids
from diagnostic_assist.parts import SkuPartCatalog

CX = "Air Compressor CX"
PARTS = SkuPartCatalog(model_tokens={"CX", "450", "CX450"})
WHEN = datetime(2026, 12, 1, tzinfo=timezone.utc)


def build(cases, embedder, config):
    return build_family_catalogue(CX, cases, embedder, PARTS, config, "v", WHEN)


def test_shared_part_wins_over_name(embedder, config):
    catalogue = build([labelled("A", "main contactor", ("CONTACTOR-M1",))], embedder, config)
    # Extraction named it differently, but the SKU is the same.
    [a] = CauseAssigner(catalogue, embedder, PARTS, config).assign_all([labelled("N", "power relay", ("CONTACTOR-M1",))])
    assert a.cause_id == catalogue.causes[0].cause_id and a.reason == "shared part class"


def test_close_name_without_parts_is_assigned(embedder, config):
    catalogue = build([labelled("A", "ground strap", location="frame")], embedder, config)
    [a] = CauseAssigner(catalogue, embedder, PARTS, config).assign_all([labelled("N", "ground strap", location="chassis")])
    assert a.cause_id == catalogue.causes[0].cause_id and a.reason == "nearest name"


def test_unfamiliar_cause_is_pooled_not_forced(embedder, config):
    catalogue = build([labelled("A", "main contactor", ("CONTACTOR-M1",))], embedder, config)
    [a] = CauseAssigner(catalogue, embedder, PARTS, config).assign_all([labelled("N", "connecting rod bearing")])
    assert a.cause_id is None and "pooled" in a.reason


def test_conflicting_parts_block_a_close_name(embedder, config):
    catalogue = build([labelled("A", "main contactor", ("CONTACTOR-M1",))], embedder, config)
    [a] = CauseAssigner(catalogue, embedder, PARTS, config).assign_all([labelled("N", "main contactor", ("CONTACTOR-M2",))])
    assert a.cause_id is None


def test_ids_survive_a_rebuild_that_renames_a_cause(embedder, config):
    v1 = build([labelled("A", "valve plate", ("VALVEPLATE-CX",))], embedder, config)
    # Two new cases call it "compressor valve plate", so the display name (and provisional ID) changes.
    v2 = build(
        [
            labelled("A", "valve plate", ("VALVEPLATE-CX",)),
            labelled("B", "compressor valve plate", ("VALVEPLATE-CX",)),
            labelled("C", "compressor valve plate", ("VALVEPLATE-CX",)),
        ],
        embedder,
        config,
    )
    assert v2.causes[0].cause_id != v1.causes[0].cause_id
    carried, report = carry_over_ids(v1, v2)
    assert carried.causes[0].cause_id == v1.causes[0].cause_id
    assert not report.new and not report.retired


def test_retired_ids_are_never_reused(embedder, config):
    v1 = build([labelled("A", "main contactor", ("CONTACTOR-M1",))], embedder, config)
    # Case A drops out (e.g. failed re-validation); a different contactor shows up under the same name.
    v2 = build([labelled("B", "main contactor", ("CONTACTOR-M2",))], embedder, config)
    carried, report = carry_over_ids(v1, v2)
    old_id = v1.causes[0].cause_id
    assert report.retired == (old_id,)
    assert carried.causes[0].cause_id == f"{old_id}-2"  # same slug, but not the retired ID
