"""
generate_pseudo_labels.py

Tạo dataset_v2.json với asymmetric pseudo-label.

STATEMENT label (corr tốt nhất, sep=0.811):
  pseudo_label = 0.55*corr + 0.35*dtw_sim + 0.10*rhythm_norm
  (slope bỏ — sep=0.100, gần vô dụng)

QUESTION:
  pseudo_label = None
  use_rule_evaluator = True
  → QuestionContourEvaluator xử lý runtime
  (learner score cao hơn native trên DTW/corr → formula không đáng tin)

Model input (train_mlp.py sau): Wav2Vec2 embeddings + raw F0 + acoustic features
"""

import json
import re
import numpy as np
import librosa
from pathlib import Path
from dtaidistance import dtw


BASE = Path(__file__).resolve().parent.parent  # backend/


# ─── Label computation ────────────────────────────────────────────────────────

def compute_raw_scores(f0: list, ref_f0: list) -> dict:
    """Tính DTW, corr, rhythm — dùng chung cho cả Q và S."""
    f0_arr  = np.array(f0,     dtype=np.float64)
    ref_arr = np.array(ref_f0, dtype=np.float64)

    try:
        dist    = float(dtw.distance(f0_arr, ref_arr))
        dtw_sim = 1.0 / (1.0 + dist / 100.0)
    except Exception:
        dtw_sim = 0.5

    try:
        corr = float(np.corrcoef(f0_arr, ref_arr)[0, 1])
        corr = max(0.0, corr)
    except Exception:
        corr = 0.0

    diffs        = np.abs(np.diff(f0_arr))
    rhythm_norm  = float(min(1.0, np.std(diffs) / 2.0))

    return {
        "dtw_sim":     round(dtw_sim, 4),
        "corr":        round(corr, 4),
        "rhythm_norm": round(rhythm_norm, 4),
    }


def compute_statement_label(scores: dict, voiced_ratio: float) -> float:
    """Statement: corr×0.55 + dtw×0.35 + rhythm×0.10.
    voiced_ratio thử nghiệm: không cải thiện gap (native≈learner), bỏ.
    """
    label = (
        0.55 * scores["corr"]
        + 0.35 * scores["dtw_sim"]
        + 0.10 * scores["rhythm_norm"]
    )
    return float(np.clip(label, 0.0, 1.0))


# ─── F0 extraction for learner audio ─────────────────────────────────────────

def extract_f0_from_audio(audio_path: str):
    """
    Returns (f0_100_frames_list, voiced_ratio) or (None, 0.0) on failure.
    """
    try:
        y, sr = librosa.load(audio_path, sr=16000)
        f0, voiced_flag, _ = librosa.pyin(
            y, fmin=70, fmax=400, sr=sr, hop_length=256
        )
        voiced_ratio = float(np.sum(voiced_flag) / len(voiced_flag))
        if voiced_ratio < 0.3:
            return None, voiced_ratio

        f0_voiced = f0.copy().astype(np.float64)
        f0_voiced[~voiced_flag] = np.nan
        if np.all(np.isnan(f0_voiced)):
            return None, 0.0

        # Interpolate NaN
        idx = np.arange(len(f0_voiced))
        mask = np.isnan(f0_voiced)
        f0_voiced[mask] = np.interp(idx[mask], idx[~mask], f0_voiced[~mask])

        mean_f0 = np.mean(f0_voiced)
        std_f0 = np.std(f0_voiced)
        if std_f0 < 1e-6:
            return None, voiced_ratio

        f0_norm = (f0_voiced - mean_f0) / std_f0
        f0_100 = np.interp(
            np.linspace(0, len(f0_norm) - 1, 100),
            np.arange(len(f0_norm)),
            f0_norm,
        )
        return f0_100.tolist(), voiced_ratio
    except Exception:
        return None, 0.0


# ─── Main ─────────────────────────────────────────────────────────────────────

