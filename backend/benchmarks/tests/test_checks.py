"""Unit tests for checks.py — no Whisper/Ollama needed."""
import pytest
from benchmarks.checks import (
    CheckResult,
    detect_hallucination,
    is_refusal,
    keyword_check,
    success_rate,
)


def test_keyword_check_must_contain_pass():
    r = keyword_check("はい、わかりました。", must_contain=["わかりました"])
    assert r.passed


def test_keyword_check_must_contain_fail():
    r = keyword_check("申し訳ありません。", must_contain=["わかりました"])
    assert not r.passed
    assert any("わかりました" in f for f in r.failures)


def test_keyword_check_banned():
    r = keyword_check("左折してください。", must_not_contain=["左折"])
    assert not r.passed


def test_keyword_check_any_of_pass():
    r = keyword_check("はい。それから？", any_of=["それから", "わかりました"])
    assert r.passed


def test_keyword_check_any_of_fail():
    r = keyword_check("全然ちがいます。", any_of=["それから", "わかりました"])
    assert not r.passed


def test_is_refusal_true():
    assert is_refusal("申し訳ありませんが、わかりません。")


def test_is_refusal_false():
    assert not is_refusal("Library は左折してから右側です。")


def test_hallucination_refusal_is_ok():
    r = detect_hallucination(
        "申し訳ありませんが、わかりません。",
        allowed_places=["Library"],
        forbidden_places=["病院"],
    )
    assert r.passed


def test_hallucination_detected():
    r = detect_hallucination(
        "病院は左折してから右側にあります。",
        allowed_places=["Library"],
        forbidden_places=["病院"],
    )
    assert not r.passed
    assert any("病院" in f for f in r.failures)


def test_hallucination_no_forbidden():
    # no forbidden_places → anything that isn't a refusal is ok
    r = detect_hallucination("LibraryはBeach Roadです。", allowed_places=["Library"])
    assert r.passed


def test_success_rate_empty():
    assert success_rate([]) == 0.0


def test_success_rate_all_pass():
    assert success_rate([True, True, True]) == 1.0


def test_success_rate_half():
    assert success_rate([True, False]) == 0.5
