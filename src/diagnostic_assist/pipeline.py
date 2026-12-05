"""Where the component sits in the whole system, and the two ways it runs.

Offline backfill (once, then monthly rebuild)::

    load cases -> extract (Bedrock batch) -> validate/label -> build catalogue per family
      -> [human review of the review queue] -> publish catalogue            <- implemented
      -> index symptoms -> observation table -> fit posterior               <- stubs.py

Daily increment (~500 cases, nightly)::

    extract (Bedrock on-demand) -> validate/label -> assign to existing cause or pool
      -> [weekly: rebuild, carry IDs over, review only what changed]       <- implemented

Online (per keystroke-pause, p95 < 3 s): see ``stubs.cause_distribution`` and ``stubs.next_questions``.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime

from .catalogue.build import CatalogueConfig, build_family_catalogue
from .catalogue.embedding import CharNgramEmbedder, Embedder
from .catalogue.model import FamilyCatalogue
from .domain import Case
from .extraction.extractors import ExtractionError, Extractor
from .extraction.validate import LabelledCase, LabelPolicy, label_case
from .parts import PartCatalog

log = logging.getLogger(__name__)

#: Threshold and part weight for the offline stand-in embedder, set by the sweep in
#: ``diagnostic-assist evaluate --sweep`` on the sample. On 22 cases that is a smoke test, not a
#: tuning: production re-tunes both on the technician-labelled gold set for the real embedder.
STAND_IN_CONFIG = CatalogueConfig(embedder_name=CharNgramEmbedder.name, merge_threshold=0.45, part_weight=0.7)


@dataclass(frozen=True)
class LabelRun:
    labelled: tuple[LabelledCase, ...]
    failed: tuple[tuple[str, str], ...]  # (case_id, error): retried next run, alarmed if it grows

    @property
    def usable_share(self) -> float:
        total = len(self.labelled) + len(self.failed)
        return sum(lc.has_cause for lc in self.labelled) / total if total else 0.0


def label_cases(
    cases: Iterable[Case],
    extractor: Extractor,
    parts: PartCatalog,
    policy: LabelPolicy = LabelPolicy(),
) -> LabelRun:
    labelled: list[LabelledCase] = []
    failed: list[tuple[str, str]] = []
    for case in cases:
        try:
            extraction = extractor.extract(case)
        except ExtractionError as exc:
            log.warning("extraction failed: %s", exc)
            failed.append((case.case_id, str(exc)))
            continue
        labelled.append(label_case(case, extraction, parts, policy))
    return LabelRun(tuple(labelled), tuple(failed))


def build_catalogues(
    labelled: Sequence[LabelledCase],
    embedder: Embedder,
    parts: PartCatalog,
    config: CatalogueConfig,
    extractor_version: str,
    built_at: datetime | None = None,
) -> dict[str, FamilyCatalogue]:
    families = sorted({lc.case.equipment_family for lc in labelled})
    return {
        family: build_family_catalogue(family, labelled, embedder, parts, config, extractor_version, built_at)
        for family in families
    }
