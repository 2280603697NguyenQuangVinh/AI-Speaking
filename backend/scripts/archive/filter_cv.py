"""
backend/scripts/filter_cv.py

Filter Common Voice Japanese validated.tsv → prosody training data.
Convert MP3 → WAV 16kHz, extract F0 contours.

Usage:
    cd "/Users/thaian/AI Speaking Analytics"
    PYTHONPATH=backend python3 backend/scripts/filter_cv.py
"""
from __future__ import annotations

import json
import os
import re
from collections import Counter
from pathlib import Path

import librosa
import numpy as np
import pandas as pd
import soundfile as sf

CV_PATH    = Path("/Users/thaian/AI Speaking Analytics/backend/data/cv-corpus-25.0-2026-03-09/ja")
OUTPUT_DIR = Path("/Users/thaian/AI Speaking Analytics/backend/data/prosody_data/cv")

MAX_QUESTIONS  = 500
MAX_STATEMENTS = 1500
SEED = 42
MAX_CHARS = 30
MIN_VOICED_RATIO = 0.3
MIN_VOTES = 2

SKIP_PATTERNS    = re.compile(r'です|ます|でした|ました')
LATIN_PATTERN    = re.compile(r'[A-Za-z]{3,}')
QUESTION_PATTERN = re.compile(r'[かな？?]$')
STATEMENT_PATTERN = re.compile(r'[くるいよなね][。]?$')


def extract_f0(wav_path: str) -> tuple[list | None, float]:
    """Returns (f0_100_frames, voiced_ratio) or (None, ratio) if skip."""
    try:
        y, sr = librosa.load(wav_path, sr=16000)
        f0, voiced_flag, _ = librosa.pyin(
            y, fmin=70.0, fmax=400.0, sr=sr, hop_length=256
        )
    except Exception:
        return None, 0.0

    voiced_ratio = float(np.sum(voiced_flag) / max(len(voiced_flag), 1))
    if voiced_ratio < MIN_VOICED_RATIO:
        return None, voiced_ratio

    f0_voiced = f0.copy()
    f0_voiced[~voiced_flag] = np.nan

    nans = np.isnan(f0_voiced)
    if np.all(nans):
        return None, voiced_ratio

    x = np.arange(len(f0_voiced))
    f0_voiced[nans] = np.interp(x[nans], x[~nans], f0_voiced[~nans])

    mean_f0 = float(np.mean(f0_voiced))
    std_f0  = float(np.std(f0_voiced))
    if std_f0 < 1e-6:
        return None, voiced_ratio

    f0_norm = (f0_voiced - mean_f0) / std_f0
    f0_100  = np.interp(
        np.linspace(0, len(f0_norm) - 1, 100),
        np.arange(len(f0_norm)),
        f0_norm,
    )
    return f0_100.tolist(), voiced_ratio


def convert_mp3_to_wav(mp3_path: str, wav_path: str) -> bool:
    try:
        y, sr = librosa.load(mp3_path, sr=16000)
        sf.write(wav_path, y, sr)
        return True
    except Exception:
        return False


