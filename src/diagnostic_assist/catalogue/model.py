"""The cause catalogue: the units every probability in the product is expressed in."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict


class ReviewKind(str, Enum):
    """Places where the builder's decision was close, or where its two signals disagreed."""

    NEAR_MERGE = "near_merge"                    # merged on name similarity, just inside the threshold
    NEAR_SPLIT = "near_split"                    # kept apart on name similarity, just outside it
    PARTS_FORCED_SPLIT = "parts_forced_split"    # names say same cause, parts say different
    PARTS_FORCED_MERGE = "parts_forced_merge"    # parts say same cause, names say different
    CONSTRAINT_CONFLICT = "constraint_conflict"  # shared parts chain together cases with disjoint parts


class ComponentName(BaseModel):
    """A folded (part, location) pair, the unit names are compared in."""

    model_config = ConfigDict(frozen=True)

    part: str
    location: str = ""

    @property
    def display(self) -> str:
        return f"{self.part} ({self.location})" if self.location else self.part


class Cause(BaseModel):
    model_config = ConfigDict(frozen=True)

    cause_id: str
    family: str
    name: str
    aliases: tuple[ComponentName, ...]
    part_classes: tuple[str, ...]
    support: float                       # sum of label weights
    n_cases: int
    support_by_type: dict[str, float]    # lets the online path back off from type to family
    parts: dict[str, int]                # SKU -> cases where it fixed this cause (feeds the van list)
    failure_modes: dict[str, int]
    repair_actions: dict[str, int]
    case_ids: tuple[str, ...]
    status: Literal["proposed", "approved", "retired"] = "proposed"


class ReviewItem(BaseModel):
    model_config = ConfigDict(frozen=True)

    kind: ReviewKind
    subjects: tuple[str, ...]
    text_distance: float
    note: str


class ExcludedCase(BaseModel):
    model_config = ConfigDict(frozen=True)

    case_id: str
    outcome: str
    reasons: tuple[str, ...]


class FamilyCatalogue(BaseModel):
    model_config = ConfigDict(frozen=True)

    family: str
    built_at: datetime
    extractor_version: str
    embedder: str
    merge_threshold: float
    n_cases: int
    causes: tuple[Cause, ...]
    outcome_counts: dict[str, int]       # no_fault_found rate is shown to users separately
    excluded: tuple[ExcludedCase, ...]
    review: tuple[ReviewItem, ...]

    def cause_by_case(self) -> dict[str, str]:
        return {case_id: cause.cause_id for cause in self.causes for case_id in cause.case_ids}
