from conftest import make_case, make_extraction

from diagnostic_assist.extraction import IssueCode, label_case

NOTES = "No power to panel. Main contactor coil open. Swapped contactor, unit runs."


def codes(lc):
    return {issue.code for issue in lc.issues}


def test_grounded_fixed_case_gets_full_weight(parts):
    case = make_case("T-1", NOTES, ("CONTACTOR-M1",))
    lc = label_case(case, make_extraction("main contactor", "Main contactor coil open.", root_cause_parts=("CONTACTOR-M1",)), parts)
    assert lc.weight == 1.0 and lc.has_cause and not lc.issues


def test_invented_evidence_excludes_the_case(parts):
    case = make_case("T-2", NOTES, ("CONTACTOR-M1",))
    lc = label_case(case, make_extraction("main contactor", "Main contactor burnt out", root_cause_parts=("CONTACTOR-M1",)), parts)
    assert lc.weight == 0.0 and IssueCode.EVIDENCE_NOT_GROUNDED in codes(lc)


def test_evidence_from_customer_text_is_not_accepted(parts):
    # The customer said "oil"; the technician found condensate. Evidence must come from technician text.
    case = make_case("T-3", "Fluid was condensate, drain line was blocked.")
    case = case.model_copy(update={"customer_description": "Big oil leak from the hydraulic pump."})
    lc = label_case(case, make_extraction("hydraulic pump", "oil leak from the hydraulic pump"), parts)
    assert IssueCode.EVIDENCE_NOT_GROUNDED in codes(lc)


def test_sku_not_on_the_case_excludes_it(parts):
    case = make_case("T-4", NOTES, ("CONTACTOR-M1",))
    lc = label_case(case, make_extraction("main contactor", "Main contactor coil open.", root_cause_parts=("CONTACTOR-M2",)), parts)
    assert lc.weight == 0.0 and IssueCode.PART_NOT_ON_CASE in codes(lc)


def test_whole_unit_swap_is_never_a_cause(parts):
    notes = "Unit within warranty, swapped out complete unit per policy, did not strip down."
    case = make_case("T-5", notes, ("UNIT-CX450",))
    lc = label_case(case, make_extraction("compressor unit", "swapped out complete unit", root_cause_parts=("UNIT-CX450",)), parts)
    assert lc.weight == 0.0 and IssueCode.WHOLE_UNIT_AS_CAUSE in codes(lc)


def test_cause_on_a_non_technical_case_is_rejected(parts):
    case = make_case("T-6", "Not a technical issue. Main contactor coil open.")
    lc = label_case(case, make_extraction("main contactor", "Main contactor coil open", outcome="non_technical"), parts)
    assert lc.weight == 0.0 and IssueCode.OUTCOME_CAUSE_MISMATCH in codes(lc)


def test_temporary_fix_counts_half(parts):
    case = make_case("T-7", "temp fix w/ sealant, ordered seal kit, cust to rebook")
    lc = label_case(case, make_extraction("seal", "ordered seal kit", outcome="temporary_fix", repair_action="repair"), parts)
    assert lc.weight == 0.5 and lc.has_cause


def test_ungrounded_observation_is_dropped_but_case_kept(parts):
    observations = (
        {"check": "control panel power", "finding": "none", "evidence": "No power to panel."},
        {"check": "battery voltage", "finding": "12.6 V", "evidence": "Battery 12.6V"},
    )
    case = make_case("T-8", NOTES, ("CONTACTOR-M1",))
    extraction = make_extraction("main contactor", "Main contactor coil open.", root_cause_parts=("CONTACTOR-M1",), observations=observations)
    lc = label_case(case, extraction, parts)
    assert lc.weight == 1.0
    assert [o.check for o in lc.extraction.observations] == ["control panel power"]
    assert IssueCode.OBSERVATION_NOT_GROUNDED in codes(lc)


def test_every_recorded_sample_extraction_passes_validation(sample_run):
    assert not sample_run.failed
    assert all(not issue.excludes_case for lc in sample_run.labelled for issue in lc.issues)