def main() -> None:
    print("=== filter_cv.py ===")
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    wav_out = OUTPUT_DIR / "wav"
    wav_out.mkdir(exist_ok=True)

    # 1. Read validated.tsv
    tsv_path = CV_PATH / "validated.tsv"
    print(f"Reading {tsv_path} ...")
    df = pd.read_csv(
        tsv_path,
        sep="\t",
        usecols=["path", "sentence", "up_votes", "down_votes", "age", "gender"],
        dtype={"up_votes": "Int64", "down_votes": "Int64"},
        low_memory=False,
    )
    total_validated = len(df)
    print(f"Total validated: {total_validated}")

    # 2. Filter
    df = df.dropna(subset=["sentence", "path"])
    df["up_votes"]   = df["up_votes"].fillna(0).astype(int)
    df["down_votes"] = df["down_votes"].fillna(0).astype(int)

    mask = (
        (df["up_votes"] > df["down_votes"]) &
        (df["sentence"].str.len() <= MAX_CHARS) &
        (~df["sentence"].str.contains(SKIP_PATTERNS.pattern, regex=True, na=False)) &
        (~df["sentence"].str.contains(LATIN_PATTERN.pattern, regex=True, na=False)) &
        ((df["up_votes"] + df["down_votes"]) >= MIN_VOTES)
    )
    df = df[mask].reset_index(drop=True)

    df["is_question"] = df["sentence"].str.contains(QUESTION_PATTERN.pattern, regex=True, na=False)
    df_q = df[df["is_question"]].copy()
    df_s = df[~df["is_question"] & df["sentence"].str.contains(STATEMENT_PATTERN.pattern, regex=True, na=False)].copy()

    print(f"After text filter: {len(df_q) + len(df_s)} ({(len(df_q)+len(df_s))/total_validated*100:.1f}%)")
    print(f"  Questions:  {len(df_q)}")
    print(f"  Statements: {len(df_s)}")

    # 3. Sample balanced
    rng = np.random.default_rng(SEED)
    if len(df_q) > MAX_QUESTIONS:
        df_q = df_q.sample(n=MAX_QUESTIONS, random_state=SEED).reset_index(drop=True)
    if len(df_s) > MAX_STATEMENTS:
        df_s = df_s.sample(n=MAX_STATEMENTS, random_state=SEED).reset_index(drop=True)

    df_sampled = pd.concat([df_q, df_s], ignore_index=True)
    print(f"Sampled: {len(df_sampled)} ({len(df_q)} Q + {len(df_s)} S)")

    # 4. Convert MP3 → WAV + extract F0
    clips_dir = CV_PATH / "clips"
    records = []
    skipped = 0
    convert_fail = 0

    for i, row in df_sampled.iterrows():
        mp3_path = clips_dir / row["path"]
        if not mp3_path.exists():
            skipped += 1
            continue

        stem = Path(row["path"]).stem
        wav_path = wav_out / f"{stem}.wav"

        if not convert_mp3_to_wav(str(mp3_path), str(wav_path)):
            convert_fail += 1
            skipped += 1
            continue

        f0_contour, voiced_ratio = extract_f0(str(wav_path))
        if f0_contour is None:
            skipped += 1
            try:
                wav_path.unlink(missing_ok=True)
            except Exception:
                pass
            continue

        sentence_type = "question" if row["is_question"] else "statement"
        rec = {
            "id":            stem,
            "text":          row["sentence"],
            "sentence_type": sentence_type,
            "wav_path":      f"prosody_data/cv/wav/{stem}.wav",
            "f0_contour":    f0_contour,
            "voiced_ratio":  round(voiced_ratio, 3),
            "source":        "cv",
            "age":           str(row.get("age", "")),
            "gender":        str(row.get("gender", "")),
            "up_votes":      int(row["up_votes"]),
            "down_votes":    int(row["down_votes"]),
        }
        records.append(rec)

        if (i + 1) % 200 == 0:
            print(f"  Progress: {i+1}/{len(df_sampled)} — OK={len(records)} skip={skipped}")

    ok = len(records)

    # 5. Distribution stats
    gender_counts = Counter(r["gender"] for r in records)
    age_counts    = Counter(r["age"]    for r in records)

    # 6. Save
    meta_path = Path("/Users/thaian/AI Speaking Analytics/backend/data/prosody_data/cv_metadata.json")
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(records, f, ensure_ascii=False, indent=2)

    n_q = sum(1 for r in records if r["sentence_type"] == "question")
    n_s = sum(1 for r in records if r["sentence_type"] == "statement")

    print(f"\n┌─────────────────────────────────┐")
    print(f"│ Common Voice Filter Results     │")
    print(f"│ Total validated: {total_validated:<14} │")
    print(f"│ After text filter: {len(df_q)+len(df_s):<12} │")
    print(f"│   Questions: {n_q:<19} │")
    print(f"│   Statements: {n_s:<18} │")
    print(f"│ Sampled: {len(df_sampled):<23} │")
    print(f"│ After MP3→WAV + F0: {ok:<11} │")
    print(f"│ Skipped: {skipped:<23} │")
    print(f"│ Gender dist:                    │")
    for g, c in sorted(gender_counts.items()):
        print(f"│   {g[:20]:<20}: {c:<7} │")
    print(f"│ Age dist:                       │")
    for a, c in sorted(age_counts.items()):
        print(f"│   {str(a)[:20]:<20}: {c:<7} │")
    print(f"└─────────────────────────────────┘")
    print(f"Saved: {meta_path}")


if __name__ == "__main__":
    main()
