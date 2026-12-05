"""Nightly path: place newly closed cases into the current catalogue without re-clustering.

Re-clustering 100k cases every night would reshuffle causes under users' feet and invalidate
the technicians' confirmed-cause feedback. Instead, each new case is attached to an existing
cause with the same rules the builder used (shared part class first, then name distance under
the same threshold). Anything that does not fit is pooled; the weekly rebuild turns the pool
into proposed new causes, which go through review before they are shown to anyone.

The share of pooled cases per family is a drift signal: a new equipment type, a new failure
pattern, or an extraction prompt that stopped working all show up there first.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from ..extraction.validate import LabelledCase
from ..parts import PartCatalog, diagnostic_classes
from .build import CatalogueConfig, component_name
from .distance import component_distance
from .embedding import Embedder
from .model import FamilyCatalogue


@dataclass(frozen=True)
class Assignment:
    case_id: str
    cause_id: str | None
    distance: float | None
    reason: str


class CauseAssigner:
    def __init__(
        self,
        catalogue: FamilyCatalogue,
        embedder: Embedder,
        parts: PartCatalog,
        config: CatalogueConfig,
    ) -> None:
        if embedder.name != catalogue.embedder:
            raise ValueError(f"catalogue built with {catalogue.embedder!r}, got {embedder.name!r}")
        self._catalogue = catalogue
        self._embedder = embedder
        self._parts = parts
        self._config = config
        self._aliases = [alias for cause in catalogue.causes for alias in cause.aliases]
        self._owner = np.array([i for i, cause in enumerate(catalogue.causes) for _ in cause.aliases], dtype=int)

    def assign_all(self, labelled: Sequence[LabelledCase]) -> list[Assignment]:
        for lc in labelled:
            if lc.case.equipment_family != self._catalogue.family:
                raise ValueError(f"{lc.case.case_id} is not in {self._catalogue.family}")
        usable = [lc for lc in labelled if lc.has_cause]
        alias_distance = component_distance(
            [component_name(lc) for lc in usable], self._aliases, self._embedder, self._config.part_weight
        )
        result = {
            lc.case.case_id: Assignment(lc.case.case_id, None, None, f"no usable cause ({lc.extraction.outcome.value})")
            for lc in labelled
            if not lc.has_cause
        }
        for row, lc in zip(alias_distance, usable):
            result[lc.case.case_id] = self._assign_one(lc, row)
        return [result[lc.case.case_id] for lc in labelled]

    def _assign_one(self, lc: LabelledCase, alias_distance: np.ndarray) -> Assignment:
        causes = self._catalogue.causes
        case_id = lc.case.case_id
        if not causes:
            return Assignment(case_id, None, None, "empty catalogue: pooled")

        # Average linkage to each cause, as in the builder.
        distance = np.array([alias_distance[self._owner == i].mean() for i in range(len(causes))])
        classes = diagnostic_classes(self._parts, lc.extraction.root_cause_parts)
        shares = np.array([bool(classes & set(c.part_classes)) for c in causes])
        conflicts = np.array([bool(classes) and bool(c.part_classes) and not s for c, s in zip(causes, shares)])

        if shares.any():
            best = int(np.argmin(np.where(shares, distance, np.inf)))
            return Assignment(case_id, causes[best].cause_id, float(distance[best]), "shared part class")

        allowed = np.where(conflicts, np.inf, distance)
        best = int(np.argmin(allowed))
        if allowed[best] <= self._config.merge_threshold:
            return Assignment(case_id, causes[best].cause_id, float(allowed[best]), "nearest name")
        nearest = float(allowed[best]) if np.isfinite(allowed[best]) else None
        return Assignment(case_id, None, nearest, "no cause within threshold: pooled for weekly rebuild")
