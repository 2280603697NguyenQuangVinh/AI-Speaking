"""
scripts/process_collected_audio.py

Đọc toàn bộ audio trong backend/data/raw_audio/
→ Parse tên file → map sang câu đúng
→ Xuất metadata + training pairs

Usage:
    PYTHONPATH=backend python3 backend/scripts/process_collected_audio.py
"""
from __future__ import annotations

import json
import re
import sys
from collections import defaultdict
from pathlib import Path

# ---------------------------------------------------------------------------
# Sentence map: code → (sentence_id, text, level)
# XX = vị trí trong nhóm (chữ số đầu) + số nhóm (chữ số sau)
# ---------------------------------------------------------------------------
SENTENCE_MAP: dict[str, tuple[int, str, str]] = {
    "11": (1,  "水を飲みます",                              "N5"),
    "21": (2,  "日本語が好きです",                          "N5"),
    "31": (3,  "今日は学校に行きます",                      "N5"),
    "41": (4,  "これは何ですか",                            "N5"),
    "51": (5,  "ありがとうございます",                      "N5"),
    "12": (6,  "駅はどこですか",                            "N5"),
    "22": (7,  "駅はあそこです",                            "N5"),
    "32": (8,  "日本語が話せますか",                        "N5"),
    "42": (9,  "日本語が少し話せます",                      "N5"),
    "13": (10, "東京に行きたいです",                        "N5"),
    "23": (11, "友達と映画を見ました",                      "N5"),
    "33": (12, "毎朝コーヒーを飲みます",                    "N5"),
    "43": (13, "日本語を毎日勉強しています",                "N5"),
    "14": (14, "電車が遅れているので遅刻しそうです",        "N4"),
    "24": (15, "日本に来てから日本語が上手になりました",    "N4"),
    "34": (16, "もう少しゆっくり話していただけますか",      "N4"),
    "44": (17, "駅までどうやって行けばいいですか",          "N4"),
    "15": (18, "最近日本語の勉強が楽しくなってきました",    "N3"),
    "25": (19, "環境問題について真剣に考える必要があります", "N3"),
    "35": (20, "慣れるまでは難しいかもしれませんが頑張ります", "N3"),
}

_LEVEL_RE = re.compile(r'^n[345]$', re.IGNORECASE)
_CODE_RE  = re.compile(r'^\d{2}$')

BACKEND_ROOT = Path(__file__).resolve().parent.parent
RAW_AUDIO_DIR = BACKEND_ROOT / "data" / "raw_audio"
METADATA_OUT  = BACKEND_ROOT / "data" / "collected_audio_metadata.json"
PAIRS_OUT     = BACKEND_ROOT / "data" / "training_pairs.json"


# ---------------------------------------------------------------------------
# Parse
# ---------------------------------------------------------------------------

def parse_audio_file(filepath: Path) -> dict | None:
    """
    Parse một file WAV → record dict.
    Trả None nếu không nhận ra pattern.
    """
    if filepath.suffix.lower() != '.wav':
        return None

    stem  = filepath.stem         # bỏ .wav
    parts = stem.split('_')

    if len(parts) < 2:
        return None

    code = parts[-1]
    if not _CODE_RE.match(code):
        return None
    if code not in SENTENCE_MAP:
        return None

    sentence_id, sentence_text, sentence_level = SENTENCE_MAP[code]

    # --- Native ---
    if parts[0].lower() == 'native':
        return {
            "filepath":       str(filepath),
            "speaker_type":   "native",
            "speaker_name":   "máy_đọc",
            "level":          "native",
            "sentence_code":  code,
            "sentence_id":    sentence_id,
            "sentence_text":  sentence_text,
            "sentence_level": sentence_level,
        }

    # --- Learner ---
    level      = None
    name_parts = []
    for p in parts[:-1]:    # tất cả trừ code
        if _LEVEL_RE.match(p):
            level = p.upper()
        else:
            name_parts.append(p)

    if level is None:
        return None

    speaker_name = '_'.join(name_parts) if name_parts else 'unknown'

    return {
        "filepath":       str(filepath),
        "speaker_type":   "learner",
        "speaker_name":   speaker_name,
        "level":          level,
        "sentence_code":  code,
        "sentence_id":    sentence_id,
        "sentence_text":  sentence_text,
        "sentence_level": sentence_level,
    }


# ---------------------------------------------------------------------------
# Process
# ---------------------------------------------------------------------------

def process_all(raw_audio_dir: Path) -> tuple[list[dict], list[str]]:
    """Walk toàn bộ raw_audio/, parse từng .wav, trả (records, failed_names)."""
    records: list[dict] = []
    failed:  list[str]  = []

    for filepath in sorted(raw_audio_dir.rglob('*.wav')):
        rec = parse_audio_file(filepath)
        if rec is None:
            failed.append(filepath.name)
        else:
            records.append(rec)

    return records, failed


# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------

