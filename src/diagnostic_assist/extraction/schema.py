"""What the LLM must return for one closed case.

The field descriptions are sent to the model as the tool's input schema, so they are written
as instructions. Two design choices matter downstream:

* ``failure_mode`` is a closed vocabulary (a model classifies into a short list reliably);
  ``part`` and ``location`` are open text, because nobody has a component list for every
  machine. The catalogue builder canonicalises components; it never has to canonicalise
  failure modes.
* There is no self-reported confidence field. LLM confidence is not calibrated, so labels are
  weighted by deterministic checks in ``validate.py`` instead.
"""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


class Outcome(str, Enum):
    FIXED = "fixed"
    TEMPORARY_FIX = "temporary_fix"
    NO_FAULT_FOUND = "no_fault_found"
    REPLACED_WITHOUT_DIAGNOSIS = "replaced_without_diagnosis"
    NON_TECHNICAL = "non_technical"
    UNCLEAR = "unclear"


#: Outcomes for which a root cause may be recorded.
OUTCOMES_WITH_CAUSE = frozenset({Outcome.FIXED, Outcome.TEMPORARY_FIX})


class FailureMode(str, Enum):
    WORN = "worn"
    MECHANICAL_DAMAGE = "mechanical_damage"
    LEAKING = "leaking"
    BLOCKED = "blocked"
    LOOSE_OR_CORRODED_CONNECTION = "loose_or_corroded_connection"
    ELECTRICAL_OPEN = "electrical_open"
    ELECTRICAL_SHORT = "electrical_short"
    NO_OUTPUT = "no_output"
    LOW_LEVEL = "low_level"
    OUT_OF_ADJUSTMENT = "out_of_adjustment"
    SOFTWARE = "software"
    FAILED_UNSPECIFIED = "failed_unspecified"


class RepairAction(str, Enum):
    REPLACE = "replace"
    REPAIR = "repair"
    CLEAN = "clean"
    ADJUST = "adjust"
    TIGHTEN = "tighten"
    RECHARGE = "recharge"
    RESET = "reset"
    NONE = "none"


class RootCause(BaseModel):
    """The failed component, split into *what it is* and *where it sits*.

    One string ("boom cylinder rod seal") makes any text embedding over-weight the shared
    location: on the sample, "boom cylinder seal" lands closer to "boom cylinder" (a cylinder
    replacement) than to "boom cylinder rod seal" (a seal kit). Splitting lets the catalogue
    weight the part above the location.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    part: str = Field(
        min_length=2,
        max_length=60,
        description=(
            "The failed part itself: English, lowercase, singular, generic, the most specific "
            "part the technician acted on ('main contactor', 'rod seal', 'valve plate', not "
            "'electrical system'). No part numbers."
        ),
    )
    location: str = Field(
        default="",
        max_length=60,
        description=(
            "The assembly or line the part belongs to ('boom cylinder', 'suction line', "
            "'condenser water pump'), in English. No cylinder or position numbers. Empty if the "
            "case does not say."
        ),
    )
    failure_mode: FailureMode = Field(description="How the component failed.")
    evidence: str = Field(
        min_length=3,
        max_length=200,
        description=(
            "The sentence from technician_notes or resolution_text that states the cause, copied "
            "verbatim in its original language. Never translate or paraphrase this field."
        ),
    )

    @property
    def display_name(self) -> str:
        return f"{self.part} ({self.location})" if self.location else self.part


class Observation(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    check: str = Field(description="What was checked or measured, in generic English ('battery voltage').")
    finding: str = Field(description="What was found, in English ('8.4 V, flat').")
    evidence: str = Field(description="The words in the notes this comes from, copied verbatim.")


class CaseExtraction(BaseModel):
    """The model's reading of one case. ``case_id`` is attached by the caller, not the model."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    outcome: Outcome = Field(
        description=(
            "fixed: a fault was found and repaired on this visit. temporary_fix: a fault was "
            "found or suspected but not properly repaired (stop-gap, part ordered, rebook). "
            "no_fault_found: the fault could not be reproduced. replaced_without_diagnosis: a "
            "whole unit or assembly was swapped without finding the failed component. "
            "non_technical: billing, scheduling, complaints. unclear: the record does not say."
        )
    )
    root_cause: RootCause | None = Field(
        description="Required for fixed; allowed for temporary_fix (the suspected cause); null otherwise."
    )
    root_cause_parts: tuple[str, ...] = Field(
        default=(),
        description=(
            "The SKUs from parts_replaced that replace the root-cause component. Exclude "
            "consumables (refrigerant, oil, sealant) and whole-unit swaps. Empty if none."
        ),
    )
    repair_action: RepairAction
    observations: tuple[Observation, ...] = Field(
        default=(),
        description=(
            "Diagnostic checks the technician reports before the repair, with their result. "
            "Skip post-repair verification ('ran 30 min OK'). Only what the notes state."
        ),
    )
    symptom_summary_en: str = Field(
        description=(
            "customer_description restated in plain English with shorthand expanded "
            "('hyd. lk' -> 'hydraulic leak'). Symptoms only; do not mention the cause."
        )
    )