def main():
    # Load metadata
    jsut = json.loads((BASE / "data/prosody_data/jsut_metadata.json").read_text())
    cv   = json.loads((BASE / "data/prosody_data/cv_metadata.json").read_text())
    refs = json.loads((BASE / "data/prosody_data/jsut_references.json").read_text())

    learner_raw = json.loads((BASE / "data/collected_audio_metadata.json").read_text())
    learner_records = (
        learner_raw.get("records", [])
        if isinstance(learner_raw, dict)
        else learner_raw
    )

    references = {
        "question": refs["question"],
        "statement": refs["statement"],
    }

    dataset = []

    def make_entry(base: dict, stype: str, f0: list,
                   voiced_ratio: float, scores: dict) -> dict:
        entry = {**base, "sentence_type": stype,
                 "f0_contour": f0, "voiced_ratio": voiced_ratio,
                 **scores}
        if stype == "statement":
            entry["pseudo_label"]       = compute_statement_label(scores, voiced_ratio)
            entry["use_rule_evaluator"] = False
        else:
            entry["pseudo_label"]       = None
            entry["use_rule_evaluator"] = True
        return entry

    # ── Process native (JSUT + CV) ──────────────────────────────────────────
    for sample in jsut + cv:
        f0    = sample["f0_contour"]
        stype = sample["sentence_type"]
        ref   = references[stype]
        scores = compute_raw_scores(f0, ref)
        base   = {"id": sample["id"], "source": sample["source"],
                  "wav_path": sample["wav_path"]}
        dataset.append(make_entry(
            base, stype, f0, sample.get("voiced_ratio", 0.7), scores
        ))

    # ── Process learner ─────────────────────────────────────────────────────
    skipped = 0
    for record in learner_records:
        filepath   = record.get("filepath", "")
        transcript = record.get("sentence_text", record.get("transcript", ""))

        if not filepath or not transcript:
            skipped += 1
            continue
        if not Path(filepath).exists():
            skipped += 1
            continue

        f0, voiced_ratio = extract_f0_from_audio(filepath)
        if f0 is None:
            skipped += 1
            continue

        is_question = bool(re.search(r"[かな？?]$", transcript))
        stype  = "question" if is_question else "statement"
        scores = compute_raw_scores(f0, references[stype])
        base   = {"id": record.get("id", filepath),
                  "source": "learner", "wav_path": filepath}
        dataset.append(make_entry(base, stype, f0, voiced_ratio, scores))

    # ── Save as dataset_v2.json ──────────────────────────────────────────────
    out_path = BASE / "data/prosody_data/dataset_v2.json"
    out_path.write_text(
        json.dumps(dataset, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    # ── Report (statement only) ──────────────────────────────────────────────
    def stmt(lst):
        return [d for d in lst if d["sentence_type"] == "statement"]

    native  = [d for d in dataset if d["source"] != "learner"]
    learner = [d for d in dataset if d["source"] == "learner"]

    sn = stmt(native)
    sl = stmt(learner)
    qn = [d for d in native  if d["sentence_type"] == "question"]
    ql = [d for d in learner if d["sentence_type"] == "question"]

    sn_labels = [d["pseudo_label"] for d in sn]
    sl_labels = [d["pseudo_label"] for d in sl]

    n_mean = np.mean(sn_labels)
    l_mean = np.mean(sl_labels) if sl_labels else 0.0
    n_std  = np.std(sn_labels)
    l_std  = np.std(sl_labels) if sl_labels else 0.0
    gap    = n_mean - l_mean

    high = sum(1 for l in sn_labels + sl_labels if l > 0.7)
    mid  = sum(1 for l in sn_labels + sl_labels if 0.4 <= l <= 0.7)
    low  = sum(1 for l in sn_labels + sl_labels if l < 0.4)
    total_s = len(sn_labels) + len(sl_labels)

    print(f"""
┌──────────────────────────────────────────────────────┐
│  dataset_v2.json — STATEMENT samples only            │
│  (Question: use_rule_evaluator=True, no label)       │
├──────────────────────────────────────────────────────┤
│  Statement native:  N={len(sn):4d}                         │
│    Mean={n_mean:.3f}  Std={n_std:.3f}                       │
│                                                      │
│  Statement learner: N={len(sl):4d}  (skipped={skipped})            │
│    Mean={l_mean:.3f}  Std={l_std:.3f}                       │
│                                                      │
│  Gap: {gap:.3f}  {'✅ OK (>0.15)' if gap > 0.15 else '⚠️  THẤP (<0.15)'}                    │
│                                                      │
│  Statement dist (N={total_s}):                          │
│    High  (>0.7) : {high:4d}  ({high/total_s*100:4.1f}%)               │
│    Mid (0.4-0.7): {mid:4d}  ({mid/total_s*100:4.1f}%)               │
│    Low   (<0.4) : {low:4d}  ({low/total_s*100:4.1f}%)               │
│                                                      │
│  Question: N={len(qn)+len(ql):4d} (native={len(qn)}, learner={len(ql)})        │
│    → use_rule_evaluator=True (no label)              │
│                                                      │
│  Saved → data/prosody_data/dataset_v2.json           │
└──────────────────────────────────────────────────────┘
""")


if __name__ == "__main__":
    main()
