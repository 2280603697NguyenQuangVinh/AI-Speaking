"""
backend/scripts/eval_scenario_llm.py

Đánh giá chất lượng LLM response cho SC01 và SC02.
Bypass ASR hoàn toàn — chỉ đánh giá LLM reasoning.

Usage:
    cd "/Users/thaian/AI Speaking Analytics"
    PYTHONPATH=backend python3 backend/scripts/eval_scenario_llm.py

    # Filter theo scenario hoặc tag:
    PYTHONPATH=backend python3 backend/scripts/eval_scenario_llm.py --scenario SC02
    PYTHONPATH=backend python3 backend/scripts/eval_scenario_llm.py --tag hallucination
"""
from __future__ import annotations

import argparse
import json
import time
from collections import defaultdict
from pathlib import Path

# Fixed context for each scenario (dùng map1)
SCENARIO_CONTEXTS = {
    "SC01": {
        "map_name": "Beach Road area",
        "map_description": (
            "地図の説明（Map 1）:\n"
            "- Beach Roadは南北に走っています\n"
            "- Darling Streetは東西に走っています\n"
            "- Town HallはDarling Streetの北側、Beach Roadの東側にあります\n"
            "- SupermarketはBeach RoadとDarling Streetの角（南東）にあります\n"
            "- CafeはSupermarketの南にあります\n"
            "- LibraryはGrover Streetの南側、Beach Roadの東側にあります\n"
            "- Port StreetはDarling Streetの東側を南北に走っています\n"
            "- Palm LaneはDarling StreetとGrover Streetの間の西側を東西に走っています"
        ),
        "starting_point": "Town Hall",
        "destination":    "Library",
        "city_name":      "Beach Road area",
    },
    "SC02": {
        "map_name":       "Beach Road area",
        "map_description": (
            "地図の説明（Map 1）:\n"
            "- Beach Roadは南北に走っています\n"
            "- Darling Streetは東西に走っています\n"
            "- Town HallはDarling Streetの北側、Beach Roadの東側にあります\n"
            "- SupermarketはBeach RoadとDarling Streetの角（南東）にあります\n"
            "- CafeはSupermarketの南にあります\n"
            "- LibraryはGrover Streetの南側、Beach Roadの東側にあります\n"
            "- Port StreetはDarling Streetの東側を南北に走っています\n"
            "- Palm LaneはDarling StreetとGrover Streetの間の西側を東西に走っています"
        ),
        "starting_point": "Town Hall",
        "destination":    "Library",
        "city_name":      "Beach Road area",
    },
}

CASES_PATH = Path(__file__).parent.parent / "data" / "eval_cases_scenario.json"
SCENARIOS_DIR = Path(__file__).parent.parent / "data" / "scenarios"


def _render(template: str, ctx: dict) -> str:
    try:
        return template.format_map(ctx)
    except (KeyError, ValueError):
        return template


def _load_system_prompt(scenario_id: str) -> str:
    path = SCENARIOS_DIR / f"{scenario_id}.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    template = data.get("llm_system_prompt_template") or data.get("llm_system_prompt", "")
    return _render(template, SCENARIO_CONTEXTS[scenario_id])


def _call_ollama(messages: list[dict]) -> str:
    try:
        import ollama
        resp = ollama.chat(
            model="qwen2.5:3b",
            messages=messages,
            options={"temperature": 0.7, "num_predict": 256},
        )
        return resp["message"]["content"]
    except Exception as exc:
        return f"[OLLAMA_ERROR: {exc}]"


def _check(response: str, case: dict) -> tuple[bool, list[str]]:
    """Returns (passed, list_of_failures)."""
    failures = []
    r = response.lower()

    for word in case.get("must_contain", []):
        if word.lower() not in r:
            failures.append(f"MISSING '{word}'")

    for word in case.get("must_not_contain", []):
        if word.lower() in r:
            failures.append(f"FOUND '{word}' (banned)")

    return len(failures) == 0, failures


def run_eval(filter_scenario: str | None, filter_tag: str | None) -> None:
    cases = json.loads(CASES_PATH.read_text(encoding="utf-8"))

    if filter_scenario:
        cases = [c for c in cases if c.get("scenario") == filter_scenario]
    if filter_tag:
        cases = [c for c in cases if c.get("tag") == filter_tag]

    if not cases:
        print("No cases match filter.")
        return

    total = len(cases)
    passed = 0
    tag_stats: dict[str, list[bool]] = defaultdict(list)

    print(f"\nRunning {total} eval cases...\n")
    print("─" * 70)

    for case in cases:
        cid       = case["id"]
        scenario  = case["scenario"]
        desc      = case["description"]
        user_msg  = case["input"]
        history   = case.get("history", [])
        tag       = case.get("tag", "other")

        system_prompt = _load_system_prompt(scenario)

        messages = [{"role": "system", "content": system_prompt}]
        for h in history:
            messages.append(h)
        messages.append({"role": "user", "content": user_msg})

        t0 = time.time()
        response = _call_ollama(messages)
        elapsed_ms = int((time.time() - t0) * 1000)

        ok, failures = _check(response, case)
        passed += ok
        tag_stats[tag].append(ok)

        status = "✅ PASS" if ok else "❌ FAIL"
        print(f"{status}  [{cid}] {desc}")
        print(f"       Input:    {user_msg[:60]}")
        print(f"       Response: {response[:80].replace(chr(10), ' ')}")
        if failures:
            for f in failures:
                print(f"       ⚠ {f}")
        print(f"       ({elapsed_ms}ms)\n")

    print("─" * 70)
    print(f"\n{'='*50}")
    print(f"  RESULTS: {passed}/{total} passed ({passed/total*100:.0f}%)")
    print(f"{'='*50}")

    print("\nBy tag:")
    for tag, results in sorted(tag_stats.items()):
        n_ok = sum(results)
        n    = len(results)
        bar  = "█" * n_ok + "░" * (n - n_ok)
        print(f"  {tag:<25} {bar}  {n_ok}/{n}")

    if passed < total:
        print("\nFailed cases:")
        for case in cases:
            cid = case["id"]
        print("  (see above for details)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--scenario", default=None, help="Filter by scenario (SC01/SC02)")
    parser.add_argument("--tag",      default=None, help="Filter by tag")
    args = parser.parse_args()
    run_eval(args.scenario, args.tag)
