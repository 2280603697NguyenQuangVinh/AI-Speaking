"""
benchmarks/datasets.py

Load benchmark case files from `benchmarks/cases/` and resolve shared paths.
Kept dependency-free.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

BENCH_DIR = Path(__file__).resolve().parent
CASES_DIR = BENCH_DIR / "cases"
BACKEND_DIR = BENCH_DIR.parent
DATA_DIR = BACKEND_DIR / "data"
SCENARIOS_DIR = DATA_DIR / "scenarios"
TEST_AUDIO_DIR = BACKEND_DIR / "test_audio"


def load_cases(name: str) -> Any:
    """Load a JSON case file from cases/ by file name."""
    path = CASES_DIR / name
    return json.loads(path.read_text(encoding="utf-8"))


def load_scenario(scenario_id: str) -> Dict[str, Any]:
    path = SCENARIOS_DIR / f"{scenario_id}.json"
    return json.loads(path.read_text(encoding="utf-8"))


def render(template: str, context: Dict[str, Any]) -> str:
    """Safe str.format_map — leaves unknown/broken placeholders untouched."""
    try:
        return template.format_map(context)
    except (KeyError, ValueError, IndexError):
        return template


def resolve_audio_path(audio: str) -> Path:
    """Resolve an ASR manifest audio field to an absolute path."""
    p = Path(audio)
    if p.is_absolute():
        return p
    for base in (TEST_AUDIO_DIR, DATA_DIR, BACKEND_DIR):
        candidate = base / audio
        if candidate.exists():
            return candidate
    return TEST_AUDIO_DIR / audio


def existing_audio_cases(manifest: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Filter a manifest down to cases whose audio file exists on disk."""
    return [c for c in manifest if resolve_audio_path(c["audio"]).exists()]
