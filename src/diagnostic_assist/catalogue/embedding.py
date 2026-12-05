"""Text embeddings for component names.

The catalogue builder only ever embeds short English component names produced by extraction
("main contactor", "condenser water pump seal"), because extraction has already translated
"Hauptschuetz" and "piastra valvole". That keeps the embedding problem small, but not trivial:
"conrod bearing" and "connecting rod bearing" must be close, "condenser" and "condensate" must not.

The merge threshold is only meaningful for the embedder it was tuned with, so every catalogue
records ``Embedder.name`` and the build refuses a config tuned for a different one.
"""

from __future__ import annotations

import json
import math
import re
import zlib
from collections import Counter
from collections.abc import Sequence
from typing import Any, Protocol

import numpy as np


class Embedder(Protocol):
    name: str

    def embed(self, texts: Sequence[str]) -> np.ndarray:
        """Return one L2-normalised row per text."""
        ...


def _l2_normalise(matrix: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    return matrix / np.where(norms == 0, 1.0, norms)


class CharNgramEmbedder:
    """Deterministic, dependency-free stand-in: hashed character 3-5-grams plus whole words.

    Measures spelling overlap, not meaning, so it fails exactly where a semantic model is
    needed ("condenser" vs "condensate" look alike). Good enough to exercise the pipeline and
    tests offline; the review queue on the sample shows where it is weak.
    """

    name = "char-ngram-3-5+words/4096"

    def __init__(self, dim: int = 4096, word_weight: float = 2.0) -> None:
        self._dim = dim
        self._word_weight = word_weight

    def _features(self, text: str) -> Counter[str]:
        clean = " ".join(re.findall(r"[a-z0-9]+", text.lower()))
        padded = f" {clean} "
        feats: Counter[str] = Counter()
        for n in (3, 4, 5):
            feats.update(f"c:{padded[i:i + n]}" for i in range(len(padded) - n + 1))
        for word in clean.split():
            feats[f"w:{word}"] += self._word_weight
        return feats

    def embed(self, texts: Sequence[str]) -> np.ndarray:
        matrix = np.zeros((len(texts), self._dim), dtype=np.float32)
        for row, text in enumerate(texts):
            for feature, count in self._features(text).items():
                # crc32, not hash(): Python's hash is salted per process.
                matrix[row, zlib.crc32(feature.encode()) % self._dim] += 1.0 + math.log(count)
        return _l2_normalise(matrix)


class BedrockEmbedder:
    """Production embedder: Cohere Embed v4 on Bedrock (in-region in eu-west-1).

    Not exercised here. ``input_type="clustering"`` for catalogue building; the online path
    embeds customer descriptions with ``search_query`` / ``search_document`` instead.
    """

    BATCH = 96  # Cohere's per-request text limit

    def __init__(self, client: Any, model_id: str = "cohere.embed-v4:0", input_type: str = "clustering") -> None:
        self._client = client
        self._model_id = model_id
        self._input_type = input_type
        self.name = f"{model_id}/{input_type}"

    def embed(self, texts: Sequence[str]) -> np.ndarray:
        rows: list[list[float]] = []
        for start in range(0, len(texts), self.BATCH):
            body = {
                "texts": list(texts[start : start + self.BATCH]),
                "input_type": self._input_type,
                "embedding_types": ["float"],
            }
            response = self._client.invoke_model(modelId=self._model_id, body=json.dumps(body))
            rows.extend(json.loads(response["body"].read())["embeddings"]["float"])
        return _l2_normalise(np.asarray(rows, dtype=np.float32))
