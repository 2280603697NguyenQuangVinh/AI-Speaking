"""
evaluation_service.py — Workstream 6

Offline evaluation of the pitch accent analysis pipeline.
Feature extraction and ablation study for native vs non-native audio.
No DB, no ASR, no MinIO — runs on local audio files only.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Tuple

import librosa
import numpy as np


# ---------------------------------------------------------------------------
# Feature extraction (no transcript, no DB required)
# ---------------------------------------------------------------------------

@dataclass
class EvalFeatures:
    duration: float
    pause_ratio: float
    voiced_ratio: float
    f0_mean: float
    f0_std: float
    f0_range: float
    energy_variance: float


def extract_eval_features(audio_path: str) -> EvalFeatures:
    """
    Extract discriminative acoustic features from a local WAV file.
    Does not require transcript, DB, or external services.
    Uses PYIN for F0 (same algorithm as pitch_analysis_service).
    """
    y, sr = librosa.load(audio_path, sr=None, mono=True)
    duration = float(librosa.get_duration(y=y, sr=sr))
    if duration <= 0:
        duration = max(float(len(y)) / max(float(sr), 1.0), 1e-6)

    # Pause ratio via energy-based VAD
    intervals = librosa.effects.split(y, top_db=30)
    speech_time = sum((int(e) - int(s)) / float(sr) for s, e in intervals)
    pause_ratio = float(max(0.0, min(1.0, 1.0 - speech_time / duration)))

    # F0 via PYIN — same algorithm as pitch_analysis_service
    f0, _voiced_flag, _ = librosa.pyin(
        y,
        fmin=float(librosa.note_to_hz("C2")),
        fmax=float(librosa.note_to_hz("C7")),
        sr=sr,
    )
    voiced_mask = ~np.isnan(f0)
    voiced_ratio = float(voiced_mask.mean()) if voiced_mask.size > 0 else 0.0
    f0_valid = f0[voiced_mask]
    f0_mean = float(np.mean(f0_valid)) if f0_valid.size > 0 else 0.0
    f0_std = float(np.std(f0_valid)) if f0_valid.size > 0 else 0.0
    f0_range = float(f0_valid.max() - f0_valid.min()) if f0_valid.size > 0 else 0.0

    # Energy variance (temporal dynamics proxy)
    rms = librosa.feature.rms(y=y)[0]
    energy_variance = float(np.std(rms))

    return EvalFeatures(
        duration=round(duration, 3),
        pause_ratio=round(pause_ratio, 4),
        voiced_ratio=round(voiced_ratio, 4),
        f0_mean=round(f0_mean, 2),
        f0_std=round(f0_std, 2),
        f0_range=round(f0_range, 2),
        energy_variance=round(energy_variance, 6),
    )


# ---------------------------------------------------------------------------
# Ablation configurations
# ---------------------------------------------------------------------------

@dataclass
class AblationConfig:
    name: str
    feature_key: str        # attribute name on EvalFeatures
    higher_is_native: bool  # if True: higher value → predicted native


ABLATION_CONFIGS: List[AblationConfig] = [
    AblationConfig("pitch_range",     "f0_range",        higher_is_native=True),
    AblationConfig("f0_stability",    "voiced_ratio",    higher_is_native=True),
    AblationConfig("f0_variance",     "f0_std",          higher_is_native=False),
    AblationConfig("fluency_pause",   "pause_ratio",     higher_is_native=False),
    AblationConfig("energy_dynamics", "energy_variance", higher_is_native=True),
]

# Weights mirror production scoring philosophy:
# pitch 40% + voiced quality 30% + fluency 20% + energy dynamics 10%
HYBRID_WEIGHTS: Dict[str, Tuple[str, bool, float]] = {
    "pitch":   ("f0_range",        True,  0.40),
    "voiced":  ("voiced_ratio",    True,  0.30),
    "fluency": ("pause_ratio",     False, 0.20),
    "energy":  ("energy_variance", True,  0.10),
}


# ---------------------------------------------------------------------------
# Statistical helpers
# ---------------------------------------------------------------------------

def _normalize_population(values: List[float], invert: bool) -> List[float]:
    """Min-max normalize to [0, 100]; optionally invert so lower → higher score."""
    vmin, vmax = min(values), max(values)
    if vmax <= vmin:
        return [50.0] * len(values)
    normed = [(v - vmin) / (vmax - vmin) * 100.0 for v in values]
    return [100.0 - v for v in normed] if invert else normed


def _compute_auc(scores: List[float], is_native: List[bool]) -> float:
    """AUC via Mann-Whitney U. Assumes higher score → predicted native."""
    n_pos = sum(is_native)
    n_neg = len(is_native) - n_pos
    if n_pos == 0 or n_neg == 0:
        return 0.5
    native_scores = [s for s, l in zip(scores, is_native) if l]
    non_native_scores = [s for s, l in zip(scores, is_native) if not l]
    concordant = 0.0
    for s_pos in native_scores:
        for s_neg in non_native_scores:
            if s_pos > s_neg:
                concordant += 1.0
            elif s_pos == s_neg:
                concordant += 0.5
    return concordant / (n_pos * n_neg)


def _best_threshold_accuracy(
    scores: List[float], is_native: List[bool]
) -> Tuple[float, float]:
    """
    Returns (best_accuracy, best_threshold).
    Predicts native if score >= threshold; sweeps all unique score values.
    """
    if not scores:
        return 0.0, 0.0
    n = len(scores)
    best_acc, best_thr = 0.0, scores[0]
    for thr in sorted(set(scores)):
        correct = sum(1 for s, l in zip(scores, is_native) if (s >= thr) == l)
        acc = correct / n
        if acc > best_acc:
            best_acc, best_thr = acc, thr
    return round(best_acc, 4), round(best_thr, 2)


def _cohens_d(group1: List[float], group2: List[float]) -> float:
    """Cohen's d effect size: (mean1 - mean2) / pooled_std."""
    if len(group1) < 2 or len(group2) < 2:
        return 0.0
    m1 = sum(group1) / len(group1)
    m2 = sum(group2) / len(group2)
    var1 = sum((x - m1) ** 2 for x in group1) / (len(group1) - 1)
    var2 = sum((x - m2) ** 2 for x in group2) / (len(group2) - 1)
    pooled = math.sqrt((var1 + var2) / 2.0)
    return (m1 - m2) / pooled if pooled > 1e-8 else 0.0


