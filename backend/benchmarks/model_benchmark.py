"""
benchmarks/model_benchmark.py

Benchmark 3 — Model (Qwen / others).

Holds the prompt + map + user inputs FIXED and only varies the LLM model.
Reports a success rate per model so you can tell whether swapping the model
fixes the problem.

cases/model_bench.json:
  - model_list: list of ollama model names to test
  - current_model: which model the live system uses
  - prompt: {template} or {from_scenario} + context
  - inputs: list of {input, must_contain, must_not_contain, any_of}
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from .adapters import LLMRunner
from .checks import keyword_check, success_rate
from .datasets import load_cases, load_scenario, render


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
    models: Optional[List[str]] = None,
    cases_name: str = "model_bench.json",
    verbose: bool = True,
) -> Dict[str, Any]:
    cfg = load_cases(cases_name)
    models = models or cfg.get("model_list", [])
    system_prompt = _system_prompt(cfg)
    inputs: List[Dict[str, Any]] = cfg["inputs"]

    per_model: Dict[str, Dict[str, Any]] = {}
    rows: List[Dict[str, Any]] = []
    any_available = False

    for model_name in models:
        runner = LLMRunner(model_name)
        if not runner.available:
            if verbose:
                print(f"=== Model {model_name}: unavailable ({runner.load_error})")
            continue
        any_available = True
        results: List[bool] = []
        if verbose:
            print(f"\n=== Model: {model_name} ===")
        for case in inputs:
            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": case["input"]},
            ]
            res = runner.chat(messages, temperature=0.7, num_predict=256)
            if res.error:
                results.append(False)
                continue
            check = keyword_check(
                res.content,
                must_contain=case.get("must_contain"),
                must_not_contain=case.get("must_not_contain"),
                any_of=case.get("any_of"),
            )
            results.append(check.passed)
            rows.append({
                "model": model_name,
                "input": case["input"],
                "response": res.content,
                "passed": check.passed,
                "failures": check.failures,
            })
            if verbose:
                mark = "PASS" if check.passed else "FAIL"
                print(f"  [{mark}] {case['input'][:40]} -> {res.content[:60]}")
        per_model[model_name] = {"success": success_rate(results), "n": len(results)}
        if verbose:
            print(f"  -> success: {success_rate(results)*100:.0f}%")

    if not any_available:
        return {
            "suite": "model",
            "available": False,
            "reason": "no configured ollama model available",
            "per_model": {},
            "current_model": cfg.get("current_model"),
        }

    return {
        "suite": "model",
        "available": True,
        "per_model": per_model,
        "current_model": cfg.get("current_model"),
        "rows": rows,
    }
