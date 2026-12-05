"""Build one equipment family's cause catalogue from labelled cases.

Steps:

1. Keep cases with a usable cause label (``LabelledCase.has_cause``).
2. Group them into *signatures*: identical (folded part, folded location, diagnostic part
   classes). 100k cases collapse to a few thousand signatures, which is what makes O(m^2) fine.
3. Distance between signatures: ``component_distance`` (part-weighted name distance).
4. Constraints from part classes: shared class -> must-link, disjoint classes -> cannot-link.
5. ``constrained_average_linkage``; each cluster is one cause.
6. Review queue: every merge or split that was close, and every place where names and parts
   disagreed.

Clusters are per family, not global: "won't start" on a compressor and on an aerial platform
share no causes, and the dispatcher always knows the family. Equipment *types* inside a family
share most components, so types are pooled and ``support_by_type`` keeps the split. That is how
a type with 30 cases still gets a usable catalogue.

A cause is a *component*, not (component, failure mode). What a cause has to decide is which
part goes on the van and what the technician checks first. "Hauptschuetz defekt" (unspecified)
and "coil open" are the same cause; splitting on failure mode would split them. Failure mode is
kept as a distribution on the cause.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime

import numpy as np

from ..extraction.schema import Outcome
from ..extraction.validate import LabelledCase
from ..parts import PartCatalog, diagnostic_classes
from ..text import fold, slug
from .clustering import Clustering, constrained_average_linkage
from .distance import component_distance
from .embedding import Embedder
from .model import Cause, ComponentName, ExcludedCase, FamilyCatalogue, ReviewItem, ReviewKind


_NO_CAUSE_REASON = {
    Outcome.FIXED: "fixed, but no cause recorded",
    Outcome.TEMPORARY_FIX: "temporary fix, no suspected cause",
    Outcome.NO_FAULT_FOUND: "no fault found: counts towards the family's no-fault-found rate, not a cause",
    Outcome.REPLACED_WITHOUT_DIAGNOSIS: "whole unit swapped without diagnosis: the failed component is unknown",
    Outcome.NON_TECHNICAL: "not a technical case",
    Outcome.UNCLEAR: "the record does not say what was wrong",
}


@dataclass(frozen=True)
class CatalogueConfig:
    """Clustering knobs. Both numbers belong to one embedder and are tuned on the gold set.

    Tuning maximises B-cubed F0.5, which weights precision (not over-merging) above recall.
    An over-split shows up on screen as two near-identical causes, which users and reviewers
    notice and which still point at the same part. An over-merge silently hides a distinction,
    and can put the wrong part on the van.
    """

    embedder_name: str
    merge_threshold: float
    part_weight: float = 0.7
    review_margin: float = 0.08


@dataclass
class Signature:
    name: ComponentName
    part_classes: frozenset[str]
    cases: list[LabelledCase] = field(default_factory=list)

    @property
    def weight(self) -> float:
        return sum(lc.weight for lc in self.cases)


def component_name(lc: LabelledCase) -> ComponentName:
    cause = lc.extraction.root_cause
    if cause is None:
        raise ValueError(f"{lc.case.case_id} has no root cause")
    return ComponentName(part=fold(cause.part), location=fold(cause.location))


def build_family_catalogue(
    family: str,
    labelled: Sequence[LabelledCase],
    embedder: Embedder,
    parts: PartCatalog,
    config: CatalogueConfig,
    extractor_version: str,
    built_at: datetime | None = None,
) -> FamilyCatalogue:
    if embedder.name != config.embedder_name:
        raise ValueError(
            f"threshold {config.merge_threshold} was tuned for {config.embedder_name!r}, "
            f"not {embedder.name!r}; re-tune on the gold set before building"
        )

    in_family = [lc for lc in labelled if lc.case.equipment_family == family]
    signatures = _signatures([lc for lc in in_family if lc.has_cause], parts)
    names = [s.name for s in signatures]
    distance = component_distance(names, names, embedder, config.part_weight)
    must_link, cannot_link = _part_constraints(signatures)
    clustering = constrained_average_linkage(distance, config.merge_threshold, must_link, cannot_link)

    return FamilyCatalogue(
        family=family,
        built_at=built_at or datetime.now().astimezone(),
        extractor_version=extractor_version,
        embedder=embedder.name,
        merge_threshold=config.merge_threshold,
        n_cases=len(in_family),
        causes=_causes(family, signatures, clustering),
        outcome_counts=dict(Counter(lc.extraction.outcome.value for lc in in_family)),
        excluded=tuple(
            ExcludedCase(
                case_id=lc.case.case_id,
                outcome=lc.extraction.outcome.value,
                reasons=tuple(i.detail for i in lc.issues if i.excludes_case)
                or (_NO_CAUSE_REASON[lc.extraction.outcome],),
            )
            for lc in in_family
            if not lc.has_cause
        ),
        review=_review(signatures, clustering, distance, cannot_link, config),
    )


def _signatures(usable: Sequence[LabelledCase], parts: PartCatalog) -> list[Signature]:
    by_key: dict[tuple[ComponentName, frozenset[str]], Signature] = {}
    for lc in usable:
        name = component_name(lc)
        classes = diagnostic_classes(parts, lc.extraction.root_cause_parts)
        by_key.setdefault((name, classes), Signature(name, classes)).cases.append(lc)
    return sorted(by_key.values(), key=lambda s: (s.name.part, s.name.location, sorted(s.part_classes)))


def _part_constraints(signatures: Sequence[Signature]) -> tuple[list[tuple[int, int]], list[tuple[int, int]]]:
    by_class: dict[str, list[int]] = defaultdict(list)
    for idx, sig in enumerate(signatures):
        for cls in sig.part_classes:
            by_class[cls].append(idx)
    must = [(members[0], other) for members in by_class.values() for other in members[1:]]
    cannot = [
        (i, j)
        for i, a in enumerate(signatures)
        for j in range(i + 1, len(signatures))
        if a.part_classes and signatures[j].part_classes and not a.part_classes & signatures[j].part_classes
    ]
    return must, cannot


def _causes(family: str, signatures: Sequence[Signature], clustering: Clustering) -> tuple[Cause, ...]:
    causes: list[Cause] = []
    used_ids: set[str] = set()
    for label in range(clustering.n_clusters):
        members = [signatures[i] for i in clustering.members(label)]
        cases = [lc for sig in members for lc in sig.cases]
        name = max(members, key=lambda s: (s.weight, -len(s.name.display))).name.display
        part_classes = sorted(set().union(*(sig.part_classes for sig in members)))

        cause_id = f"{slug(family)}/{slug(name)}"
        if cause_id in used_ids:  # same name kept apart by parts: disambiguate by part class
            cause_id = f"{cause_id}--{slug(part_classes[0]) if part_classes else 'no-part'}"
        used_ids.add(cause_id)

        by_type: Counter[str] = Counter()
        for lc in cases:
            by_type[lc.case.equipment_type] += lc.weight
        causes.append(
            Cause(
                cause_id=cause_id,
                family=family,
                name=name,
                aliases=tuple(sorted({sig.name for sig in members}, key=lambda n: n.display)),
                part_classes=tuple(part_classes),
                support=round(sum(lc.weight for lc in cases), 3),
                n_cases=len(cases),
                support_by_type=dict(by_type),
                parts=dict(Counter(sku for lc in cases for sku in lc.extraction.root_cause_parts)),
                failure_modes=dict(Counter(lc.extraction.root_cause.failure_mode.value for lc in cases)),  # type: ignore[union-attr]
                repair_actions=dict(Counter(lc.extraction.repair_action.value for lc in cases)),
                case_ids=tuple(sorted(lc.case.case_id for lc in cases)),
            )
        )
    return tuple(sorted(causes, key=lambda c: (-c.support, c.cause_id)))


def _review(
    signatures: Sequence[Signature],
    clustering: Clustering,
    distance: np.ndarray,
    cannot_link: Sequence[tuple[int, int]],
    config: CatalogueConfig,
) -> tuple[ReviewItem, ...]:
    t, margin = config.merge_threshold, config.review_margin
    items: list[ReviewItem] = []

    def subjects(indices: Sequence[int]) -> tuple[str, ...]:
        return tuple(sorted({signatures[i].name.display for i in indices}))

    for merge in clustering.merges:
        if merge.distance > t - margin:
            items.append(
                ReviewItem(
                    kind=ReviewKind.NEAR_MERGE,
                    subjects=subjects(merge.left) + subjects(merge.right),
                    text_distance=round(merge.distance, 3),
                    note=f"merged at {merge.distance:.2f}, threshold {t:.2f}",
                )
            )

    for group in clustering.must_link_groups:
        d = float(distance[np.ix_(group, group)][np.triu_indices(len(group), k=1)].mean())
        if d > t:
            items.append(
                ReviewItem(
                    kind=ReviewKind.PARTS_FORCED_MERGE,
                    subjects=subjects(group),
                    text_distance=round(d, 3),
                    note="same part class, dissimilar names: check the part is not generic",
                )
            )

    for a, b in clustering.conflicts:
        items.append(
            ReviewItem(
                kind=ReviewKind.CONSTRAINT_CONFLICT,
                subjects=subjects([a, b]),
                text_distance=round(float(distance[a, b]), 3),
                note="disjoint parts, but chained together through a third case's parts",
            )
        )

    cannot = np.zeros(distance.shape, dtype=bool)
    for a, b in cannot_link:
        cannot[a, b] = cannot[b, a] = True
    k = clustering.n_clusters
    for ca in range(k):
        ma = clustering.members(ca)
        for cb in range(ca + 1, k):
            mb = clustering.members(cb)
            d = float(distance[np.ix_(ma, mb)].mean())
            blocked = bool(cannot[np.ix_(ma, mb)].any())
            if blocked and d <= t:
                kind, note = ReviewKind.PARTS_FORCED_SPLIT, "similar names, different parts"
            elif not blocked and t < d <= t + margin:
                kind, note = ReviewKind.NEAR_SPLIT, f"kept apart at {d:.2f}, threshold {t:.2f}"
            else:
                continue
            items.append(ReviewItem(kind=kind, subjects=subjects(ma) + subjects(mb), text_distance=round(d, 3), note=note))

    return tuple(sorted(items, key=lambda i: (i.kind.value, i.text_distance)))