# ---------------------------------------------------------------------------
# C0–C4 scoring-weight ablation (WS6)
# ---------------------------------------------------------------------------

@dataclass
class ScoringAblationConfig:
    name: str
    # Weights for each proxy feature (None = placeholder, skip computation)
    # Proxies: asr→voiced_ratio, pitch→f0_range, fluency→1-pause_ratio, dolphin→energy_variance
    weights: dict[str, float] | None


SCORING_ABLATION_CONFIGS: list[ScoringAblationConfig] = [
    ScoringAblationConfig("C0_asr_only",    {"asr": 1.0}),
    ScoringAblationConfig("C1_asr_fluency", {"asr": 0.5, "fluency": 0.5}),
    ScoringAblationConfig("C2_rule_engine", {"pitch": 0.6, "fluency": 0.2, "asr": 0.2}),
    ScoringAblationConfig("C3_ml_hybrid",   {"pitch": 0.4, "dolphin": 0.3, "fluency": 0.2, "asr": 0.1}),
    ScoringAblationConfig("C4_bilstm",      None),  # Phase 3 — not yet built
]

_PROXY_MAP = {
    "asr":     ("voiced_ratio",    True),   # higher voiced_ratio → better ASR
    "pitch":   ("f0_range",        True),   # higher f0_range → more pitch contrast
    "fluency": ("pause_ratio",     False),  # lower pause_ratio → more fluent
    "dolphin": ("energy_variance", True),   # higher energy variance → richer dynamics
}


def _compute_scoring_ablation(
    config: ScoringAblationConfig,
    population: list[EvalFeatures],
    is_native: list[bool],
) -> AblationMetrics:
    if config.weights is None:
        # Placeholder for unbuilt components
        n = len(population)
        return AblationMetrics(
            config_name=config.name,
            auc=0.5,
            mean_native=0.0,
            mean_non_native=0.0,
            separation=0.0,
            best_accuracy=0.5,
            best_threshold=50.0,
        )

    totals = [0.0] * len(population)
    for component, weight in config.weights.items():
        feat_key, higher_native = _PROXY_MAP[component]
        raw = [getattr(f, feat_key) for f in population]
        normed = _normalize_population(raw, invert=not higher_native)
        for i, v in enumerate(normed):
            totals[i] += v * weight

    scores = [round(t, 2) for t in totals]
    native_s = [s for s, l in zip(scores, is_native) if l]
    non_nat_s = [s for s, l in zip(scores, is_native) if not l]
    best_acc, best_thr = _best_threshold_accuracy(scores, is_native)
    return AblationMetrics(
        config_name=config.name,
        auc=round(_compute_auc(scores, is_native), 4),
        mean_native=round(sum(native_s) / len(native_s) if native_s else 0.0, 2),
        mean_non_native=round(sum(non_nat_s) / len(non_nat_s) if non_nat_s else 0.0, 2),
        separation=round(_cohens_d(native_s, non_nat_s), 4),
        best_accuracy=best_acc,
        best_threshold=best_thr,
    )


