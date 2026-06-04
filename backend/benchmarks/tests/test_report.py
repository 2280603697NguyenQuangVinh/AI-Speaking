"""Unit tests for report.py — no Whisper/Ollama needed."""
import pytest
from benchmarks.report import format_report, rank_root_causes, root_cause_contributions


def _make_results(
    asr_cer=None, prompt_gap=None, model_gap=None, hall_rate=None
):
    results = {}
    if asr_cer is not None:
        results["asr"] = {
            "suite": "asr",
            "available": True,
            "production_model": "large-v3",
            "per_model": {"large-v3": {"cer_avg": asr_cer, "wer_avg": asr_cer, "n": 5}},
        }
    if prompt_gap is not None:
        best = 0.9
        current = best - prompt_gap
        results["prompt"] = {
            "suite": "prompt",
            "available": True,
            "current_prompt": "live_SC01",
            "per_prompt": {
                "live_SC01": {"success": current, "n": 4},
                "clean_local": {"success": best, "n": 4},
            },
        }
    if model_gap is not None:
        best = 0.8
        current = best - model_gap
        results["model"] = {
            "suite": "model",
            "available": True,
            "current_model": "qwen2.5:3b",
            "per_model": {
                "qwen2.5:3b": {"success": current, "n": 4},
                "qwen3:8b": {"success": best, "n": 4},
            },
        }
    if hall_rate is not None:
        results["hallucination"] = {
            "suite": "hallucination",
            "available": True,
            "model": "qwen2.5:3b",
            "rate": hall_rate,
            "n": 5,
            "hallucinated": int(hall_rate * 5),
        }
    return results


def test_root_cause_contributions_asr():
    c = root_cause_contributions(_make_results(asr_cer=0.3))
    assert "ASR" in c
    assert abs(c["ASR"] - 0.3) < 0.001


def test_root_cause_contributions_prompt():
    c = root_cause_contributions(_make_results(prompt_gap=0.4))
    assert "Prompt" in c
    assert abs(c["Prompt"] - 0.4) < 0.001


def test_rank_normalizes_to_one():
    c = root_cause_contributions(_make_results(asr_cer=0.2, prompt_gap=0.3, hall_rate=0.5))
    ranked = rank_root_causes(c)
    assert abs(sum(v for _, v in ranked) - 1.0) < 0.001


def test_rank_order_descending():
    c = root_cause_contributions(_make_results(asr_cer=0.1, prompt_gap=0.5))
    ranked = rank_root_causes(c)
    scores = [v for _, v in ranked]
    assert scores == sorted(scores, reverse=True)


def test_rank_empty_when_no_errors():
    ranked = rank_root_causes({})
    assert ranked == []


def test_format_report_contains_header():
    results = _make_results(asr_cer=0.15, hall_rate=0.4)
    text = format_report(results)
    assert "SYSTEM EVALUATION REPORT" in text
    assert "Root Cause Ranking" in text


def test_format_report_skipped_suite():
    results = {"asr": {"suite": "asr", "available": False, "reason": "no audio"}}
    text = format_report(results)
    assert "skipped" in text


def test_format_report_all_not_run():
    text = format_report({})
    assert "not run" in text
