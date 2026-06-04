"""Unit tests for metrics.py — no Whisper/Ollama needed."""
import pytest
from benchmarks.metrics import cer, normalize_text, tokenize, wer


def test_normalize_strips_punctuation():
    assert normalize_text("水を飲みます。") == "水を飲みます"


def test_normalize_fullwidth():
    assert normalize_text("Ａ") == "a"


def test_cer_identical():
    assert cer("水をマレーシアから買わなくてはならないのです", "水をマレーシアから買わなくてはならないのです") == 0.0


def test_cer_empty_ref():
    assert cer("", "") == 0.0
    assert cer("", "abc") == 1.0


def test_cer_partial():
    # one character wrong out of 5 → CER = 0.2
    assert abs(cer("abcde", "abXde") - 0.2) < 0.001


def test_wer_identical():
    assert wer("図書館はどこですか", "図書館はどこですか") == 0.0


def test_wer_one_wrong():
    # fugashi: ['図書','館','は','どこ','です','か'] = 6 tokens → WER = 1/6
    # char-level fallback: 9 tokens → WER = 1/9
    # Test: WER = 1/n_ref regardless of backend
    ref = "図書館はどこですか"
    hyp = "図書館はどこですかX"
    result = wer(ref, hyp)
    n_ref = len(tokenize(ref))
    assert abs(result - 1 / n_ref) < 0.01, f"expected 1/{n_ref}={1/n_ref:.3f}, got {result:.3f}"


def test_tokenize_latin_kept_together():
    tokens = tokenize("Library")
    assert tokens == ["library"]


def test_tokenize_mixed():
    tokens = tokenize("LibraryはどこLibrary")
    assert "library" in tokens
    assert "は" in tokens


def test_cer_known_asr_error():
    # 西へ vs 異性へ
    c = cer("西へ向かってください", "異性へ向かってください")
    assert c > 0.0
    assert c < 1.0
