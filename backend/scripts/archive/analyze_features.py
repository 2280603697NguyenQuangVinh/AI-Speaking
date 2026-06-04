"""
analyze_features.py

Phân tích feature distribution: native vs learner.
KHÔNG train model, KHÔNG đổi label.
"""

import json
import numpy as np
import librosa
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent  # backend/
DATA = BASE / "data"


def resolve_wav_path(wav_path: str) -> Path:
    p = Path(wav_path)
    if p.is_absolute():
        return p
    # relative paths in metadata: "prosody_data/jsut/wav/..."
    return DATA / wav_path


def extract_raw_features(wav_path: str):
    """
    Returns (raw_final_slope, raw_pitch_range) or (None, None) on failure.
    raw_final_slope: Hz/100ms từ 500ms cuối voiced frames (KHÔNG normalize)
    raw_pitch_range: percentile 95-5 của voiced F0 (Hz)
    """
    try:
        p = resolve_wav_path(wav_path)
        if not p.exists():
            return None, None

        y, sr = librosa.load(str(p), sr=16000)
        f0, voiced_flag, _ = librosa.pyin(
            y, fmin=70, fmax=400, sr=sr, hop_length=256
        )

        voiced_f0 = f0[voiced_flag]
        if len(voiced_f0) < 10:
            return None, None

        # raw_pitch_range: Hz span of voiced frames
        pitch_range = float(
            np.percentile(voiced_f0, 95) - np.percentile(voiced_f0, 5)
        )

        # raw_final_slope: từ 500ms cuối voiced frames
        # hop_length=256, sr=16000 → 1 frame ≈ 16ms
        # 500ms ≈ 31 frames
        frames_500ms = max(10, int(0.5 * sr / 256))
        tail_f0 = voiced_f0[-frames_500ms:]

        # slope Hz / 100ms
        # 100ms = 100/16 = 6.25 frames
        x = np.arange(len(tail_f0))
        slope_per_frame = float(np.polyfit(x, tail_f0, 1)[0])
        slope_per_100ms = slope_per_frame * (100.0 / (256.0 / 16000.0 * 1000.0))

        return slope_per_100ms, pitch_range
    except Exception:
        return None, None


def separation(native_vals, learner_vals):
    """Cohen's d approximation."""
    mn, sn = np.mean(native_vals), np.std(native_vals)
    ml, sl = np.mean(learner_vals), np.std(learner_vals)
    pooled_std = (sn + sl) / 2.0
    if pooled_std < 1e-9:
        return 0.0
    return abs(mn - ml) / pooled_std


def stats(vals):
    return np.mean(vals), np.std(vals)


def main():
    dataset = json.loads((BASE / "data/prosody_data/dataset.json").read_text())

    native_samples  = [d for d in dataset if d["source"] != "learner"]
    learner_samples = [d for d in dataset if d["source"] == "learner"]

    print(f"Loaded: {len(native_samples)} native, {len(learner_samples)} learner")
    print("Extracting raw audio features (tốn ~1-2 phút)...")

    # Collect raw features
    def collect(samples):
        slopes, ranges = [], []
        skip = 0
        for s in samples:
            sl, rng = extract_raw_features(s["wav_path"])
            if sl is None:
                skip += 1
                continue
            slopes.append(sl)
            ranges.append(rng)
        return slopes, ranges, skip

    n_slopes, n_ranges, n_skip = collect(native_samples)
    l_slopes, l_ranges, l_skip = collect(learner_samples)

    print(f"  Native:  {len(n_slopes)} OK, {n_skip} skip")
    print(f"  Learner: {len(l_slopes)} OK, {l_skip} skip")

    # dtw_sim / corr already in dataset
    n_dtw  = [d["dtw_sim"]  for d in native_samples]
    l_dtw  = [d["dtw_sim"]  for d in learner_samples]
    n_corr = [d["corr"]     for d in native_samples]
    l_corr = [d["corr"]     for d in learner_samples]

    # ── Summary table ─────────────────────────────────────────────────────────
    features = {
        "raw_final_slope (Hz/100ms)": (n_slopes, l_slopes),
        "raw_pitch_range (Hz)":       (n_ranges, l_ranges),
        "dtw_sim (từ dataset)":       (n_dtw,    l_dtw),
        "corr (từ dataset)":          (n_corr,   l_corr),
    }

    sep_scores = {}
    print()
    print("┌──────────────────────────────────────────────────────┐")
    print("│  Feature Distribution: Native vs Learner             │")
    for name, (nv, lv) in features.items():
        mn, sn = stats(nv)
        ml, sl = stats(lv)
        sep = separation(nv, lv)
        sep_scores[name] = sep
        print("│                                                      │")
        print(f"│  {name:<36}         │")
        print(f"│    Native:  mean={mn:+7.2f}  std={sn:6.2f}               │")
        print(f"│    Learner: mean={ml:+7.2f}  std={sl:6.2f}               │")
        print(f"│    Separation: {sep:.3f} std units                      │")
    print("│                                                      │")

    best = max(sep_scores, key=sep_scores.get)
    worst = min(sep_scores, key=sep_scores.get)
    print("│  KẾT LUẬN:                                           │")
    print(f"│    Feature tốt nhất: {best[:24]:<24}          │")
    print(f"│      sep={sep_scores[best]:.3f}                                     │")
    print(f"│    Feature yếu nhất: {worst[:24]:<24}          │")
    print(f"│      sep={sep_scores[worst]:.3f}                                     │")
    print("└──────────────────────────────────────────────────────┘")

    # ── Breakdown by sentence_type ────────────────────────────────────────────
    def by_type(samples, feat_list, stype):
        idxs = [i for i, s in enumerate(samples) if s["sentence_type"] == stype]
        return [feat_list[i] for i in idxs if i < len(feat_list)]

    print()
    print("Breakdown theo sentence_type:")
    for stype in ["question", "statement"]:
        ns = by_type(native_samples,  n_slopes, stype)
        ls = by_type(learner_samples, l_slopes, stype)
        nr = by_type(native_samples,  n_ranges, stype)
        lr = by_type(learner_samples, l_ranges, stype)

        print(f"  {stype.upper()} (N={len(native_samples)}, L={len(learner_samples)}):")
        if ns and ls:
            print(f"    raw_final_slope: N={np.mean(ns):+.2f} Hz/100ms "
                  f"vs L={np.mean(ls):+.2f} Hz/100ms  "
                  f"(sep={separation(ns,ls):.3f})")
        if nr and lr:
            print(f"    raw_pitch_range: N={np.mean(nr):.1f} Hz "
                  f"vs L={np.mean(lr):.1f} Hz  "
                  f"(sep={separation(nr,lr):.3f})")


if __name__ == "__main__":
    main()
