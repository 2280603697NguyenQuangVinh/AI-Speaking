"""
benchmarks/scenario_benchmark.py

Benchmark 5 — Scenario (most important).

Runs conversation turns per scenario and checks the assistant reply against
expected intent + expected keywords. Reports a success rate per scenario.

This bypasses ASR (text input only) so it isolates LLM/prompt behavior
from speech-recognition error.

cases/scenario_cases.json:
  - model: ollama model name
  - scenarios: {
      <scenario_id>: {
        prompt: {template|from_scenario},
        context: {},
        cases: [{user, expected_intent, expected_keywords, must_not_contain, history?}]
      }
    }
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from .adapters import LLMRunner
from .checks import keyword_check, success_rate
from .datasets import load_cases, load_scenario, render

DEFAULT_MODEL = "qwen2.5:3b"


def _system_prompt(block: Dict[str, Any]) -> str:
    spec = block.get("prompt", {})
    context = block.get("context", {})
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
    cases_name: str = "scenario_cases.json",
    verbose: bool = True,
) -> Dict[str, Any]:
    cfg = load_cases(cases_name)
    model = model or cfg.get("model", DEFAULT_MODEL)
    runner = LLMRunner(model)

    if not runner.available:
        return {
            "suite": "scenario",
            "available": False,
            "reason": f"ollama unavailable ({runner.load_error})",
            "per_scenario": {},
        }

    per_scenario: Dict[str, Dict[str, Any]] = {}
    rows: List[Dict[str, Any]] = []
    all_results: List[bool] = []

    for scenario_id, block in cfg["scenarios"].items():
        system_prompt = _system_prompt(block)
        results: List[bool] = []
        if verbose:
            print(f"\n=== Scenario: {scenario_id} ===")
        for case in block["cases"]:
            history = case.get("history", [])
            messages = [{"role": "system", "content": system_prompt}]
            messages.extend(history)
            messages.append({"role": "user", "content": case["user"]})
            res = runner.chat(messages, temperature=0.7, num_predict=256)
            if res.error:
                results.append(False)
                all_results.append(False)
                continue
            check = keyword_check(
                res.content,
                must_not_contain=case.get("must_not_contain"),
                any_of=case.get("expected_keywords"),
            )
            results.append(check.passed)
            all_results.append(check.passed)
            rows.append({
                "scenario": scenario_id,
                "user": case["user"],
                "expected_intent": case.get("expected_intent"),
                "response": res.content,
                "passed": check.passed,
                "failures": check.failures,
            })
            if verbose:
                mark = "PASS" if check.passed else "FAIL"
                print(f"  [{mark}] {case['user'][:50]} -> {res.content[:60]}")
        per_scenario[scenario_id] = {"success": success_rate(results), "n": len(results)}
        if verbose:
            print(f"  -> success: {success_rate(results)*100:.0f}%")

    return {
        "suite": "scenario",
        "available": True,
        "model": model,
        "per_scenario": per_scenario,
        "overall": success_rate(all_results),
        "rows": rows,
    }
