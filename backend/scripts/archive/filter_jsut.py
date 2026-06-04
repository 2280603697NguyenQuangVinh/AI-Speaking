"""
backend/scripts/filter_jsut.py

Filter JSUT basic5000 → prosody training data.
Extract F0 contours + build reference prototypes per sentence type.

Usage:
    cd "/Users/thaian/AI Speaking Analytics"
    PYTHONPATH=backend python3 backend/scripts/filter_jsut.py
"""
from __future__ import annotations

import json
import os
import re
import shutil
from pathlib import Path

import librosa
import numpy as np

JSUT_PATH = Path("/Users/thaian/AI Speaking Analytics/backend/data/jsut_ver1.1")
OUTPUT_DIR = Path("/Users/thaian/AI Speaking Analytics/backend/data/prosody_data/jsut")
TRANSCRIPT = JSUT_PATH / "basic5000" / "transcript_utf8.txt"
WAV_DIR    = JSUT_PATH / "basic5000" / "wav"

MAX_QUESTIONS  = 400
MAX_STATEMENTS = 400
SEED = 42
MAX_CHARS = 25
MIN_VOICED_RATIO = 0.3

SKIP_PATTERNS = re.compile(r'です|ます|でした|ました')
NUMBER_PATTERN = re.compile(r'[0-9０-９]{2,}')
QUESTION_PATTERN = re.compile(r'[かな][？?]?$|[？?]$')
VOICED_PATTERN   = re.compile(r'[くるいよなねがをはにもでから][？?。]?$')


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


def main() -> None:
    print("=== filter_jsut.py ===")
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    wav_out = OUTPUT_DIR / "wav"
    wav_out.mkdir(exist_ok=True)

    # 1. Read transcript
    entries: list[dict] = []
    with open(TRANSCRIPT, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or ":" not in line:
                continue
            uid, text = line.split(":", 1)
            entries.append({"id": uid.strip(), "text": text.strip()})

    total = len(entries)
    print(f"Total basic5000: {total}")

    # 2. Filter
    questions, statements = [], []
    for e in entries:
        text = e["text"]
        if len(text) > MAX_CHARS:
            continue
        if SKIP_PATTERNS.search(text):
            continue
        if NUMBER_PATTERN.search(text):
            continue
        if not (WAV_DIR / f"{e['id']}.wav").exists():
            continue

        if QUESTION_PATTERN.search(text):
            e["sentence_type"] = "question"
            questions.append(e)
        elif VOICED_PATTERN.search(text):
            e["sentence_type"] = "statement"
            statements.append(e)

    print(f"After filter: {len(questions) + len(statements)}")
    print(f"  Questions:  {len(questions)}")
    print(f"  Statements: {len(statements)}")

    # 3. Sample balanced
    rng = np.random.default_rng(SEED)
    if len(questions) > MAX_QUESTIONS:
        idx = rng.choice(len(questions), MAX_QUESTIONS, replace=False)
        questions = [questions[i] for i in sorted(idx)]
    if len(statements) > MAX_STATEMENTS:
        idx = rng.choice(len(statements), MAX_STATEMENTS, replace=False)
        statements = [statements[i] for i in sorted(idx)]

    sampled = questions + statements
    print(f"Sampled: {len(sampled)} ({len(questions)} Q + {len(statements)} S)")

    # 4. Extract F0 + copy WAV
    records = []
    skipped = 0
    q_f0s, s_f0s = [], []

    for i, e in enumerate(sampled):
        src = WAV_DIR / f"{e['id']}.wav"
        dst = wav_out / f"{e['id']}.wav"
        shutil.copy2(src, dst)

        f0_contour, voiced_ratio = extract_f0(str(src))
        if f0_contour is None:
            skipped += 1
            continue

        rec = {
            "id": e["id"],
            "text": e["text"],
            "sentence_type": e["sentence_type"],
            "wav_path": f"prosody_data/jsut/wav/{e['id']}.wav",
            "f0_contour": f0_contour,
            "voiced_ratio": round(voiced_ratio, 3),
            "source": "jsut",
        }
        records.append(rec)

        if e["sentence_type"] == "question":
            q_f0s.append(f0_contour)
        else:
            s_f0s.append(f0_contour)

        if (i + 1) % 100 == 0:
            print(f"  Progress: {i+1}/{len(sampled)}")

    ok = len(records)
    print(f"F0 extracted OK: {ok}")
    print(f"Skipped (low voiced/flat): {skipped}")

    # 5. Reference prototypes
    references = {}
    if q_f0s:
        references["question"]   = np.mean(q_f0s, axis=0).tolist()
        references["n_question"] = len(q_f0s)
    if s_f0s:
        references["statement"]   = np.mean(s_f0s, axis=0).tolist()
        references["n_statement"] = len(s_f0s)

    # 6. Save
    meta_path = Path("/Users/thaian/AI Speaking Analytics/backend/data/prosody_data/jsut_metadata.json")
    ref_path  = Path("/Users/thaian/AI Speaking Analytics/backend/data/prosody_data/jsut_references.json")

    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(records, f, ensure_ascii=False, indent=2)
    with open(ref_path, "w", encoding="utf-8") as f:
        json.dump(references, f, ensure_ascii=False, indent=2)

    print(f"\n┌─────────────────────────────────┐")
    print(f"│ JSUT Filter Results             │")
    print(f"│ Total basic5000: {total:<16} │")
    print(f"│ After filter: {len(questions)+len(statements):<18} │")
    print(f"│   Questions: {len(q_f0s):<19} │")
    print(f"│   Statements: {len(s_f0s):<18} │")
    print(f"│ Sampled: {len(sampled):<23} │")
    print(f"│ F0 extracted OK: {ok:<15} │")
    print(f"│ Skipped (low voiced): {skipped:<10} │")
    print(f"└─────────────────────────────────┘")
    print(f"Saved: {meta_path}")
    print(f"Saved: {ref_path}")


if __name__ == "__main__":
    main()
