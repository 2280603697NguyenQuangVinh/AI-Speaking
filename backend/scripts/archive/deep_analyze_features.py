"""
deep_analyze_features.py

Deep feature analysis: native vs learner, by sentence type.
KHÔNG train, KHÔNG đổi label. Chỉ analyze.
"""

import json
import numpy as np
import librosa
from pathlib import Path
from scipy import stats as scipy_stats

BASE = Path(__file__).resolve().parent.parent
DATA = BASE / "data"


# ─── Audio helpers ────────────────────────────────────────────────────────────

def resolve_path(wav_path: str) -> Path:
    p = Path(wav_path)
    return p if p.is_absolute() else DATA / wav_path


def extract_raw_features(wav_path: str):
    """Returns (raw_final_slope, raw_pitch_range) or (None, None)."""
    try:
        p = resolve_path(wav_path)
        if not p.exists():
            return None, None
        y, sr = librosa.load(str(p), sr=16000)
        f0, voiced_flag, _ = librosa.pyin(
            y, fmin=70, fmax=400, sr=sr, hop_length=256
        )
        voiced_f0 = f0[voiced_flag]
        if len(voiced_f0) < 10:
            return None, None

        pitch_range = float(
            np.percentile(voiced_f0, 95) - np.percentile(voiced_f0, 5)
        )

        # last 500ms of voiced frames → slope Hz/100ms
        frames_500ms = max(10, int(0.5 * sr / 256))
        tail = voiced_f0[-frames_500ms:]
        x = np.arange(len(tail))
        slope_per_frame = float(np.polyfit(x, tail, 1)[0])
        frame_ms = 256.0 / 16000.0 * 1000.0   # ≈ 16 ms
        slope_per_100ms = slope_per_frame * (100.0 / frame_ms)

        return slope_per_100ms, pitch_range
    except Exception:
        return None, None


# ─── Stats helpers ────────────────────────────────────────────────────────────

def cohens_d(a, b):
    if len(a) < 2 or len(b) < 2:
        return 0.0
    pooled = (np.std(a) + np.std(b)) / 2.0
    return abs(np.mean(a) - np.mean(b)) / pooled if pooled > 1e-9 else 0.0


def fmt(vals):
    return (f"mean={np.mean(vals):+7.2f}  std={np.std(vals):6.2f}  "
            f"med={np.median(vals):+7.2f}  skew={scipy_stats.skew(vals):+5.2f}")


def print_group(stype_label, n_data, l_data, features):
    """n_data / l_data: dicts feature→list."""
    print(f"┌─────────────────────────────────────────────────────────┐")
    print(f"│ {stype_label:<55} │")
    print(f"│                                                         │")
    for fname, fkey in features:
        nv = n_data[fkey]
        lv = l_data[fkey]
        d  = cohens_d(nv, lv)
        print(f"│  {fname}:")
        print(f"│    Native:  {fmt(nv)}")
        print(f"│    Learner: {fmt(lv)}")
        print(f"│    Sep (Cohen's d): {d:.3f}")
        print(f"│")
    print(f"└─────────────────────────────────────────────────────────┘")
    print()


# ─── ASCII histogram ──────────────────────────────────────────────────────────

def ascii_hist(native_vals, learner_vals, feature_name, stype, n_bins=10):
    combined = native_vals + learner_vals
    lo, hi   = np.percentile(combined, 2), np.percentile(combined, 98)
    edges    = np.linspace(lo, hi, n_bins + 1)

    n_counts, _ = np.histogram(native_vals,  bins=edges)
    l_counts, _ = np.histogram(learner_vals, bins=edges)

    # normalize to max 12 chars
    n_max = max(n_counts.max(), 1)
    l_max = max(l_counts.max(), 1)
    scale = 12

    print(f"  {feature_name} — {stype.upper()}:")
    print(f"  {'Bin':>14}   {'Native':^12}  {'Learner':^12}")
    for i in range(n_bins):
        lo_b, hi_b = edges[i], edges[i + 1]
        n_bar = "█" * int(round(n_counts[i] / n_max * scale))
        l_bar = "█" * int(round(l_counts[i] / l_max * scale))
        tag = ""
        if feature_name == "raw_final_slope" and stype == "question" and lo_b > 15:
            tag = " ← over-rise zone?"
        print(f"  {lo_b:+7.1f}~{hi_b:+7.1f}  {n_bar:<12}  {l_bar:<12}{tag}")
    print()


# ─── Main ─────────────────────────────────────────────────────────────────────

