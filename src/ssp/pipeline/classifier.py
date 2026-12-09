"""The synonym-type classifier: none, two-way, or one-way in either direction.

Trained on other stores' candidates labelled by past merchant decisions (accepted, declined, type
changed), which are sometimes wrong; `label_noise` in configs/pipeline.yml sets how often.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier

from ssp.pipeline.features import CLASSES


@dataclass
class TypeModel:
    model: HistGradientBoostingClassifier
    classes: list[str]

    def proba(self, X: np.ndarray) -> np.ndarray:
        """Probabilities in CLASSES order (a class missing from training gets zero)."""
        p = self.model.predict_proba(X)
        out = np.zeros((len(X), len(CLASSES)))
        for j, c in enumerate(self.model.classes_):
            out[:, CLASSES.index(c)] = p[:, j]
        return out


def train(X: np.ndarray, labels: list[str], cfg: dict[str, Any], seed: int) -> TypeModel:
    c = cfg["classifier"]
    rng = np.random.default_rng(seed)
    noisy = list(labels)
    for i in range(len(noisy)):
        if rng.random() < c["label_noise"]:
            noisy[i] = CLASSES[int(rng.integers(len(CLASSES)))]
    model = HistGradientBoostingClassifier(random_state=seed, **c["model"])
    model.fit(X, noisy)
    return TypeModel(model, list(model.classes_))
