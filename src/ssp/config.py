"""Loads the YAML files in configs/. Code paths that decide outcomes read their numbers from here."""

from __future__ import annotations

import os
from functools import cache
from pathlib import Path
from typing import Any

import yaml

# The repository root in a checkout; set SSP_ROOT where the package is installed elsewhere.
ROOT = Path(os.environ.get("SSP_ROOT", Path(__file__).resolve().parents[2]))


def repo_path(*parts: str) -> Path:
    return ROOT.joinpath(*parts)


@cache
def load(name: str) -> dict[str, Any]:
    with repo_path("configs", f"{name}.yml").open() as fh:
        return yaml.safe_load(fh)


def store() -> dict[str, Any]:
    return load("store")


def pipeline() -> dict[str, Any]:
    return load("pipeline")


def design(name: str) -> dict[str, Any]:
    designs = pipeline()["designs"]
    if name not in designs:
        raise KeyError(f"unknown design {name}; known: {', '.join(designs)}")
    return designs[name]
