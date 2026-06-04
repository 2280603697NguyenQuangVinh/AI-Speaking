"""
scripts/acoustic_relabel.py — Bước 1: Acoustic Relabeling

Load collected_audio_metadata.json, extract F0 slope ở 300ms cuối,
gán nhãn 3-class: correct_question / correct_statement / flat_error.

Output: backend/data/acoustic_labels.json

Usage:
    PYTHONPATH=backend python3 backend/scripts/acoustic_relabel.py
"""
from __future__ import annotations

import json
from pathlib import Path
from collections import Counter

import librosa
import numpy as np

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

BACKEND_ROOT    = Path(__file__).resolve().parent.parent
META_PATH       = BACKEND_ROOT / "data" / "collected_audio_metadata.json"
OUTPUT_PATH     = BACKEND_ROOT / "data" / "acoustic_labels.json"
RAW_AUDIO_ROOT  = BACKEND_ROOT / "data" / "raw_audio"

SR          = 16000
HOP_LENGTH  = 512          # librosa pyin default
FMIN        = 70.0
FMAX        = 400.0
LAST_MS     = 300          # ms cuối để tính slope
MIN_VOICED  = 5            # voiced frames tối thiểu trong window
SLOPE_RISE  = +10.0        # Hz/100ms threshold → question
SLOPE_FALL  = -10.0        # Hz/100ms threshold → statement

# Frames trong 300ms: 0.3 * SR / HOP_LENGTH
LAST_FRAMES = int(LAST_MS / 1000.0 * SR / HOP_LENGTH)  # ≈ 9 frames

# Quy đổi slope Hz/frame → Hz/100ms
MS_PER_FRAME    = HOP_LENGTH / SR * 1000.0      # 32 ms/frame
FRAMES_PER_100MS = 100.0 / MS_PER_FRAME         # 3.125

_QUESTION_SUFFIXES = ("ですか", "ますか", "ませんか", "いいですか", "か", "の")


def intonation_from_text(text: str) -> str:
    return "question" if any(text.endswith(s) for s in _QUESTION_SUFFIXES) else "statement"


def relative_path(filepath: str) -> str:
    p = Path(filepath)
    try:
        return str(p.relative_to(RAW_AUDIO_ROOT))
    except ValueError:
        return p.name


def process_record(record: dict) -> dict:
    filepath     = record["filepath"]
    sentence_text = record.get("sentence_text", "")
    old_label    = intonation_from_text(sentence_text)

    base = {
        "file":                   relative_path(filepath),
        "speaker":                record.get("speaker_name", ""),
        "level":                  record.get("level", ""),
        "sentence_id":            record.get("sentence_id", 0),
        "old_label":              old_label,
        "new_label":              "insufficient_f0",
        "slope_per_100ms":        None,
        "f0_mean_last_300ms":     None,
        "voiced_frames_total":    0,
        "voiced_frames_last_300ms": 0,
    }

    # 1. Load audio (resample to SR)
    try:
        y, sr = librosa.load(filepath, sr=SR, mono=True)
    except Exception as exc:
        base["new_label"] = f"load_error: {exc}"
        return base

    # 2. Extract F0 via pyin
    try:
        f0, voiced_flag, _ = librosa.pyin(
            y,
            fmin=FMIN,
            fmax=FMAX,
            sr=SR,
            hop_length=HOP_LENGTH,
        )
    except Exception as exc:
        base["new_label"] = f"pyin_error: {exc}"
        return base

    # voiced_flag can be float probabilities or bool; normalize to bool
    if voiced_flag.dtype != bool:
        voiced_bool = voiced_flag > 0.5
    else:
        voiced_bool = voiced_flag

    # Also exclude NaN frames
    valid_mask = voiced_bool & ~np.isnan(f0)

    total_voiced = int(valid_mask.sum())
    base["voiced_frames_total"] = total_voiced

    # 3. Lấy 300ms cuối
    last_f0     = f0[-LAST_FRAMES:]
    last_valid  = valid_mask[-LAST_FRAMES:]
    voiced_last = int(last_valid.sum())
    base["voiced_frames_last_300ms"] = voiced_last

    if voiced_last < MIN_VOICED:
        base["new_label"] = "insufficient_f0"
        return base

    # Voiced F0 values in last window
    voiced_f0_last = last_f0[last_valid]
    base["f0_mean_last_300ms"] = round(float(np.mean(voiced_f0_last)), 2)

    # 4. Tính slope (Hz/frame) bằng polyfit bậc 1
    # Dùng index của voiced frames trong window, không chỉ giá trị
    indices = np.where(last_valid)[0].astype(np.float32)
    values  = last_f0[last_valid].astype(np.float32)
    coeffs  = np.polyfit(indices, values, 1)
    slope_hz_per_frame = float(coeffs[0])

    # Quy đổi sang Hz/100ms
    slope_per_100ms = slope_hz_per_frame * FRAMES_PER_100MS
    base["slope_per_100ms"] = round(slope_per_100ms, 2)

    # 5. Gán nhãn
    if slope_per_100ms > SLOPE_RISE:
        base["new_label"] = "correct_question"
    elif slope_per_100ms < SLOPE_FALL:
        base["new_label"] = "correct_statement"
    else:
        base["new_label"] = "flat_error"

    return base


