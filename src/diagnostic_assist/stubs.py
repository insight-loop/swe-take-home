"""Stages of the full system that are designed but not built here.

Signatures are the intended ones; each body says what the real implementation does and how.
They all consume the catalogue built by this package, which is why the catalogue was built first.
See docs/02-design-note.md for the reasoning.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Literal

from .catalogue.embedding import Embedder
from .catalogue.model import FamilyCatalogue
from .extraction.validate import LabelledCase


@dataclass(frozen=True)
class CauseProbability:
    cause_id: str
    name: str
    probability: float | None      # None when evidence is too thin to show a number
    support_cases: int             # "based on N similar cases"
    parts: Mapping[str, float]     # SKU -> P(part used | cause), from Cause.parts


@dataclass(frozen=True)
class CauseDistribution:
    family: str
    causes: tuple[CauseProbability, ...]
    other: float                   # mass for "something not in the catalogue"
    no_fault_found_rate: float     # shown apart: it is an outcome of the visit, not a cause
    effective_sample_size: float
    similar_cases: tuple[str, ...] # shown as evidence, with their resolution text


@dataclass(frozen=True)
class Question:
    observation_id: str
    text: str
    audience: Literal["dispatcher", "technician"]
    expected_information_gain_bits: float
    minutes: float


@dataclass(frozen=True)
class PosteriorParams:
    k: int
    temperature: float             # tau
    prior_strength: float          # alpha
    same_type_boost: float         # beta
    catalogue_versions: Mapping[str, str]


def extract_error_codes(text: str, family: str) -> frozenset[str]:
    """Normalise error codes per family: 'E-207', 'err 207', 'E207' -> 'E207'; 'LP-01' -> 'LP01'.

    Real: one regex set per family, built from the OEM code lists, and unit-tested against
    every code seen in the corpus. Deterministic on purpose: the same function runs on the
    historical cases and on the live query, so a code match means the same thing in both. A
    shared code is a hard retrieval boost, because it is stronger evidence than any embedding
    similarity (C-48899, C-49266 and C-49437 all carry 207 in three spellings).
    """
    raise NotImplementedError("see docstring")


def index_symptoms(labelled: Sequence[LabelledCase], embedder: Embedder) -> None:
    """Make every labelled case findable by its symptom.

    Real: for each case with a usable cause label, embed ``customer_description`` as written
    and ``extraction.symptom_summary_en`` (Cohere Embed v4, ``input_type=search_document``),
    and upsert ``(case_id, family, equipment_type, created_at, cause_id, label_weight,
    error_codes, vec_raw, vec_norm)`` into the ``case_symptom`` table in Aurora PostgreSQL
    with pgvector. Two vectors so that the fast path (raw query vs raw history) and the deep
    path (LLM-normalised query vs normalised history) compare like with like. Only the
    symptom side is embedded: the technician's notes describe the cause, and the live query
    never has them.
    """
    raise NotImplementedError("see docstring")


def build_observation_table(labelled: Sequence[LabelledCase], catalogues: Mapping[str, FamilyCatalogue]) -> None:
    """Turn extracted technician checks into askable questions with P(answer | cause).

    Real: canonicalise ``Observation.check`` strings per family with the same constrained
    clustering used for components (they are short English phrases too) into observation_ids.
    Count findings per cause, which gives P(finding | cause) with Beta(1, 1) smoothing towards
    the family-wide rate. Each observation is tagged once, by an LLM and then a senior
    technician, with who can answer it (customer on the phone, or technician on site), the
    question wording in DE/EN/FR/IT, and minutes to perform. Expect this table to be thin at
    first, because notes record what was notable, not every check made. It fills up from the
    structured answers the product logs.
    """
    raise NotImplementedError("see docstring")


def fit_posterior(labelled: Sequence[LabelledCase], split: date) -> PosteriorParams:
    """Fit the four knobs of ``cause_distribution`` on cases closed after ``split``.

    Real: grid search over k in {20, 50, 100}, tau, alpha, beta, minimising log loss of
    the labelled cause_id on a time-based split (train on everything before ``split``, score
    the 8 weeks after). A random split would leak rebooked visits of the same fault across
    train and test. Then check calibration with a reliability curve per family; if expected
    calibration error is above 0.05, add a per-family temperature on top.
    """
    raise NotImplementedError("see docstring")


def cause_distribution(
    description: str,
    family: str,
    equipment_type: str,
    answers: Mapping[str, str] = {},
) -> CauseDistribution:
    """The fast path. Target: first answer on screen in under 1.5 s at p95.

    Real:
    1. ``extract_error_codes`` (~1 ms) and embed the description (Bedrock, ~150 ms).
    2. Top k=50 neighbours within ``family`` from pgvector: an exact scan while a family is
       under ~50k rows, HNSW with iterative scan above that. Union with cases that share an
       error code.
    3. Similarity-weighted vote, shrunk towards the family prior:
           p(c) ∝ Σ_i exp(s_i / tau) · w_i · beta^[type_i == type] · 1[c_i == c] + alpha · prior_family(c)
       where w_i is the label weight, and "other" receives alpha · prior_other.
    4. Naive-Bayes update with any answers: p(c | answers) ∝ p(c) · Π P(answer | c).
    5. Kish effective sample size of the weights; below 8, show the ranking without numbers.
       At n=8, a 30 % estimate carries about ±16 points of standard error. Below that the
       number is noise dressed up as precision. Otherwise round to 5 %.
    """
    raise NotImplementedError("see docstring")


def next_questions(
    distribution: CauseDistribution,
    audience: Literal["dispatcher", "technician"],
    asked: Sequence[str] = (),
    limit: int = 3,
) -> tuple[Question, ...]:
    """Rank the questions that would most change the distribution.

    Real: for each unasked observation answerable by ``audience``, compute expected entropy
    reduction of the cause distribution, using P(answer | cause) from the observation table
    (classic decision-theoretic troubleshooting, Heckerman, Breese and Rommelse 1995). For
    technicians, divide by minutes to perform, so a 1-minute voltage check beats a 30-minute
    teardown that is only slightly more informative. No LLM call: question wording is
    stored, so this is a few ms.
    """
    raise NotImplementedError("see docstring")