def main():
    dataset = json.loads((BASE / "data/prosody_data/dataset.json").read_text())

    print(f"Loaded {len(dataset)} samples. Extracting raw features...")

    rows = []
    skip = 0
    for d in dataset:
        sl, rng = extract_raw_features(d["wav_path"])
        if sl is None:
            skip += 1
            continue
        rows.append({
            "source":        d["source"],
            "sentence_type": d["sentence_type"],
            "slope":         sl,
            "pitch_range":   rng,
            "corr":          d["corr"],
            "dtw_sim":       d["dtw_sim"],
        })
    print(f"  OK={len(rows)}, skip={skip}")
    print()

    def group(stype, source_tag):
        is_native = source_tag == "native"
        return [
            r for r in rows
            if r["sentence_type"] == stype
            and (r["source"] != "learner") == is_native
        ]

    qn = group("question",  "native")
    ql = group("question",  "learner")
    sn = group("statement", "native")
    sl = group("statement", "learner")

    def extract(grp, key):
        return [r[key] for r in grp]

    features = [
        ("raw_final_slope (Hz/100ms)", "slope"),
        ("raw_pitch_range (Hz)",       "pitch_range"),
        ("corr",                       "corr"),
        ("dtw_sim",                    "dtw_sim"),
    ]

    # ── PART 1: Stats ─────────────────────────────────────────────────────────
    for (stype_label, nat, lea) in [
        (f"QUESTION — Native (N={len(qn)}) vs Learner (N={len(ql)})", qn, ql),
        (f"STATEMENT — Native (N={len(sn)}) vs Learner (N={len(sl)})", sn, sl),
    ]:
        n_data = {fkey: extract(nat, fkey) for _, fkey in features}
        l_data = {fkey: extract(lea, fkey) for _, fkey in features}
        print_group(stype_label, n_data, l_data, features)

    # ── Over-rise detection (questions) ───────────────────────────────────────
    qn_slopes = extract(qn, "slope")
    ql_slopes = extract(ql, "slope")

    n_pos   = sum(1 for x in qn_slopes if x > 0)
    l_pos   = sum(1 for x in ql_slopes if x > 0)
    n_hi    = sum(1 for x in qn_slopes if x > 15)
    l_hi    = sum(1 for x in ql_slopes if x > 15)
    n_mean  = np.mean(qn_slopes)
    n_std   = np.std(qn_slopes)
    over_thresh = n_mean + 1.5 * n_std
    l_over  = sum(1 for x in ql_slopes if x > over_thresh)

    print("Over-rise detection (câu hỏi):")
    print(f"  Native  slope > 0:   {n_pos:3d}/{len(qn_slopes)}  ({100*n_pos/len(qn_slopes):.1f}%)")
    print(f"  Learner slope > 0:   {l_pos:3d}/{len(ql_slopes)}  ({100*l_pos/len(ql_slopes):.1f}%)")
    print(f"  Native  slope > +15: {n_hi:3d}/{len(qn_slopes)}  ({100*n_hi/len(qn_slopes):.1f}%)")
    print(f"  Learner slope > +15: {l_hi:3d}/{len(ql_slopes)}  ({100*l_hi/len(ql_slopes):.1f}%)")
    print(f"  Over-rise threshold: {over_thresh:+.1f} Hz/100ms")
    print(f"  Learner over-rise:   {l_over}/{len(ql_slopes)}  ({100*l_over/len(ql_slopes):.1f}%)")
    print()

    # ── PART 2: ASCII Histograms ───────────────────────────────────────────────
    print("=" * 60)
    print("PART 2 — ASCII Histograms")
    print("=" * 60)
    print()

    for stype, nat, lea in [("question", qn, ql), ("statement", sn, sl)]:
        for fname, fkey in [
            ("raw_final_slope", "slope"),
            ("raw_pitch_range", "pitch_range"),
            ("corr",            "corr"),
        ]:
            ascii_hist(extract(nat, fkey), extract(lea, fkey), fname, stype)

    # ── PART 3: Auto conclusions ───────────────────────────────────────────────
    print("=" * 60)
    print("PART 3 — Kết luận tự động")
    print("=" * 60)
    print()

    # Best feature overall
    all_seps = {}
    all_native  = [r for r in rows if r["source"] != "learner"]
    all_learner = [r for r in rows if r["source"] == "learner"]
    for fname, fkey in features:
        nv = extract(all_native,  fkey)
        lv = extract(all_learner, fkey)
        all_seps[fname] = cohens_d(nv, lv)

    # Best by type
    q_seps, s_seps = {}, {}
    for fname, fkey in features:
        q_seps[fname] = cohens_d(extract(qn, fkey), extract(ql, fkey))
        s_seps[fname] = cohens_d(extract(sn, fkey), extract(sl, fkey))

    best_all = max(all_seps, key=all_seps.get)
    best_q   = max(q_seps,   key=q_seps.get)
    best_s   = max(s_seps,   key=s_seps.get)

    print(f"  Best separating feature overall: {best_all} (sep={all_seps[best_all]:.3f})")
    print(f"  Best for questions:              {best_q} (sep={q_seps[best_q]:.3f})")
    print(f"  Best for statements:             {best_s} (sep={s_seps[best_s]:.3f})")
    print()

    # Over-rise
    over_rise = l_hi > n_hi * 1.5
    print(f"  Over-rise detected in learner questions: {'YES' if over_rise else 'NO'}")
    print()

    # Hypothesis checks
    print("  Hypothesis:")
    qn_slope_std = np.std(qn_slopes)
    ql_slope_std = np.std(ql_slopes)
    if ql_slope_std > qn_slope_std * 1.5:
        print("  → Learner questions: high variance, possible over-rise pattern")
    else:
        print(f"  → Learner question slope std ({ql_slope_std:.2f}) ≤ 1.5× native "
              f"({qn_slope_std:.2f}) — no clear over-rise pattern")

    qn_corr = np.mean(extract(qn, "corr"))
    ql_corr = np.mean(extract(ql, "corr"))
    if ql_corr < qn_corr - 0.2:
        print("  → Learner questions: contour mismatch (shape/timing deviation)")
    else:
        print(f"  → Learner question corr ({ql_corr:.3f}) within 0.2 of native "
              f"({qn_corr:.3f}) — no clear contour mismatch")

    sn_corr = np.mean(extract(sn, "corr"))
    sl_corr = np.mean(extract(sl, "corr"))
    if sl_corr < sn_corr - 0.2:
        print("  → Learner statements: contour mismatch (shape/timing deviation)")
    else:
        print(f"  → Learner statement corr ({sl_corr:.3f}) within 0.2 of native "
              f"({sn_corr:.3f}) — no clear contour mismatch")
    print()


if __name__ == "__main__":
    main()
