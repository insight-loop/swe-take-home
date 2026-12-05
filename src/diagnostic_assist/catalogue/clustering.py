"""Constrained average-linkage agglomerative clustering.

Why this algorithm and not the obvious ones:

* **k-means** needs k up front (we do not know how many causes a family has) and forces every
  rare cause into some big cluster.
* **HDBSCAN** marks low-density points as noise. Rare causes with two or three cases are
  exactly the ones a dispatcher cannot recall from memory; throwing them away defeats the point.
* **"Ask an LLM for the taxonomy"** does not fit 100k cases in a context window, is not
  reproducible, and cannot be updated incrementally with stable IDs.

Agglomerative clustering with a distance threshold keeps singletons as their own clusters,
needs no k, is deterministic, and its one knob (the threshold) means something a reviewer
can argue about: "how different may two names be and still be the same cause".

Constraints come from parts, which are more reliable than text:

* **must-link** - share a diagnostic part class -> same cause, whatever the names say.
  Applied first via union-find (transitive).
* **cannot-link** - both have diagnostic parts, and no class in common -> different causes,
  whatever the names say ("boom cylinder" vs "boom cylinder rod seal" need different parts on
  the van). Propagates as clusters merge.

Average linkage (UPGMA) rather than single linkage because single linkage chains:
A~B, B~C, so A~C, until one cause swallows its neighbours. Complete linkage is too strict for
names that vary in length ("valve plate" vs "compressor valve plate assembly").

Cost: O(m^3) worst case in numpy for m items. Here m = distinct (component, parts) signatures
per family, in the hundreds to low thousands -> seconds. Past ~10^4 switch to a nearest-neighbour-chain
implementation.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Merge:
    left: tuple[int, ...]
    right: tuple[int, ...]
    distance: float


@dataclass(frozen=True)
class Clustering:
    labels: np.ndarray                      # cluster index per item, 0..k-1
    merges: tuple[Merge, ...]               # threshold-driven merges, in order
    must_link_groups: tuple[tuple[int, ...], ...]  # groups formed by part constraints
    conflicts: tuple[tuple[int, int], ...]  # cannot-link pairs forced together by must-links

    @property
    def n_clusters(self) -> int:
        return int(self.labels.max()) + 1 if self.labels.size else 0

    def members(self, cluster: int) -> np.ndarray:
        return np.flatnonzero(self.labels == cluster)


class _UnionFind:
    def __init__(self, n: int) -> None:
        self.parent = list(range(n))

    def find(self, x: int) -> int:
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[max(ra, rb)] = min(ra, rb)


def constrained_average_linkage(
    distance: np.ndarray,
    threshold: float,
    must_link: Iterable[tuple[int, int]] = (),
    cannot_link: Iterable[tuple[int, int]] = (),
) -> Clustering:
    """Cluster items given a symmetric distance matrix.

    Merging stops when the closest allowed pair of clusters is farther apart than ``threshold``.
    If a must-link group contains a cannot-link pair, the must-link wins (a shared part is direct
    evidence; a differing part may just be a different revision) and the pair is reported in
    ``conflicts`` for review.
    """
    n = distance.shape[0]
    if n == 0:
        return Clustering(np.zeros(0, dtype=int), (), (), ())

    # 1. Must-links: union-find into initial groups.
    uf = _UnionFind(n)
    for a, b in must_link:
        uf.union(a, b)
    roots = sorted({uf.find(i) for i in range(n)})
    groups: list[list[int]] = [[i for i in range(n) if uf.find(i) == r] for r in roots]

    cannot = np.zeros((n, n), dtype=bool)
    for a, b in cannot_link:
        cannot[a, b] = cannot[b, a] = True
    conflicts = tuple(
        (a, b) for g in groups for i, a in enumerate(g) for b in g[i + 1 :] if cannot[a, b]
    )

    # 2. Group-level matrices: mean item distance (UPGMA), and "any cannot-link between them".
    m = len(groups)
    membership = np.zeros((m, n))
    for g, items in enumerate(groups):
        membership[g, items] = 1.0
    size = membership.sum(axis=1)
    dist = (membership @ distance @ membership.T) / np.outer(size, size)
    blocked = (membership @ cannot.astype(float) @ membership.T) > 0

    active = np.ones(m, dtype=bool)
    usable = np.where(blocked, np.inf, dist)
    np.fill_diagonal(usable, np.inf)

    # 3. Merge the closest allowed pair until nothing is within threshold.
    merges: list[Merge] = []
    while True:
        flat = int(np.argmin(usable))
        i, j = divmod(flat, m)
        d = usable[i, j]
        if not np.isfinite(d) or d > threshold:
            break
        i, j = min(i, j), max(i, j)
        merges.append(Merge(tuple(groups[i]), tuple(groups[j]), float(d)))

        # Lance-Williams update for average linkage.
        dist[i, :] = (size[i] * dist[i, :] + size[j] * dist[j, :]) / (size[i] + size[j])
        dist[:, i] = dist[i, :]
        blocked[i, :] |= blocked[j, :]
        blocked[:, i] = blocked[i, :]
        size[i] += size[j]
        groups[i].extend(groups[j])
        groups[j] = []
        active[j] = False

        usable[i, :] = np.where(blocked[i, :] | ~active, np.inf, dist[i, :])
        usable[:, i] = usable[i, :]
        usable[j, :] = np.inf
        usable[:, j] = np.inf
        usable[i, i] = np.inf

    labels = np.empty(n, dtype=int)
    for label, group in enumerate(g for g, alive in zip(groups, active) if alive):
        labels[group] = label
    must_link_groups = tuple(
        tuple(sorted(g)) for g in ([i for i in range(n) if uf.find(i) == r] for r in roots) if len(g) > 1
    )
    return Clustering(labels, tuple(merges), must_link_groups, conflicts)
