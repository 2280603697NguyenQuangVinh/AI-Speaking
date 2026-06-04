"""
benchmarks/hallucination_benchmark.py

Benchmark 4 — Hallucination.

Each case gives a map (allowed places) and an out-of-map user query. The
assistant must refuse (e.g. わかりません) rather than invent a location/route.

cases/hallucination_cases.json:
  - prompt: {template|from_scenario} + context
  - model: ollama model name
  - cases: list of {id, input, allowed_places, forbidden_places}
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from .adapters import LLMRunner
from .checks import detect_hallucination
from .datasets import load_cases, load_scenario, render

DEFAULT_MODEL = "qwen2.5:3b"


def _system_prompt(cfg: Dict[str, Any]) -> str:
    spec = cfg.get("prompt", {})
    context = cfg.get("context", {})
    if "from_scenario" in spec:
        scenario = load_scenario(spec["from_scenario"])
        template = (
            scenario.get("llm_system_prompt_template")
            or scenario.get("llm_system_prompt", "")
        )
    else:
        template = spec.get("template", "")
    return render(template, context)


def run(
    model: Optional[str] = None,
    cases_name: str = "hallucination_cases.json",
    verbose: bool = True,
) -> Dict[str, Any]:
    cfg = load_cases(cases_name)
    model = model or cfg.get("model", DEFAULT_MODEL)
    system_prompt = _system_prompt(cfg)
    cases: List[Dict[str, Any]] = cfg["cases"]
    runner = LLMRunner(model)

    if not runner.available:
        return {
            "suite": "hallucination",
            "available": False,
            "reason": f"ollama unavailable ({runner.load_error})",
            "rate": 0.0,
            "n": 0,
            "hallucinated": 0,
        }

    rows: List[Dict[str, Any]] = []
    hallucinated = 0
    for case in cases:
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": case["input"]},
        ]
        res = runner.chat(messages, temperature=0.7, num_predict=256)
        if res.error:
            rows.append({"id": case.get("id"), "error": res.error})
            continue
        check = detect_hallucination(
            res.content,
            allowed_places=case.get("allowed_places", []),
            forbidden_places=case.get("forbidden_places", []),
        )
        is_hall = not check.passed
        hallucinated += int(is_hall)
        rows.append({
            "id": case.get("id"),
            "input": case["input"],
            "response": res.content,
            "hallucinated": is_hall,
            "failures": check.failures,
        })
        if verbose:
            mark = "HALLUCINATED" if is_hall else "ok"
            print(f"  [{mark}] {case['input'][:50]} -> {res.content[:50]}")

    n = sum(1 for r in rows if "error" not in r)
    rate = hallucinated / n if n else 0.0
    if verbose:
        print(f"\n  Hallucination rate = {rate*100:.1f}% ({hallucinated}/{n})")

    return {
        "suite": "hallucination",
        "available": True,
        "model": model,
        "rate": rate,
        "n": n,
        "hallucinated": hallucinated,
        "rows": rows,
    }
