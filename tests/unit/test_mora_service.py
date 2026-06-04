import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.services.mora_service import tokenize_mora  # noqa: E402


def surfaces(word: str) -> list[str]:
    return [m.surface for m in tokenize_mora(word)]


@pytest.mark.parametrize(
    ("word", "expected", "label"),
    [
        ("きゃく", ["きゃ", "く"], "digraph + single"),
        ("しゅっぱつ", ["しゅ", "っ", "ぱ", "つ"], "digraph + double cons"),
        ("コーヒー", ["こ", "ー", "ひ", "ー"], "katakana + long vowel"),
        ("にほんご", ["に", "ほ", "ん", "ご"], "standard 4-mora"),
        ("ちょっと", ["ちょ", "っ", "と"], "digraph + double cons"),
        ("ありがとう", ["あ", "り", "が", "と", "う"], "N5 basic word"),
        ("きゅうり", ["きゅ", "う", "り"], "digraph + vowel"),
        ("ん", ["ん"], "single nasal"),
        ("びょういん", ["びょ", "う", "い", "ん"], "digraph + vowels"),
        ("アイスクリーム", ["あ", "い", "す", "く", "り", "ー", "む"], "katakana"),
    ],
)
def test_mora_tokenize_cases(word: str, expected: list[str], label: str) -> None:
    assert surfaces(word) == expected, label
