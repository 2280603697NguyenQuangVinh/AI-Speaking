"""
benchmarks/metrics.py

Text-distance metrics for the ASR benchmark.

CER (Character Error Rate) and WER (Word Error Rate) are computed from the
Levenshtein edit distance:

    rate = (S + D + I) / N

where S/D/I are substitutions/deletions/insertions to turn the reference into
the hypothesis, and N is the number of reference units (characters for CER,
tokens for WER). The value is >= 0.0; identical strings give 0.0.

Japanese text has no spaces, so WER tokenizes by:
  - splitting on whitespace, then
  - treating each non-ASCII (CJK/kana) character as its own token,
  - keeping runs of ASCII letters/digits (e.g. "Library", "10") as one token.

This keeps WER meaningful for the mixed JA/Latin transcripts used in this app
without requiring a morphological analyzer (fugashi) at benchmark time.
"""
from __future__ import annotations

import re
import unicodedata
from typing import List

_PUNCT_RE = re.compile(r"[\s、。！？!?・,.;:（）()\[\]「」『』\"''""…ー－—-]")


def normalize_text(text: str) -> str:
    """NFKC-normalize, drop punctuation/whitespace, lowercase ASCII."""
    if not text:
        return ""
    norm = unicodedata.normalize("NFKC", text)
    norm = _PUNCT_RE.sub("", norm)
    return norm.lower()


def _char_tokenize(norm: str) -> List[str]:
    """Character-level fallback: ASCII alnum runs kept together, others split."""
    tokens: List[str] = []
    buf: List[str] = []
    for ch in norm:
        if ch.isascii() and ch.isalnum():
            buf.append(ch)
        else:
            if buf:
                tokens.append("".join(buf))
                buf = []
            tokens.append(ch)
    if buf:
        tokens.append("".join(buf))
    return tokens


_fugashi_tagger = None


def _get_fugashi() -> object | None:
    global _fugashi_tagger
    if _fugashi_tagger is not None:
        return _fugashi_tagger
    try:
        import fugashi
        _fugashi_tagger = fugashi.Tagger()
        return _fugashi_tagger
    except Exception:
        return None


def tokenize(text: str) -> List[str]:
    """Tokenize mixed Japanese/Latin text for WER.

    Uses fugashi (MeCab) morphological segmentation when available so that
    linguistic units are counted correctly:
        "図書館はどこですか" → ['図書', '館', 'は', 'どこ', 'です', 'か']

    Falls back to ASCII-run + character-level splitting when fugashi is
    not installed (e.g. CI environments without the MeCab dictionary).
    """
    norm = normalize_text(text)
    if not norm:
        return []
    tagger = _get_fugashi()
    if tagger is not None:
        try:
            return [w.surface for w in tagger(norm) if w.surface]
        except Exception:
            pass
    return _char_tokenize(norm)


def levenshtein(ref: List[str], hyp: List[str]) -> int:
    """Edit distance between two sequences (unit cost for S/D/I)."""
    n, m = len(ref), len(hyp)
    if n == 0:
        return m
    if m == 0:
        return n
    prev = list(range(m + 1))
    for i in range(1, n + 1):
        cur = [i] + [0] * m
        ref_i = ref[i - 1]
        for j in range(1, m + 1):
            cost = 0 if ref_i == hyp[j - 1] else 1
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
        prev = cur
    return prev[m]


def cer(reference: str, hypothesis: str) -> float:
    """Character Error Rate. Returns 0.0 for two empty strings."""
    ref = list(normalize_text(reference))
    hyp = list(normalize_text(hypothesis))
    if not ref:
        return 0.0 if not hyp else 1.0
    return levenshtein(ref, hyp) / len(ref)


def wer(reference: str, hypothesis: str) -> float:
    """Word Error Rate using the mixed JA/Latin tokenizer."""
    ref = tokenize(reference)
    hyp = tokenize(hypothesis)
    if not ref:
        return 0.0 if not hyp else 1.0
    return levenshtein(ref, hyp) / len(ref)


def mean(values: List[float]) -> float:
    return sum(values) / len(values) if values else 0.0
