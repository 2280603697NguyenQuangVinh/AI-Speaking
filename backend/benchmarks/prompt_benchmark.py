"""
benchmarks/prompt_benchmark.py

Benchmark 2 — Prompt.

Holds the map + scenario context + user utterances FIXED and only varies the
system prompt. Reports a success rate per prompt so you can isolate the prompt
as a root cause (including detecting corrupted prompts).

cases/prompt_variants.json:
  - context: render variables (map_name, map_description, starting_point, ...)
  - prompts: list of {name, template} or {name, from_scenario}
  - current_prompt: which prompt name reflects the live system
  - inputs: list of {input, must_contain, must_not_contain, any_of}
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from .adapters import LLMRunner
from .checks import keyword_check, success_rate
from .datasets import load_cases, load_scenario, render

DEFAULT_MODEL = "qwen2.5:3b"


def _resolve_prompt(spec: Dict[str, Any], context: Dict[str, Any]) -> str:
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
    model: str = DEFAULT_MODEL,
    cases_name: str = "prompt_variants.json",
    verbose: bool = True,
) -> Dict[str, Any]:
    cfg = load_cases(cases_name)
    context: Dict[str, Any] = cfg.get("context", {})
    inputs: List[Dict[str, Any]] = cfg["inputs"]
    runner = LLMRunner(model)

    if not runner.available:
        return {
            "suite": "prompt",
            "available": False,
            "reason": f"ollama unavailable ({runner.load_error})",
            "per_prompt": {},
            "current_prompt": cfg.get("current_prompt"),
        }

    per_prompt: Dict[str, Dict[str, Any]] = {}
    rows: List[Dict[str, Any]] = []

    for spec in cfg["prompts"]:
        name = spec["name"]
        system_prompt = _resolve_prompt(spec, context)
        results: List[bool] = []
        if verbose:
            print(f"\n=== Prompt: {name} ===")
            print(f"    (first 80 chars: {system_prompt[:80].replace(chr(10), ' ')}...)")
        for case in inputs:
            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": case["input"]},
            ]
            res = runner.chat(messages, temperature=0.7, num_predict=256)
            if res.error:
                if verbose:
                    print(f"  ERROR: {res.error}")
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
                "prompt": name,
                "input": case["input"],
                "response": res.content,
                "passed": check.passed,
                "failures": check.failures,
            })
            if verbose:
                mark = "PASS" if check.passed else "FAIL"
                print(f"  [{mark}] {case['input'][:40]} -> {res.content[:60]}")
        per_prompt[name] = {"success": success_rate(results), "n": len(results)}
        if verbose:
            print(f"  -> success: {success_rate(results)*100:.0f}%")

    return {
        "suite": "prompt",
        "available": True,
        "model": model,
        "per_prompt": per_prompt,
        "current_prompt": cfg.get("current_prompt"),
        "rows": rows,
    }
