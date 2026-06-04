import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.services.segmentation_service import Token, segment, segment_to_dict  # noqa: E402


# ---------------------------------------------------------------------------
# segment()
# ---------------------------------------------------------------------------

def test_segment_returns_tokens() -> None:
    tokens = segment("東京タワー")
    assert isinstance(tokens, list)
    assert len(tokens) > 0
    assert all(isinstance(t, Token) for t in tokens)


def test_segment_particle_detection() -> None:
    tokens = segment("私は学生です")
    particles = [t for t in tokens if t.is_particle]
    particle_surfaces = [t.surface for t in particles]
    assert "は" in particle_surfaces


def test_segment_hiragana() -> None:
    tokens = segment("おはよう")
    assert len(tokens) >= 1
    surfaces = "".join(t.surface for t in tokens)
    assert surfaces == "おはよう"


def test_segment_single_char() -> None:
    tokens = segment("あ")
    assert len(tokens) == 1


def test_segment_empty_string() -> None:
    tokens = segment("")
    assert tokens == []


def test_segment_katakana() -> None:
    tokens = segment("コーヒー")
    surfaces = "".join(t.surface for t in tokens)
    assert surfaces == "コーヒー"


def test_segment_mixed_text() -> None:
    tokens = segment("今日は天気がいいです")
    assert len(tokens) > 1
    surfaces = "".join(t.surface for t in tokens)
    assert surfaces == "今日は天気がいいです"


def test_segment_token_has_pos() -> None:
    tokens = segment("食べる")
    assert any(t.pos != "UNK" for t in tokens)


# ---------------------------------------------------------------------------
# segment_to_dict()
# ---------------------------------------------------------------------------

def test_segment_to_dict_returns_list_of_dicts() -> None:
    result = segment_to_dict("ありがとう")
    assert isinstance(result, list)
    assert len(result) >= 1
    for d in result:
        assert "surface" in d
        assert "reading_kana" in d
        assert "pos" in d
        assert "pos_detail" in d
        assert "is_particle" in d


def test_segment_to_dict_matches_segment() -> None:
    text = "先生"
    tokens = segment(text)
    dicts = segment_to_dict(text)
    assert len(tokens) == len(dicts)
    for tok, d in zip(tokens, dicts):
        assert tok.surface == d["surface"]
        assert tok.is_particle == d["is_particle"]
