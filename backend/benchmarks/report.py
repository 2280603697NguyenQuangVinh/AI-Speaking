"""
benchmarks/report.py

Aggregate individual benchmark outputs into the final SYSTEM EVALUATION
REPORT (text + JSON), including a heuristic Root Cause Ranking.

Root Cause Ranking (heuristic)
------------------------------
Each layer gets an "error contribution" in [0, 1]:

  ASR            = CER of the production ASR model
  Prompt         = best_prompt_success - current_prompt_success (clamped >= 0)
  Model          = best_model_success  - current_model_success  (clamped >= 0)
  Hallucination  = hallucination_rate

Contributions are normalized to percentages summing to 100 and ranked
descending. This is a diagnostic heuristic, not a statistical attribution.
"""
from __future__ import annotations

from typing import Dict, List, Optional, Tuple


def _fmt_pct(x: float) -> str:
    return f"{x * 100:.1f}%"


def root_cause_contributions(results: Dict[str, dict]) -> Dict[str, float]:
    """Compute raw error contributions in [0, 1] for each layer that ran."""
    contribs: Dict[str, float] = {}

    asr = results.get("asr")
    if asr and asr.get("available") and asr.get("per_model"):
        prod = asr.get("production_model")
        per_model = asr["per_model"]
        if prod and prod in per_model:
            cer = per_model[prod]["cer_avg"]
        else:
            cer = min(m["cer_avg"] for m in per_model.values())
        contribs["ASR"] = max(0.0, min(1.0, cer))

    prompt = results.get("prompt")
    if prompt and prompt.get("available") and prompt.get("per_prompt"):
        per = prompt["per_prompt"]
        best = max(p["success"] for p in per.values())
        current_name = prompt.get("current_prompt")
        current = per.get(current_name, {}).get("success") if current_name else None
        if current is None:
            current = min(p["success"] for p in per.values())
        contribs["Prompt"] = max(0.0, best - current)

    model = results.get("model")
    if model and model.get("available") and model.get("per_model"):
        per = model["per_model"]
        best = max(p["success"] for p in per.values())
        current_name = model.get("current_model")
        current = per.get(current_name, {}).get("success") if current_name else None
        if current is None:
            current = min(p["success"] for p in per.values())
        contribs["Model"] = max(0.0, best - current)

    hall = results.get("hallucination")
    if hall and hall.get("available") and hall.get("n"):
        contribs["Hallucination"] = max(0.0, min(1.0, hall["rate"]))

    return contribs


def rank_root_causes(contribs: Dict[str, float]) -> List[Tuple[str, float]]:
    """Normalize contributions to fractions summing to 1.0, ranked desc."""
    total = sum(contribs.values())
    if total <= 0:
        return []
    return sorted(
        ((name, val / total) for name, val in contribs.items()),
        key=lambda kv: (-kv[1], kv[0]),
    )


def _section_asr(asr: Optional[dict]) -> List[str]:
    lines = ["ASR"]
    if not asr:
        lines.append("  (not run)")
        return lines
    if not asr.get("available"):
        lines.append(f"  (skipped — {asr.get('reason', 'ASR backend unavailable')})")
        return lines
    for model, m in asr["per_model"].items():
        marker = "  *" if model == asr.get("production_model") else "  -"
        lines.append(
            f"{marker} {model:<20} CER: {_fmt_pct(m['cer_avg'])}  WER: {_fmt_pct(m['wer_avg'])}  (n={m['n']})"
        )
    return lines


def _section_rate_table(title: str, payload: Optional[dict], key: str) -> List[str]:
    lines = [title]
    if not payload:
        lines.append("  (not run)")
        return lines
    if not payload.get("available"):
        lines.append(f"  (skipped — {payload.get('reason', 'backend unavailable')})")
        return lines
    current = (
        payload.get("current_prompt")
        or payload.get("current_model")
    )
    for name, m in payload[key].items():
        marker = "  *" if name == current else "  -"
        lines.append(f"{marker} {name:<20} success: {_fmt_pct(m['success'])}  (n={m['n']})")
    return lines


def _section_hallucination(hall: Optional[dict]) -> List[str]:
    lines = ["Hallucination"]
    if not hall:
        lines.append("  (not run)")
        return lines
    if not hall.get("available"):
        lines.append(f"  (skipped — {hall.get('reason', 'backend unavailable')})")
        return lines
    lines.append(f"  - {hall['hallucinated']}/{hall['n']} cases hallucinated")
    lines.append(f"  - rate: {_fmt_pct(hall['rate'])}")
    return lines


def _section_scenario(scenario: Optional[dict]) -> List[str]:
    lines = ["Scenario Success"]
    if not scenario:
        lines.append("  (not run)")
        return lines
    if not scenario.get("available"):
        lines.append(f"  (skipped — {scenario.get('reason', 'backend unavailable')})")
        return lines
    for name, m in scenario["per_scenario"].items():
        lines.append(f"  - {name:<8} {_fmt_pct(m['success'])}  (n={m['n']})")
    if "overall" in scenario:
        lines.append(f"  - OVERALL  {_fmt_pct(scenario['overall'])}")
    return lines


def format_report(results: Dict[str, dict]) -> str:
    sep = "=" * 52
    out: List[str] = [sep, "  SYSTEM EVALUATION REPORT", sep, ""]
    out += _section_asr(results.get("asr"))
    out.append("")
    out += _section_rate_table("Prompt", results.get("prompt"), "per_prompt")
    out.append("")
    out += _section_rate_table("Models", results.get("model"), "per_model")
    out.append("")
    out += _section_hallucination(results.get("hallucination"))
    out.append("")
    out += _section_scenario(results.get("scenario"))
    out.append("")
    out.append("Root Cause Ranking")
    ranked = rank_root_causes(root_cause_contributions(results))
    if not ranked:
        out.append("  (insufficient data — run more suites, or no errors detected)")
    else:
        for i, (name, pct) in enumerate(ranked, 1):
            bar = "█" * int(pct * 20)
            out.append(f"  {i}. {name:<14} {_fmt_pct(pct):>6}  {bar}")
    out.append("")
    out.append(sep)
    return "\n".join(out)


def build_payload(results: Dict[str, dict]) -> dict:
    """Machine-readable summary for JSON export."""
    ranked = rank_root_causes(root_cause_contributions(results))
    return {
        "suites": results,
        "root_cause_ranking": [{"cause": n, "share": round(s, 4)} for n, s in ranked],
    }