def main() -> None:
    print("=== acoustic_relabel.py ===\n")

    meta = json.loads(META_PATH.read_text(encoding="utf-8"))
    records = meta["records"]
    print(f"Loaded {len(records)} records từ {META_PATH.name}\n")

    results = []
    for i, rec in enumerate(records, 1):
        name = Path(rec["filepath"]).name
        r = process_record(rec)
        status = (
            f"new={r['new_label']:20s} "
            f"slope={str(r['slope_per_100ms']):8s} "
            f"voiced_last={r['voiced_frames_last_300ms']}"
        )
        print(f"[{i:3d}/{len(records)}] {name:35s}  {status}")
        results.append(r)

    # ----- Distribution -----
    label_counts = Counter(r["new_label"] for r in results)
    total = len(results)
    skip_count = label_counts.get("insufficient_f0", 0)
    usable = total - skip_count

    print("\n" + "=" * 60)
    print("DISTRIBUTION:")
    for lbl in ["correct_question", "correct_statement", "flat_error"]:
        n = label_counts.get(lbl, 0)
        pct = n / total * 100
        print(f"  {lbl:22s}: {n:3d}  ({pct:.1f}%)")
    print(f"  {'insufficient_f0':22s}: {skip_count:3d}  (skip)")
    print(f"  Total usable: {usable}/{total}")

    # ----- 5 examples per class -----
    print("\n" + "=" * 60)
    for lbl in ["correct_question", "correct_statement", "flat_error"]:
        examples = [r for r in results if r["new_label"] == lbl][:5]
        print(f"\n{lbl.upper()} — {len(examples)} examples shown:")
        for ex in examples:
            print(f"  {ex['file']:50s}  slope={ex['slope_per_100ms']:7.2f}  old={ex['old_label']}")

    # ----- Label noise detection -----
    print("\n" + "=" * 60)
    print("LABEL NOISE (old=question nhưng new=flat_error):")
    noise_cases = [r for r in results if r["old_label"] == "question" and r["new_label"] == "flat_error"]
    if noise_cases:
        for ex in noise_cases:
            print(f"  {ex['file']:50s}  slope={ex['slope_per_100ms']:7.2f}  sid={ex['sentence_id']}")
    else:
        print("  Không có case nào.")

    print("\nLABEL NOISE (old=statement nhưng new=correct_question):")
    noise2 = [r for r in results if r["old_label"] == "statement" and r["new_label"] == "correct_question"]
    if noise2:
        for ex in noise2:
            print(f"  {ex['file']:50s}  slope={ex['slope_per_100ms']:7.2f}  sid={ex['sentence_id']}")
    else:
        print("  Không có case nào.")

    # ----- Save -----
    OUTPUT_PATH.write_text(json.dumps(results, ensure_ascii=False, indent=2))
    print(f"\nSaved {len(results)} records → {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
