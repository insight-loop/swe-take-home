"""Distance between two component names.

    d = w * d_part + (1 - w) * d_location        (cosine distances, w = part_weight)

The part decides what goes on the van, so it dominates. The location separates same-named
parts in different assemblies (a pump seal is not a cylinder seal). A missing location is
"no evidence", not "different", so it contributes 0.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from .embedding import Embedder
from .model import ComponentName


def component_distance(
    a: Sequence[ComponentName],
    b: Sequence[ComponentName],
    embedder: Embedder,
    part_weight: float,
) -> np.ndarray:
    """``len(a) x len(b)`` matrix of distances in [0, 1]."""
    if not a or not b:
        return np.zeros((len(a), len(b)))
    d_part = 1.0 - embedder.embed([x.part for x in a]) @ embedder.embed([x.part for x in b]).T
    # "-" placeholders keep empty strings away from embedding APIs; those cells are masked below.
    d_loc = 1.0 - embedder.embed([x.location or "-" for x in a]) @ embedder.embed([x.location or "-" for x in b]).T
    both_known = np.outer([bool(x.location) for x in a], [bool(x.location) for x in b])
    d_loc = np.where(both_known, d_loc, 0.0)
    return np.clip(part_weight * d_part + (1.0 - part_weight) * d_loc, 0.0, 1.0)
