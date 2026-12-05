import pytest

from diagnostic_assist.parts import PartRole, SkuPartCatalog, diagnostic_classes
from diagnostic_assist.text import evidence_coverage, fold


def test_fold_treats_umlaut_and_transliteration_alike():
    assert fold("Hauptschütz defekt!") == fold("Hauptschuetz defekt") == "hauptschuetz defekt"
    assert fold("Vérin rayé") == "verin raye"


def test_verbatim_evidence_is_fully_covered():
    source = "No power to panel. Main contactor coil open. Swapped contactor, unit runs."
    assert evidence_coverage("Main contactor coil open.", source) == 1.0


def test_small_typo_still_counts_as_grounded():
    source = "Ground strap at frame was loose, heavy corrosion."
    assert evidence_coverage("Ground strap at the frame was loose, heavy corrosion", source) >= 0.9


@pytest.mark.parametrize(
    "invented",
    [
        "Main contactor burnt out",                  # real subject, invented finding
        "Alternator not charging",                   # nothing to do with this case
        "Main contactor coil open, alternator weak",  # real clause with an invented one appended
    ],
)
def test_invented_evidence_is_not_grounded(invented):
    source = "No power to panel. Main contactor coil open. Swapped contactor, unit runs."
    assert evidence_coverage(invented, source) < 0.9


@pytest.mark.parametrize(
    ("sku", "expected"),
    [
        ("SEALKIT-BC-120", "SEALKIT-BC"),   # type suffix dropped
        ("ALT-450", "ALT"),                 # model number dropped
        ("UNIT-CX450", "UNIT"),
        ("VALVEPLATE-CX", "VALVEPLATE"),    # family code dropped
        ("CONTACTOR-M1", "CONTACTOR-M1"),   # M1 is a different contactor from M2: kept
        ("FITTING-22MM", "FITTING-22MM"),   # size matters: kept
    ],
)
def test_part_class(sample_cases, sku, expected):
    assert SkuPartCatalog.from_cases(sample_cases).part_class(sku) == expected


def test_consumables_and_unit_swaps_cannot_tie_causes(parts):
    assert parts.role("REFRIG-R410A") is PartRole.CONSUMABLE
    assert parts.role("UNIT-CX450") is PartRole.WHOLE_UNIT
    assert diagnostic_classes(parts, ["SCHRADER-SUC", "REFRIG-R410A"]) == {"SCHRADER-SUC"}
