"""Deterministic checks on an extraction, and the weight a case gets as a training label.

The LLM reads; these checks decide whether to believe it. Each check targets a specific way
the extraction can be quietly wrong:

=============================  ==============================================================
Check                          Catches
=============================  ==============================================================
evidence grounding             an invented or paraphrased cause sentence
root_cause_parts on the case   an invented SKU (SKUs tie causes together, so one bad SKU can
                               merge two causes)
whole unit as root cause       "replaced compressor unit" labelled as a compressor fault
outcome / cause consistency    a cause attached to a billing case, or a "fixed" case with none
observation grounding          an invented check result (dropped, case kept)
=============================  ==============================================================

A failing case is excluded (weight 0) and listed with its reasons, never silently dropped:
the exclusion rate per family is itself a monitored number (see docs/02-design-note.md).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from ..domain import Case
from ..parts import PartCatalog, PartRole
from ..text import evidence_coverage
from .schema import OUTCOMES_WITH_CAUSE, CaseExtraction, Outcome


class IssueCode(str, Enum):
    EVIDENCE_NOT_GROUNDED = "evidence_not_grounded"
    PART_NOT_ON_CASE = "part_not_on_case"
    WHOLE_UNIT_AS_CAUSE = "whole_unit_as_cause"
    OUTCOME_CAUSE_MISMATCH = "outcome_cause_mismatch"
    OBSERVATION_NOT_GROUNDED = "observation_not_grounded"


@dataclass(frozen=True)
class Issue:
    code: IssueCode
    detail: str
    excludes_case: bool


@dataclass(frozen=True)
class LabelPolicy:
    """How much one case counts towards cause statistics.

    ``weight_temporary_fix`` is 0.5, not 0: temporary fixes are exactly the visits that failed
    first-time fix, so dropping them would bias the catalogue towards causes that are easy to
    fix on the spot. Not 1 either, because the cause is the technician's suspicion, not a
    confirmed repair. The value is a starting point, to be checked on the gold set.
    """

    weight_fixed: float = 1.0
    weight_temporary_fix: float = 0.5
    min_evidence_coverage: float = 0.9


@dataclass(frozen=True)
class LabelledCase:
    case: Case
    extraction: CaseExtraction
    weight: float
    issues: tuple[Issue, ...] = field(default=())

    @property
    def has_cause(self) -> bool:
        return self.weight > 0 and self.extraction.root_cause is not None


def label_case(
    case: Case,
    extraction: CaseExtraction,
    parts: PartCatalog,
    policy: LabelPolicy = LabelPolicy(),
) -> LabelledCase:
    """Validate ``extraction`` against ``case`` and assign its label weight."""
    issues: list[Issue] = []
    cause = extraction.root_cause

    needs_cause = extraction.outcome is Outcome.FIXED
    forbids_cause = extraction.outcome not in OUTCOMES_WITH_CAUSE
    if (needs_cause and cause is None) or (forbids_cause and cause is not None):
        issues.append(
            Issue(
                IssueCode.OUTCOME_CAUSE_MISMATCH,
                f"outcome={extraction.outcome.value} with root_cause={'set' if cause else 'null'}",
                excludes_case=True,
            )
        )

    if cause is not None:
        coverage = evidence_coverage(cause.evidence, case.diagnosis_text)
        if coverage < policy.min_evidence_coverage:
            issues.append(
                Issue(
                    IssueCode.EVIDENCE_NOT_GROUNDED,
                    f"only {coverage:.0%} of {cause.evidence!r} found in technician text",
                    excludes_case=True,
                )
            )

    unknown = [sku for sku in extraction.root_cause_parts if sku.upper() not in case.parts_replaced]
    if unknown:
        issues.append(
            Issue(IssueCode.PART_NOT_ON_CASE, f"{unknown} not in parts_replaced", excludes_case=True)
        )

    units = [sku for sku in extraction.root_cause_parts if parts.role(sku) is PartRole.WHOLE_UNIT]
    if units:
        issues.append(
            Issue(
                IssueCode.WHOLE_UNIT_AS_CAUSE,
                f"{units} is a whole-unit swap; the failed component is unknown",
                excludes_case=True,
            )
        )

    ungrounded = [
        obs.check
        for obs in extraction.observations
        if evidence_coverage(obs.evidence, case.diagnosis_text) < policy.min_evidence_coverage
    ]
    if ungrounded:
        issues.append(
            Issue(IssueCode.OBSERVATION_NOT_GROUNDED, f"dropped observations {ungrounded}", excludes_case=False)
        )
        extraction = extraction.model_copy(
            update={
                "observations": tuple(o for o in extraction.observations if o.check not in ungrounded)
            }
        )

    return LabelledCase(case, extraction, _weight(extraction, issues, policy), tuple(issues))


def _weight(extraction: CaseExtraction, issues: list[Issue], policy: LabelPolicy) -> float:
    if extraction.root_cause is None or any(issue.excludes_case for issue in issues):
        return 0.0
    if extraction.outcome is Outcome.FIXED:
        return policy.weight_fixed
    if extraction.outcome is Outcome.TEMPORARY_FIX:
        return policy.weight_temporary_fix
    return 0.0
