"""
benchmarks/run_all.py

CLI entrypoint. Runs one or more benchmark suites and writes the SYSTEM
EVALUATION REPORT (text) plus a machine-readable JSON payload.

Usage (from backend/):
    python -m benchmarks.run_all --suite all
    python -m benchmarks.run_all --suite asr,prompt
    python -m benchmarks.run_all --suite scenario --out report.txt --json report.json
    python -m benchmarks.run_all --suite all --quiet

Suites whose backend is unavailable are reported as "skipped" rather than
failing the run.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Dict, List

from . import (
    asr_benchmark,
    hallucination_benchmark,
    model_benchmark,
    prompt_benchmark,
    scenario_benchmark,
)
from .report import build_payload, format_report

ALL_SUITES = ["asr", "prompt", "model", "hallucination", "scenario"]


def _parse_suites(value: str) -> List[str]:
    if value.strip().lower() == "all":
        return list(ALL_SUITES)
    requested = [s.strip().lower() for s in value.split(",") if s.strip()]
    unknown = [s for s in requested if s not in ALL_SUITES]
    if unknown:
        raise SystemExit(f"Unknown suite(s): {unknown}. Choose from {ALL_SUITES} or 'all'.")
    return requested


def main() -> None:
    parser = argparse.ArgumentParser(description="AI-Speaking quantitative benchmark suite")
    parser.add_argument("--suite", default="all", help="comma-separated suites or 'all'")
    parser.add_argument("--out", default=None, help="path to write the text report")
    parser.add_argument("--json", default=None, help="path to write the JSON payload")
    parser.add_argument("--quiet", action="store_true", help="suppress per-case output")
    args = parser.parse_args()

    suites = _parse_suites(args.suite)
    verbose = not args.quiet
    results: Dict[str, dict] = {}

    if "asr" in suites:
        print("\n[1/5] Running ASR benchmark...")
        results["asr"] = asr_benchmark.run(verbose=verbose)
    if "prompt" in suites:
        print("\n[2/5] Running Prompt benchmark...")
        results["prompt"] = prompt_benchmark.run(verbose=verbose)
    if "model" in suites:
        print("\n[3/5] Running Model benchmark...")
        results["model"] = model_benchmark.run(verbose=verbose)
    if "hallucination" in suites:
        print("\n[4/5] Running Hallucination benchmark...")
        results["hallucination"] = hallucination_benchmark.run(verbose=verbose)
    if "scenario" in suites:
        print("\n[5/5] Running Scenario benchmark...")
        results["scenario"] = scenario_benchmark.run(verbose=verbose)

    report_text = format_report(results)
    print("\n" + report_text)

    if args.out:
        Path(args.out).write_text(report_text + "\n", encoding="utf-8")
        print(f"Wrote text report  -> {args.out}")
    if args.json:
        Path(args.json).write_text(
            json.dumps(build_payload(results), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(f"Wrote JSON payload -> {args.json}")


if __name__ == "__main__":
    main()
