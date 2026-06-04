from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


SMALL_KANA = set("ぁぃぅぇぉゃゅょゎァィゥェォャュョヮ")
LONG_VOWEL = "ー"
DOUBLE_CONS = "っッ"


@dataclass
class Mora:
    surface: str
    index: int
    start_ms: Optional[float] = None
    end_ms: Optional[float] = None
    is_timing_estimated: bool = False


def katakana_to_hiragana(text: str) -> str:
    result: list[str] = []
    for ch in text:
        code = ord(ch)
        # Katakana block conversion by fixed offset.
        if 0x30A1 <= code <= 0x30F6:
            result.append(chr(code - 0x60))
        else:
            result.append(ch)
    return "".join(result)


def tokenize_mora(reading: str) -> list[Mora]:
    normalized = katakana_to_hiragana(reading or "").strip()
    if not normalized:
        return []

    mora_surfaces: list[str] = []
    i = 0
    while i < len(normalized):
        current = normalized[i]
        nxt = normalized[i + 1] if i + 1 < len(normalized) else None

        if nxt and nxt in SMALL_KANA:
            mora_surfaces.append(current + nxt)
            i += 2
            continue

        if current in SMALL_KANA and mora_surfaces:
            mora_surfaces[-1] += current
            i += 1
            continue

        if current == LONG_VOWEL:
            mora_surfaces.append(current)
            i += 1
            continue

        if current in DOUBLE_CONS:
            mora_surfaces.append(current)
            i += 1
            continue

        mora_surfaces.append(current)
        i += 1

    return [Mora(surface=s, index=idx) for idx, s in enumerate(mora_surfaces)]


def align_mora_timing(
    moras: list[Mora],
    word_start_ms: float,
    word_end_ms: float,
    asr_char_timestamps: list[dict] | None = None,
) -> list[Mora]:
    if not moras:
        return []

    if asr_char_timestamps:
        timestamps = [t for t in asr_char_timestamps if "start_ms" in t and "end_ms" in t]
        if len(timestamps) >= len(moras):
            for i, mora in enumerate(moras):
                ts = timestamps[i]
                mora.start_ms = float(ts["start_ms"])
                mora.end_ms = float(ts["end_ms"])
                mora.is_timing_estimated = False
            return moras

    duration = max(0.0, word_end_ms - word_start_ms)
    slot = duration / len(moras) if moras else 0.0
    for i, mora in enumerate(moras):
        mora.start_ms = word_start_ms + i * slot
        mora.end_ms = word_start_ms + (i + 1) * slot
        mora.is_timing_estimated = True
    return moras
