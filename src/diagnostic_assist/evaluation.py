"""Measure the catalogue against human labels.

Three questions, three numbers:

* Did extraction read the outcome right?              -> ``outcome_accuracy``
* Did we use the right cases as cause labels?         -> ``label_precision`` / ``label_recall``
* Did cases with the same cause end up together,
  and cases with different causes apart?              -> B-cubed precision / recall

B-cubed (Bagga & Baldwin, 1998) is computed per case and averaged, so a big cause and a rare
cause count per case and not per cluster. It also needs no mapping between our cluster IDs and
the labellers' names, because only "same cause / different cause" between pairs of cases matters.
"""

from __future__ import annotations

import json
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from .catalogue.build import CatalogueConfig
from .catalogue.embedding import Embedder
from .catalogue.model import FamilyCatalogue
from .extraction.validate import LabelledCase
from .parts import PartCatalog
from .pipeline import build_catalogues


@dataclass(frozen=True)
class GoldLabel:
    outcome: str
    cause: str | None


def load_gold(path: str | Path) -> dict[str, GoldLabel]:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    return {case_id: GoldLabel(item["outcome"], item.get("cause")) for case_id, item in raw["labels"].items()}


@dataclass(frozen=True)
class BCubed:
    precision: float
    recall: float
    n: int

    def f(self, beta: float = 1.0) -> float:
        p, r = self.precision, self.recall
        return (1 + beta**2) * p * r / (beta**2 * p + r) if p + r else 0.0


def b_cubed(predicted: Mapping[str, str], gold: Mapping[str, str]) -> BCubed:
    """B-cubed over the items present in both mappings (item -> cluster label)."""
    items = sorted(predicted.keys() & gold.keys())
    if not items:
        return BCubed(0.0, 0.0, 0)
    pred_members: dict[str, set[str]] = defaultdict(set)
    gold_members: dict[str, set[str]] = defaultdict(set)
    for item in items:
        pred_members[predicted[item]].add(item)
        gold_members[gold[item]].add(item)
    precision = recall = 0.0
    for item in items:
        same_pred, same_gold = pred_members[predicted[item]], gold_members[gold[item]]
        both = len(same_pred & same_gold)
        precision += both / len(same_pred)
        recall += both / len(same_gold)
    return BCubed(precision / len(items), recall / len(items), len(items))


@dataclass(frozen=True)
class EvaluationReport:
    outcome_accuracy: float
    label_precision: float
    label_recall: float
    clustering: BCubed
    per_family: dict[str, BCubed]


def evaluate(
    labelled: Sequence[LabelledCase],
    catalogues: Mapping[str, FamilyCatalogue],
    gold: Mapping[str, GoldLabel],
) -> EvaluationReport:
    scored = [lc for lc in labelled if lc.case.case_id in gold]
    outcome_hits = sum(lc.extraction.outcome.value == gold[lc.case.case_id].outcome for lc in scored)

    used = {lc.case.case_id for lc in scored if lc.has_cause}
    truly_caused = {lc.case.case_id for lc in scored if gold[lc.case.case_id].cause}
    family_of = {lc.case.case_id: lc.case.equipment_family for lc in scored}

    predicted: dict[str, str] = {}
    for catalogue in catalogues.values():
        predicted.update(catalogue.cause_by_case())
    # Prefix gold names with the family: clusters never cross families, and "seal" on a
    # chiller is not "seal" on an aerial platform.
    gold_cause = {cid: f"{family_of[cid]}::{gold[cid].cause}" for cid in truly_caused}

    per_family = {
        family: b_cubed(
            {c: k for c, k in predicted.items() if family_of.get(c) == family},
            {c: k for c, k in gold_cause.items() if family_of[c] == family},
        )
        for family in sorted(set(family_of.values()))
    }
    return EvaluationReport(
        outcome_accuracy=outcome_hits / len(scored) if scored else 0.0,
        label_precision=len(used & truly_caused) / len(used) if used else 0.0,
        label_recall=len(used & truly_caused) / len(truly_caused) if truly_caused else 0.0,
        clustering=b_cubed(predicted, gold_cause),
        per_family=per_family,
    )


def sweep(
    labelled: Sequence[LabelledCase],
    gold: Mapping[str, GoldLabel],
    embedder: Embedder,
    parts: PartCatalog,
    thresholds: Iterable[float],
    part_weights: Iterable[float],
) -> list[tuple[float, float, BCubed]]:
    """Grid over (threshold, part_weight) -> B-cubed. Pick the setting that maximises F0.5,
    taking the middle of a plateau rather than its edge when several settings tie."""
    rows = []
    for weight in part_weights:
        for threshold in thresholds:
            config = CatalogueConfig(embedder.name, merge_threshold=threshold, part_weight=weight)
            catalogues = build_catalogues(labelled, embedder, parts, config, extractor_version="sweep")
            rows.append((threshold, weight, evaluate(labelled, catalogues, gold).clustering))
    return rows
