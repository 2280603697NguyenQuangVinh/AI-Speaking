"""segmentation_service.py — Bước 6B: MeCab-based Japanese morphological segmentation."""
from __future__ import annotations

from dataclasses import dataclass
from typing import List

_tagger = None


def _get_tagger():
    global _tagger
    if _tagger is None:
        import os
        import fugashi
        import unidic_lite
        # Set MECABRC env var to handle paths with spaces
        os.environ.setdefault("MECABRC", os.path.join(unidic_lite.DICDIR, "mecabrc"))
        _tagger = fugashi.Tagger()
    return _tagger


@dataclass
class Token:
    surface: str
    reading_kana: str
    pos: str          # 名詞/助詞/動詞/助動詞/...
    pos_detail: str
    is_particle: bool


def segment(text: str) -> List[Token]:
    """
    Segment Japanese text into morphemes using MeCab + unidic-lite.

    Returns list of Token with surface, reading, POS, particle flag.
    Falls back to character-level split if MeCab unavailable.
    """
    try:
        tagger = _get_tagger()
        tokens: List[Token] = []
        for word in tagger(text):
            feature = word.feature
            surface = word.surface

            # unidic feature fields: pos1, pos2, pos3, pos4, cType, cForm,
            #                        lForm, lemma, orth, pron, orthBase, pronBase, ...
            try:
                pos1 = str(feature.pos1) if feature.pos1 and feature.pos1 != "*" else "UNK"
                pos2 = str(feature.pos2) if feature.pos2 and feature.pos2 != "*" else ""
                pron = feature.pron if hasattr(feature, "pron") else None
                reading = str(pron) if pron and pron != "*" else surface
            except AttributeError:
                pos1, pos2, reading = "UNK", "", surface

            tokens.append(Token(
                surface=surface,
                reading_kana=reading,
                pos=pos1,
                pos_detail=pos2,
                is_particle=(pos1 == "助詞"),
            ))
        return tokens
    except Exception:
        # Fallback: treat each character as one token
        return [
            Token(surface=ch, reading_kana=ch, pos="UNK", pos_detail="", is_particle=False)
            for ch in text
        ]


def segment_to_dict(text: str) -> List[dict]:
    """Convenience wrapper returning list of dicts (JSON-serializable)."""
    return [
        {
            "surface": t.surface,
            "reading_kana": t.reading_kana,
            "pos": t.pos,
            "pos_detail": t.pos_detail,
            "is_particle": t.is_particle,
        }
        for t in segment(text)
    ]
