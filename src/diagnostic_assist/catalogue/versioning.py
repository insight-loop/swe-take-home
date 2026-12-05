"""Keep cause IDs stable across rebuilds.

Everything downstream points at cause IDs: technicians' confirmed causes, the gold set, the
observation table, calibration data and dashboards. A rebuild that renames
``.../main-contactor`` to ``.../main-contactor--contactor-m1`` breaks all of them silently.

Each new cause inherits the ID of the previous cause it overlaps most, measured as Jaccard
overlap on member cases, *restricted to cases that existed in the previous build* (otherwise
a cause that doubled in size would look like a different cause). Matching is greedy, one-to-one,
best overlap first. A previous ID that is not inherited is retired and never reused: a reused ID
would make old feedback point at a different cause.
"""

from __future__ import annotations

from dataclasses import dataclass

from .model import Cause, FamilyCatalogue


@dataclass(frozen=True)
class IdCarryOver:
    kept: dict[str, str]          # provisional id in the new build -> inherited id
    new: tuple[str, ...]
    retired: tuple[str, ...]


def carry_over_ids(
    previous: FamilyCatalogue,
    current: FamilyCatalogue,
    min_overlap: float = 0.5,
) -> tuple[FamilyCatalogue, IdCarryOver]:
    old_universe = {case_id for cause in previous.causes for case_id in cause.case_ids}
    candidates: list[tuple[float, str, Cause]] = []
    for new in current.causes:
        seen_before = set(new.case_ids) & old_universe
        for old in previous.causes:
            union = seen_before | set(old.case_ids)
            overlap = len(seen_before & set(old.case_ids)) / len(union) if union else 0.0
            if overlap >= min_overlap:
                candidates.append((overlap, new.cause_id, old))

    inherited: dict[str, Cause] = {}
    taken: set[str] = set()
    for _, new_id, old in sorted(candidates, key=lambda c: (-c[0], c[1], c[2].cause_id)):
        if new_id not in inherited and old.cause_id not in taken:
            inherited[new_id] = old
            taken.add(old.cause_id)

    reserved = {cause.cause_id for cause in previous.causes}
    used: set[str] = set(taken)
    causes: list[Cause] = []
    new_ids: list[str] = []
    for cause in current.causes:
        if cause.cause_id in inherited:
            old = inherited[cause.cause_id]
            causes.append(cause.model_copy(update={"cause_id": old.cause_id, "status": old.status}))
            continue
        fresh, n = cause.cause_id, 2
        while fresh in reserved or fresh in used:
            fresh, n = f"{cause.cause_id}-{n}", n + 1
        used.add(fresh)
        new_ids.append(fresh)
        causes.append(cause.model_copy(update={"cause_id": fresh, "status": "proposed"}))

    report = IdCarryOver(
        kept={new_id: old.cause_id for new_id, old in inherited.items()},
        new=tuple(new_ids),
        retired=tuple(sorted(reserved - taken)),
    )
    return current.model_copy(update={"causes": tuple(causes)}), report
