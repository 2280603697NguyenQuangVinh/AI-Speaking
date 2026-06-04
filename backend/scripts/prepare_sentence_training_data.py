"""
scripts/prepare_sentence_training_data.py — Bước 6C / Retrain v2

v1: Thu thập test_audio cũ, F0 heuristics.
v2: Đọc training_pairs.json (128 learner+native pairs thật),
    derive label từ text câu, stratified 80/10/10 theo sentence_id.

Usage:
    # v1 (cũ):
    PYTHONPATH=backend python3 backend/scripts/prepare_sentence_training_data.py

    # v2 (data thật):
    PYTHONPATH=backend python3 backend/scripts/prepare_sentence_training_data.py --v2
"""
from __future__ import annotations

import argparse
import asyncio
import json
import random
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional

import librosa
import numpy as np

try:
    from app.core.config import settings
    from app.services.asr_service import ASRService
    from app.services.segmentation_service import segment_to_dict
except ImportError:
    print("ERROR: Run with PYTHONPATH=backend")
    sys.exit(1)

BACKEND_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR     = BACKEND_ROOT / "data"
OUTPUT_V1    = DATA_DIR / "sentence_training_data.json"
OUTPUT_V2    = DATA_DIR / "sentence_training_data_v2.json"
PAIRS_PATH   = DATA_DIR / "training_pairs.json"

N_FRAMES    = 100
RANDOM_SEED = 42
# v1 split
TRAIN_RATIO_V1, VAL_RATIO_V1 = 0.70, 0.15
# v2 split
TRAIN_RATIO_V2, VAL_RATIO_V2, TEST_RATIO_V2 = 0.80, 0.10, 0.10

asr = ASRService(model_name=settings.WHISPER_MODEL)

# ---------------------------------------------------------------------------
# Intonation label từ text (chính xác hơn F0 heuristics)
# ---------------------------------------------------------------------------
_QUESTION_SUFFIXES = ("か", "の", "ませんか", "ますか", "ですか", "いいですか")

def intonation_from_text(text: str) -> str:
    return "question" if any(text.endswith(s) for s in _QUESTION_SUFFIXES) else "statement"


# ---------------------------------------------------------------------------
# F0 extraction (dùng chung cho v1 và v2)
# ---------------------------------------------------------------------------

def _extract_f0_features(audio_path: str) -> Optional[Dict[str, Any]]:
    try:
        y, sr = librosa.load(audio_path, sr=None, mono=True)
        if len(y) / sr < 0.2:
            return None

        f0, voiced, _ = librosa.pyin(
            y,
            fmin=librosa.note_to_hz("C2"),
            fmax=librosa.note_to_hz("C7"),
            sr=sr,
        )
        voiced = np.where(np.isnan(voiced), False, voiced).astype(bool)
        if voiced.mean() < 0.1:
            return None

        f0_filled = np.nan_to_num(f0, nan=0.0)
        mx = f0_filled.max()
        f0_norm = f0_filled / mx if mx > 0 else f0_filled
        n = len(f0_norm)
        seq = np.interp(
            np.linspace(0, max(n - 1, 1), N_FRAMES),
            np.arange(n),
            f0_norm,
        ).tolist()

        voiced_f0 = f0[voiced & (f0 > 0)]
        return {
            "f0_sequence":  seq,
            "f0_mean":      float(np.mean(voiced_f0))  if len(voiced_f0) else 0.0,
            "f0_std":       float(np.std(voiced_f0))   if len(voiced_f0) else 0.0,
            "voiced_ratio": float(voiced.mean()),
            "duration":     float(len(y) / sr),
        }
    except Exception as exc:
        print(f"    F0 extract error: {exc}")
        return None


def _f0_similarity(learner_seq: list, native_seq: list) -> float:
    """Pearson correlation giữa 2 F0 sequences → score 0-100."""
    l = np.array(learner_seq, dtype=np.float32)
    n = np.array(native_seq,  dtype=np.float32)
    voiced = (l > 0.01) & (n > 0.01)
    if voiced.sum() < 10:
        return 0.0
    corr = np.corrcoef(l[voiced], n[voiced])[0, 1]
    if np.isnan(corr):
        return 0.0
    return float(max(0.0, corr * 100.0))