def export_metadata(records: list[dict], output_path: Path) -> dict:
    native_recs  = [r for r in records if r["speaker_type"] == "native"]
    learner_recs = [r for r in records if r["speaker_type"] == "learner"]

    learner_count: dict[str, int] = defaultdict(int)
    for r in learner_recs:
        learner_count[r["level"]] += 1

    # by_sentence
    by_sentence: dict[str, dict] = {}
    for code, (sid, text, slevel) in SENTENCE_MAP.items():
        key = str(sid)
        native_cnt  = sum(1 for r in native_recs  if r["sentence_id"] == sid)
        learner_cnt = sum(1 for r in learner_recs if r["sentence_id"] == sid)
        by_sentence[key] = {
            "code":    code,
            "text":    text,
            "level":   slevel,
            "native":  native_cnt,
            "learner": learner_cnt,
        }

    payload = {
        "total":          len(records),
        "native_count":   len(native_recs),
        "learner_count":  dict(learner_count),
        "by_sentence":    by_sentence,
        "records":        records,
    }

    output_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding='utf-8',
    )
    return payload


def generate_training_pairs(records: list[dict], output_path: Path) -> list[dict]:
    """
    Với mỗi learner audio, tìm native audio cùng sentence_id.
    Tạo pair dict và lưu ra JSON.
    """
    native_by_sid: dict[int, list[dict]] = defaultdict(list)
    for r in records:
        if r["speaker_type"] == "native":
            native_by_sid[r["sentence_id"]].append(r)

    pairs: list[dict] = []
    for r in records:
        if r["speaker_type"] != "learner":
            continue
        sid = r["sentence_id"]
        for native in native_by_sid.get(sid, []):
            pairs.append({
                "learner_filepath":  r["filepath"],
                "native_filepath":   native["filepath"],
                "sentence_id":       sid,
                "sentence_text":     r["sentence_text"],
                "sentence_level":    r["sentence_level"],
                "learner_name":      r["speaker_name"],
                "learner_jlpt":      r["level"],
            })

    output_path.write_text(
        json.dumps(pairs, ensure_ascii=False, indent=2),
        encoding='utf-8',
    )
    return pairs


# ---------------------------------------------------------------------------
# Coverage helpers
# ---------------------------------------------------------------------------

def _sentence_coverage(records: list[dict], speaker_type: str, level: str | None = None) -> int:
    """Số câu distinct có ít nhất 1 file của speaker_type (và level nếu có)."""
    sids = set()
    for r in records:
        if r["speaker_type"] != speaker_type:
            continue
        if level and r["level"] != level:
            continue
        sids.add(r["sentence_id"])
    return len(sids)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    print("=== process_collected_audio.py ===\n")

    if not RAW_AUDIO_DIR.exists():
        print(f"ERROR: {RAW_AUDIO_DIR} không tồn tại.")
        sys.exit(1)

    records, failed = process_all(RAW_AUDIO_DIR)

    total_found = len(records) + len(failed)
    print(f"Tổng files tìm thấy : {total_found}")
    print(f"Parse được          : {len(records)}")
    print(f"Không parse được    : {len(failed)}")
    if failed:
        for f in failed:
            print(f"  ✗ {f}")

    print()

    # Native
    native_recs = [r for r in records if r["speaker_type"] == "native"]
    native_coverage = _sentence_coverage(records, "native")
    print(f"Native              : {len(native_recs)} files, {native_coverage}/20 câu có coverage")

    # Learner by level
    for lvl in ("N5", "N4", "N3"):
        lvl_recs     = [r for r in records if r["speaker_type"] == "learner" and r["level"] == lvl]
        lvl_coverage = _sentence_coverage(records, "learner", lvl)
        speakers     = sorted({r["speaker_name"] for r in lvl_recs})
        print(f"Learner {lvl}          : {len(lvl_recs)} files, {lvl_coverage}/20 câu — speakers: {', '.join(speakers) or '—'}")

    # Export metadata
    metadata = export_metadata(records, METADATA_OUT)
    print(f"\nMetadata lưu tại   : {METADATA_OUT}")

    # Training pairs
    pairs = generate_training_pairs(records, PAIRS_OUT)
    print(f"Training pairs      : {len(pairs)} pairs → {PAIRS_OUT}")

    # Per-sentence summary
    print("\n--- Coverage từng câu ---")
    print(f"{'ID':>3}  {'Code':>4}  {'Lvl':>3}  Nat  Lrn  Text")
    print("-" * 75)
    for sid in range(1, 21):
        key  = str(sid)
        info = metadata["by_sentence"][key]
        flag = "⚠" if info["native"] == 0 or info["learner"] == 0 else " "
        print(f"{flag}{sid:>3}  {info['code']:>4}  {info['level']:>3}  "
              f"{info['native']:>3}  {info['learner']:>3}  {info['text']}")


if __name__ == "__main__":
    main()