# ---------------------------------------------------------------------------
# Per-config ablation
# ---------------------------------------------------------------------------

@dataclass
class AblationMetrics:
    config_name: str
    auc: float
    mean_native: float
    mean_non_native: float
    separation: float       # Cohen's d (native - non_native)
    best_accuracy: float
    best_threshold: float


def compute_single_ablation(
    config: AblationConfig,
    feature_values: List[float],
    is_native: List[bool],
) -> AblationMetrics:
    scores = _normalize_population(feature_values, invert=not config.higher_is_native)
    native_scores = [s for s, l in zip(scores, is_native) if l]
    non_native_scores = [s for s, l in zip(scores, is_native) if not l]
    mean_n = sum(native_scores) / len(native_scores) if native_scores else 0.0
    mean_nn = sum(non_native_scores) / len(non_native_scores) if non_native_scores else 0.0
    auc = _compute_auc(scores, is_native)
    separation = _cohens_d(native_scores, non_native_scores)
    best_acc, best_thr = _best_threshold_accuracy(scores, is_native)
    return AblationMetrics(
        config_name=config.name,
        auc=round(auc, 4),
        mean_native=round(mean_n, 2),
        mean_non_native=round(mean_nn, 2),
        separation=round(separation, 4),
        best_accuracy=best_acc,
        best_threshold=best_thr,
    )


# ---------------------------------------------------------------------------
# Hybrid score (population-normalized weighted combination)
# ---------------------------------------------------------------------------

def compute_all_hybrid_scores(population: List[EvalFeatures]) -> List[float]:
    """
    Weighted combination of population-normalized features for all samples.
    Mirrors production scoring weights (pitch 40%, voiced 30%, fluency 20%, energy 10%).
    Returns one score per sample in [0, 100].
    """
    totals = [0.0] * len(population)
    for _key, (feat_key, higher_native, weight) in HYBRID_WEIGHTS.items():
        all_vals = [getattr(f, feat_key) for f in population]
        normed = _normalize_population(all_vals, invert=not higher_native)
        for i, n in enumerate(normed):
            totals[i] += n * weight
    return [round(t, 2) for t in totals]


# ---------------------------------------------------------------------------
# Full evaluation report
# ---------------------------------------------------------------------------

@dataclass
class PerFileResult:
    filename: str
    label: str            # "native" | "non_native"
    features: EvalFeatures
    hybrid_score: float


@dataclass
class EvaluationReport:
    run_at: str
    n_native: int
    n_non_native: int
    per_file: List[PerFileResult]
    ablation: List[AblationMetrics]


def build_report(results: List[PerFileResult], run_at: str) -> EvaluationReport:
    is_native = [r.label == "native" for r in results]

    ablation: List[AblationMetrics] = []
    for config in ABLATION_CONFIGS:
        values = [getattr(r.features, config.feature_key) for r in results]
        ablation.append(compute_single_ablation(config, values, is_native))

    # Hybrid config uses pre-computed scores
    hybrid_scores = [r.hybrid_score for r in results]
    native_hs = [s for s, l in zip(hybrid_scores, is_native) if l]
    non_native_hs = [s for s, l in zip(hybrid_scores, is_native) if not l]
    best_acc, best_thr = _best_threshold_accuracy(hybrid_scores, is_native)
    ablation.append(AblationMetrics(
        config_name="hybrid_all",
        auc=round(_compute_auc(hybrid_scores, is_native), 4),
        mean_native=round(sum(native_hs) / len(native_hs) if native_hs else 0.0, 2),
        mean_non_native=round(sum(non_native_hs) / len(non_native_hs) if non_native_hs else 0.0, 2),
        separation=round(_cohens_d(native_hs, non_native_hs), 4),
        best_accuracy=best_acc,
        best_threshold=best_thr,
    ))

    # C0–C4 scoring-weight ablation (WS6)
    population = [r.features for r in results]
    for scoring_cfg in SCORING_ABLATION_CONFIGS:
        ablation.append(_compute_scoring_ablation(scoring_cfg, population, is_native))

    return EvaluationReport(
        run_at=run_at,
        n_native=sum(is_native),
        n_non_native=sum(1 for l in is_native if not l),
        per_file=results,
        ablation=ablation,
    )