# ---------------------------------------------------------------------------
# V1: logic cũ — thu thập từ test_audio + raw_audio
# ---------------------------------------------------------------------------

def _collect_audio_files_v1() -> List[Dict[str, Any]]:
    entries: List[Dict[str, Any]] = []

    test_dir = BACKEND_ROOT / "test_audio"
    if test_dir.exists():
        for wav in sorted(test_dir.glob("*.wav")):
            name = wav.stem
            is_native = "non" not in name and "native" in name
            entries.append({"path": str(wav), "is_native": is_native, "source": "test_audio"})

    native_dir = DATA_DIR / "raw_audio" / "native" / "Audio"
    if native_dir.exists():
        for wav in sorted(native_dir.glob("*.wav")):
            entries.append({"path": str(wav), "is_native": True, "source": "native"})

    learner_dir = DATA_DIR / "raw_audio" / "learner"
    if learner_dir.exists():
        for wav in sorted(learner_dir.rglob("*.wav")):
            entries.append({"path": str(wav), "is_native": False, "source": "learner"})

    return entries


def _process_file_v1(entry: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    audio_path = entry["path"]
    is_native  = entry["is_native"]

    try:
        asr_result = asyncio.run(asr.transcribe(audio_path))
        transcript = asr_result.get("transcript", "").strip()
        if not transcript:
            return None
        confidence = float(asr_result.get("confidence", 0.0))
    except Exception as exc:
        print(f"    ASR error: {exc}")
        return None

    try:
        tokens = segment_to_dict(transcript)
    except Exception:
        tokens = []

    f0 = _extract_f0_features(audio_path)
    if f0 is None:
        return None

    seq = f0["f0_sequence"]
    last_quarter = seq[75:]
    lq_nonzero = [v for v in last_quarter if v > 0.01]
    intonation_type = "question" if (lq_nonzero and lq_nonzero[-1] > lq_nonzero[0]) else "statement"

    return {
        "audio_path":     audio_path,
        "transcript":     transcript,
        "is_native":      is_native,
        "source":         entry["source"],
        "asr_confidence": confidence,
        "tokens":         tokens,
        "f0_sequence":    f0["f0_sequence"],
        "f0_mean":        f0["f0_mean"],
        "f0_std":         f0["f0_std"],
        "voiced_ratio":   f0["voiced_ratio"],
        "duration":       f0["duration"],
        "intonation_type": intonation_type,
    }


# ---------------------------------------------------------------------------
# V2: logic mới — đọc từ training_pairs.json
# ---------------------------------------------------------------------------

def _stratified_split(samples: list, train_r: float, val_r: float, seed: int):
    """Split stratified theo sentence_id."""
    rng = random.Random(seed)
    by_sid: Dict[int, list] = defaultdict(list)
    for s in samples:
        by_sid[s["sentence_id"]].append(s)

    train, val, test = [], [], []
    for sid in sorted(by_sid):
        group = by_sid[sid][:]
        rng.shuffle(group)
        n = len(group)
        n_test  = max(1, round(n * (1 - train_r - val_r)))
        n_val   = max(1, round(n * val_r))
        n_train = n - n_val - n_test
        if n_train <= 0:
            # sentence có quá ít samples → tất cả vào train
            train.extend(group)
        else:
            train.extend(group[:n_train])
            val.extend(group[n_train:n_train + n_val])
            test.extend(group[n_train + n_val:])

    return train, val, test


def _process_pair_v2(pair: dict, native_f0_cache: dict) -> Optional[Dict[str, Any]]:
    """
    Xử lý 1 learner file. Native F0 được load từ cache (tránh load nhiều lần).
    Returns sample dict hoặc None nếu thất bại.
    """
    learner_path    = pair["learner_filepath"]
    native_path     = pair["native_filepath"]
    sentence_id     = pair["sentence_id"]
    sentence_text   = pair["sentence_text"]
    sentence_level  = pair["sentence_level"]
    learner_name    = pair["learner_name"]
    learner_jlpt    = pair["learner_jlpt"]

    # Label từ text (chính xác hơn F0 heuristics)
    intonation_type = intonation_from_text(sentence_text)

    # F0 learner
    f0_learner = _extract_f0_features(learner_path)
    if f0_learner is None:
        return None

    # F0 native (cached)
    if native_path not in native_f0_cache:
        native_f0_cache[native_path] = _extract_f0_features(native_path)
    f0_native = native_f0_cache[native_path]

    # Pitch similarity score
    if f0_native is not None:
        pitch_score = _f0_similarity(f0_learner["f0_sequence"], f0_native["f0_sequence"])
    else:
        pitch_score = 0.0

    # Bỏ qua audio quá nhiễu
    if pitch_score < 20.0 and f0_learner["voiced_ratio"] < 0.15:
        print(f"    SKIP: pitch_score={pitch_score:.1f}, voiced={f0_learner['voiced_ratio']:.2f}")
        return None

    # ASR
    try:
        asr_result = asyncio.run(asr.transcribe(learner_path))
        transcript = asr_result.get("transcript", "").strip()
        confidence = float(asr_result.get("confidence", 0.0))
    except Exception as exc:
        print(f"    ASR error: {exc}")
        transcript = sentence_text  # fallback về ground truth
        confidence = 0.0

    try:
        tokens = segment_to_dict(sentence_text)
    except Exception:
        tokens = []

    return {
        "audio_path":      learner_path,
        "transcript":      transcript,
        "sentence_text":   sentence_text,
        "sentence_id":     sentence_id,
        "sentence_level":  sentence_level,
        "is_native":       False,
        "source":          f"learner_{learner_jlpt}_{learner_name}",
        "asr_confidence":  confidence,
        "pitch_score":     round(pitch_score, 1),
        "tokens":          tokens,
        "f0_sequence":     f0_learner["f0_sequence"],
        "f0_mean":         f0_learner["f0_mean"],
        "f0_std":          f0_learner["f0_std"],
        "voiced_ratio":    f0_learner["voiced_ratio"],
        "duration":        f0_learner["duration"],
        "intonation_type": intonation_type,
    }


def _process_native_v2(native_path: str, sentence_id: int, sentence_text: str,
                        sentence_level: str) -> Optional[Dict[str, Any]]:
    intonation_type = intonation_from_text(sentence_text)
    f0 = _extract_f0_features(native_path)
    if f0 is None:
        return None

    try:
        tokens = segment_to_dict(sentence_text)
    except Exception:
        tokens = []

    return {
        "audio_path":      native_path,
        "transcript":      sentence_text,
        "sentence_text":   sentence_text,
        "sentence_id":     sentence_id,
        "sentence_level":  sentence_level,
        "is_native":       True,
        "source":          "native",
        "asr_confidence":  1.0,
        "pitch_score":     100.0,
        "tokens":          tokens,
        "f0_sequence":     f0["f0_sequence"],
        "f0_mean":         f0["f0_mean"],
        "f0_std":          f0["f0_std"],
        "voiced_ratio":    f0["voiced_ratio"],
        "duration":        f0["duration"],
        "intonation_type": intonation_type,
    }


# ---------------------------------------------------------------------------
# Main v1
# ---------------------------------------------------------------------------

def main_v1() -> None:
    print("=== prepare_sentence_training_data.py (v1) ===")
    entries = _collect_audio_files_v1()
    print(f"Found {len(entries)} audio files")

    rng = random.Random(RANDOM_SEED)
    rng.shuffle(entries)

    samples: List[Dict[str, Any]] = []
    failed = 0

    for i, entry in enumerate(entries, 1):
        path_short = Path(entry["path"]).name
        print(f"[{i:3d}/{len(entries)}] {path_short} (native={entry['is_native']})", end=" ")
        sample = _process_file_v1(entry)
        if sample is None:
            print("SKIP")
            failed += 1
        else:
            print(f"OK  transcript={sample['transcript'][:20]!r}")
            samples.append(sample)

    print(f"\nProcessed: {len(samples)} OK, {failed} failed/skipped")

    n = len(samples)
    n_train = int(n * TRAIN_RATIO_V1)
    n_val   = int(n * VAL_RATIO_V1)
    train   = samples[:n_train]
    val     = samples[n_train:n_train + n_val]
    test    = samples[n_train + n_val:]

    output = {
        "meta": {
            "total":          n,
            "train":          len(train),
            "val":            len(val),
            "test":           len(test),
            "n_frames":       N_FRAMES,
            "native_count":   sum(1 for s in samples if s["is_native"]),
            "learner_count":  sum(1 for s in samples if not s["is_native"]),
        },
        "train": train,
        "val":   val,
        "test":  test,
    }

    OUTPUT_V1.write_text(json.dumps(output, ensure_ascii=False, indent=2))
    print(f"\nSaved: {OUTPUT_V1}")
    print(f"  train={len(train)} | val={len(val)} | test={len(test)}")


# ---------------------------------------------------------------------------
# Main v2
# ---------------------------------------------------------------------------

def main_v2() -> None:
    print("=== prepare_sentence_training_data.py (v2 — data thật) ===\n")

    if not PAIRS_PATH.exists():
        print(f"ERROR: {PAIRS_PATH} not found. Run process_collected_audio.py first.")
        sys.exit(1)

    pairs = json.loads(PAIRS_PATH.read_text(encoding="utf-8"))
    print(f"Loaded {len(pairs)} training pairs từ {PAIRS_PATH.name}\n")

    native_f0_cache: dict = {}
    samples: List[Dict[str, Any]] = []
    failed = 0

    # --- Learner files ---
    print("--- Xử lý learner files ---")
    for i, pair in enumerate(pairs, 1):
        name = Path(pair["learner_filepath"]).name
        print(f"[{i:3d}/{len(pairs)}] {name}", end="  ")
        sample = _process_pair_v2(pair, native_f0_cache)
        if sample is None:
            print("SKIP")
            failed += 1
        else:
            print(f"OK  pitch={sample['pitch_score']:.0f}  label={sample['intonation_type']}")
            samples.append(sample)

    # --- Native files (thêm vào training set) ---
    print("\n--- Xử lý native files ---")
    seen_native: set = set()
    for pair in pairs:
        key = (pair["native_filepath"], pair["sentence_id"])
        if key in seen_native:
            continue
        seen_native.add(key)
        name = Path(pair["native_filepath"]).name
        print(f"  native: {name}", end="  ")
        sample = _process_native_v2(
            pair["native_filepath"],
            pair["sentence_id"],
            pair["sentence_text"],
            pair["sentence_level"],
        )
        if sample is None:
            print("SKIP")
            failed += 1
        else:
            print(f"OK  label={sample['intonation_type']}")
            samples.append(sample)

    print(f"\nTotal: {len(samples)} OK, {failed} failed/skipped")

    # --- Label distribution ---
    q_count = sum(1 for s in samples if s["intonation_type"] == "question")
    s_count = sum(1 for s in samples if s["intonation_type"] == "statement")
    print(f"Label: statement={s_count}, question={q_count}")

    # --- Stratified split 80/10/10 theo sentence_id ---
    train, val, test = _stratified_split(
        samples, TRAIN_RATIO_V2, VAL_RATIO_V2, RANDOM_SEED
    )

    output = {
        "meta": {
            "version":         "v2",
            "total":           len(samples),
            "train":           len(train),
            "val":             len(val),
            "test":            len(test),
            "n_frames":        N_FRAMES,
            "native_count":    sum(1 for s in samples if s["is_native"]),
            "learner_count":   sum(1 for s in samples if not s["is_native"]),
            "question_count":  q_count,
            "statement_count": s_count,
        },
        "train": train,
        "val":   val,
        "test":  test,
    }

    OUTPUT_V2.write_text(json.dumps(output, ensure_ascii=False, indent=2))
    print(f"\nSaved: {OUTPUT_V2}")
    print(f"  train={len(train)} | val={len(val)} | test={len(test)}")
    print(f"  native={output['meta']['native_count']} | learner={output['meta']['learner_count']}")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--v2", action="store_true", help="Dùng data thật từ training_pairs.json")
    args = parser.parse_args()
    if args.v2:
        main_v2()
    else:
        main_v1()


if __name__ == "__main__":
    main()
