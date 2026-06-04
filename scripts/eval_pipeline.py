#!/usr/bin/env python3
"""
eval_pipeline.py — Workstream 6

Offline evaluation script. Processes all numbered test audio files,
extracts acoustic features, computes ablation study metrics, and saves
the result to backend/data/eval_report.json.

Usage:
    PYTHONPATH=backend python3 scripts/eval_pipeline.py

Test audio files expected at backend/test_audio/:
    data_native_01.wav  ... data_native_10.wav     (ground truth: native)
    data_non_native_01.wav ... data_non_native_10.wav (ground truth: non_native)
"""
from __future__ import annotations

import json
import sys
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.services.evaluation_service import (  # noqa: E402
    EvalFeatures,
    PerFileResult,
    build_report,
    compute_all_hybrid_scores,
    extract_eval_features,
)

TEST_AUDIO_DIR = ROOT / "backend" / "test_audio"
REPORT_PATH = ROOT / "backend" / "data" / "eval_report.json"


def _discover_test_files() -> list[tuple[Path, str]]:
    """Return [(path, label)] for all numbered test files, sorted by name."""
    files: list[tuple[Path, str]] = []
    for f in sorted(TEST_AUDIO_DIR.glob("*.wav")):
        if f.stem.startswith("data_native_") and f.stem != "data_native":
            files.append((f, "native"))
        elif f.stem.startswith("data_non_native_"):
            files.append((f, "non_native"))
    return files


def main() -> None:
    test_files = _discover_test_files()
    if not test_files:
        print(f"[ERROR] No test files found in {TEST_AUDIO_DIR}")
        sys.exit(1)

    n_native = sum(1 for _, l in test_files if l == "native")
    n_non = sum(1 for _, l in test_files if l == "non_native")
    print(f"Found {len(test_files)} test files ({n_native} native, {n_non} non-native)")

    filenames: list[str] = []
    labels: list[str] = []
    features_list: list[EvalFeatures] = []

    for path, label in test_files:
        print(f"  [{label:>10}]  {path.name} ...", end=" ", flush=True)
        try:
            features = extract_eval_features(str(path))
            filenames.append(path.name)
            labels.append(label)
            features_list.append(features)
            print(
                f"OK  "
                f"f0_range={features.f0_range:.1f}Hz  "
                f"voiced={features.voiced_ratio:.2f}  "
                f"pause={features.pause_ratio:.2f}"
            )
        except Exception as exc:
            print(f"FAILED: {exc}")
            sys.exit(1)

    # Compute population-normalized hybrid scores
    hybrid_scores = compute_all_hybrid_scores(features_list)

    per_file = [
        PerFileResult(filename=fn, label=lb, features=ft, hybrid_score=hs)
        for fn, lb, ft, hs in zip(filenames, labels, features_list, hybrid_scores)
    ]

    run_at = datetime.now(timezone.utc).isoformat()
    report = build_report(per_file, run_at)

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(
        json.dumps(asdict(report), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"\nReport saved → {REPORT_PATH.relative_to(ROOT)}")

    # Print ablation table
    print()
    print(f"{'Config':<20} {'AUC':>6} {'Native':>8} {'Non-Nat':>8} {'Cohen d':>8} {'Accuracy':>9}")
    print("-" * 66)
    for m in report.ablation:
        print(
            f"{m.config_name:<20} {m.auc:>6.3f} "
            f"{m.mean_native:>8.1f} {m.mean_non_native:>8.1f} "
            f"{m.separation:>8.3f} {m.best_accuracy:>9.3f}"
        )


if __name__ == "__main__":
    main()
