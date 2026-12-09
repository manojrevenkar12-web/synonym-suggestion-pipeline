"""Named random streams, so every design sees the same luck (common random numbers)."""

from __future__ import annotations

import hashlib

import numpy as np


def stream(seed: int, *keys: object) -> np.random.Generator:
    """A generator that depends only on the seed and the keys, never on call order."""
    text = "|".join([str(seed), *map(str, keys)])
    digest = hashlib.blake2b(text.encode(), digest_size=8).digest()
    return np.random.default_rng(int.from_bytes(digest, "little"))


def uniform(seed: int, *keys: object) -> float:
    return float(stream(seed, *keys).random())
