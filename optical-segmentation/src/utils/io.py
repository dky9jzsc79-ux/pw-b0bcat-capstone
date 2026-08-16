"""
Name: Mason Smith
Course: EE 4323 -- Digital Image Processing -- Final Project
Purpose: Shared filesystem and YAML helpers for the lunar hazard pipeline.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import yaml


def load_yaml(path: str | Path) -> dict[str, Any]:
    """Load a YAML config file into a dict."""
    with open(path, "r") as f:
        return yaml.safe_load(f)


def write_json(obj: Any, path: str | Path) -> None:
    """Write `obj` as pretty JSON to `path`, creating parent dirs."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w") as f:
        json.dump(obj, f, indent=2, sort_keys=True)


def read_json(path: str | Path) -> Any:
    with open(path, "r") as f:
        return json.load(f)


def ensure_dir(path: str | Path) -> Path:
    p = Path(path)
    p.mkdir(parents=True, exist_ok=True)
    return p


def project_root() -> Path:
    """Return the project root (parent of `src/`)."""
    return Path(__file__).resolve().parents[2]
