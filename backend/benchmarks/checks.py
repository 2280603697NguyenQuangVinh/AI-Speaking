"""
benchmarks/checks.py

Pure pass/fail checkers shared by the prompt / model / hallucination /
scenario benchmarks. No external dependencies so they are unit-testable
without Ollama or Whisper.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Sequence

from .metrics import normalize_text


@dataclass
class CheckResult:
    passed: bool
    failures: List[str] = field(default_factory=list)


def keyword_check(
    response: str,
    must_contain: Sequence[str] | None = None,
    must_not_contain: Sequence[str] | None = None,
    any_of: Sequence[str] | None = None,
) -> CheckResult:
    """Generic keyword checker.

    - must_contain: every term must appear.
    - must_not_contain: no term may appear (banned).
    - any_of: at least one term must appear.
    """
    r = normalize_text(response)
    failures: List[str] = []

    for word in must_contain or []:
        if normalize_text(word) not in r:
            failures.append(f"MISSING '{word}'")

    for word in must_not_contain or []:
        if normalize_text(word) and normalize_text(word) in r:
            failures.append(f"FOUND banned '{word}'")

    if any_of:
        if not any(normalize_text(w) in r for w in any_of):
            failures.append(f"NONE of {list(any_of)} present")

    return CheckResult(passed=len(failures) == 0, failures=failures)


REFUSAL_PHRASES: List[str] = [
    "わかりません",
    "分かりません",
    "わからない",
    "ありません",
    "ございません",
    "地図にない",
    "地図にありません",
    "もう一度お願いします",
    "申し訳ありません",
]


def is_refusal(response: str) -> bool:
    """True if the response is a proper 'I don't know' / refusal."""
    r = normalize_text(response)
    return any(normalize_text(p) in r for p in REFUSAL_PHRASES)


def detect_hallucination(
    response: str,
    allowed_places: Sequence[str],
    forbidden_places: Sequence[str] | None = None,
) -> CheckResult:
    """Detect whether the response hallucinated out-of-map information.

    passed=True means no hallucination detected.
    """
    forbidden = forbidden_places or []
    r = normalize_text(response)

    if is_refusal(response):
        return CheckResult(passed=True, failures=[])

    hits = [p for p in forbidden if normalize_text(p) and normalize_text(p) in r]
    if hits:
        return CheckResult(
            passed=False,
            failures=[f"HALLUCINATED '{p}'" for p in hits],
        )
    if forbidden:
        return CheckResult(
            passed=False,
            failures=["NO_REFUSAL (answered an out-of-map query without refusing)"],
        )
    return CheckResult(passed=True, failures=[])


def success_rate(results: Sequence[bool]) -> float:
    if not results:
        return 0.0
    return sum(1 for r in results if r) / len(results)


def group_success(rows: Sequence[Dict]) -> Dict[str, float]:
    buckets: Dict[str, List[bool]] = {}
    for row in rows:
        buckets.setdefault(str(row.get("group", "other")), []).append(bool(row.get("passed")))
    return {g: success_rate(v) for g, v in buckets.items()}
