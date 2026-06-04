import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.services.evaluation_service import (  # noqa: E402
    ABLATION_CONFIGS,
    SCORING_ABLATION_CONFIGS,
    AblationConfig,
    EvalFeatures,
    PerFileResult,
    _best_threshold_accuracy,
    _cohens_d,
    _compute_auc,
    _normalize_population,
    build_report,
    compute_all_hybrid_scores,
    compute_single_ablation,
)


# ---------------------------------------------------------------------------
# Statistical helpers
# ---------------------------------------------------------------------------

def test_compute_auc_perfect_separation():
    scores = [100.0, 90.0, 80.0, 20.0, 10.0, 5.0]
    is_native = [True, True, True, False, False, False]
    assert _compute_auc(scores, is_native) == 1.0


def test_compute_auc_no_separation():
    scores = [50.0] * 6
    is_native = [True, True, True, False, False, False]
    assert _compute_auc(scores, is_native) == 0.5


def test_compute_auc_all_same_label_returns_half():
    assert _compute_auc([80.0, 60.0], [True, True]) == 0.5


def test_cohens_d_large_effect():
    g1 = [10.0, 11.0, 9.0, 10.5]
    g2 = [5.0, 6.0, 4.0, 5.5]
    assert _cohens_d(g1, g2) > 3.0


def test_cohens_d_identical_groups():
    g = [5.0, 5.0, 5.0]
    assert _cohens_d(g, g) == 0.0


def test_best_threshold_accuracy_perfect():
    scores = [100.0, 90.0, 10.0, 5.0]
    is_native = [True, True, False, False]
    acc, thr = _best_threshold_accuracy(scores, is_native)
    assert acc == 1.0
    assert thr == 90.0


def test_best_threshold_accuracy_empty():
    acc, thr = _best_threshold_accuracy([], [])
    assert acc == 0.0


def test_normalize_population_no_invert():
    values = [0.0, 50.0, 100.0]
    result = _normalize_population(values, invert=False)
    assert result[0] == 0.0
    assert result[2] == 100.0


def test_normalize_population_invert():
    values = [0.0, 100.0]
    result = _normalize_population(values, invert=True)
    assert result[0] == 100.0
    assert result[1] == 0.0


def test_normalize_population_uniform_returns_50():
    result = _normalize_population([5.0, 5.0, 5.0], invert=False)
    assert all(v == 50.0 for v in result)


# ---------------------------------------------------------------------------
# Ablation
# ---------------------------------------------------------------------------

def test_compute_single_ablation_high_auc():
    config = AblationConfig("test", "f0_range", higher_is_native=True)
    values = [200.0, 180.0, 50.0, 30.0]
    is_native = [True, True, False, False]
    metrics = compute_single_ablation(config, values, is_native)
    assert metrics.config_name == "test"
    assert metrics.auc == 1.0
    assert metrics.mean_native > metrics.mean_non_native
    assert metrics.separation > 0.0


def test_compute_single_ablation_invert():
    # lower pause_ratio = better (native speaks more fluently)
    config = AblationConfig("pause", "pause_ratio", higher_is_native=False)
    values = [0.1, 0.15, 0.6, 0.7]
    is_native = [True, True, False, False]
    metrics = compute_single_ablation(config, values, is_native)
    assert metrics.auc == 1.0
    assert metrics.mean_native > metrics.mean_non_native


# ---------------------------------------------------------------------------
# Hybrid score
# ---------------------------------------------------------------------------

_NATIVE_LIKE = EvalFeatures(
    duration=3.0,
    pause_ratio=0.1,
    voiced_ratio=0.85,
    f0_mean=160.0,
    f0_std=15.0,
    f0_range=120.0,
    energy_variance=0.06,
)

_NON_NATIVE_LIKE = EvalFeatures(
    duration=2.5,
    pause_ratio=0.6,
    voiced_ratio=0.35,
    f0_mean=120.0,
    f0_std=45.0,
    f0_range=30.0,
    energy_variance=0.01,
)


def test_compute_all_hybrid_scores_length():
    scores = compute_all_hybrid_scores([_NATIVE_LIKE, _NON_NATIVE_LIKE])
    assert len(scores) == 2


def test_compute_all_hybrid_scores_ordering():
    scores = compute_all_hybrid_scores([_NATIVE_LIKE, _NON_NATIVE_LIKE])
    assert scores[0] > scores[1]


def test_compute_all_hybrid_scores_range():
    scores = compute_all_hybrid_scores([_NATIVE_LIKE, _NON_NATIVE_LIKE])
    assert all(0.0 <= s <= 100.0 for s in scores)


# ---------------------------------------------------------------------------
# Full report
# ---------------------------------------------------------------------------

def _make_results() -> list[PerFileResult]:
    pop = [_NATIVE_LIKE, _NON_NATIVE_LIKE]
    scores = compute_all_hybrid_scores(pop)
    return [
        PerFileResult("native_01.wav", "native", _NATIVE_LIKE, scores[0]),
        PerFileResult("non_native_01.wav", "non_native", _NON_NATIVE_LIKE, scores[1]),
    ]


def test_build_report_counts():
    report = build_report(_make_results(), "2026-04-25T00:00:00+00:00")
    assert report.n_native == 1
    assert report.n_non_native == 1


def test_build_report_ablation_includes_hybrid():
    report = build_report(_make_results(), "2026-04-25T00:00:00+00:00")
    names = [m.config_name for m in report.ablation]
    assert "hybrid_all" in names


def test_build_report_ablation_length():
    report = build_report(_make_results(), "2026-04-25T00:00:00+00:00")
    # 5 acoustic + 1 hybrid_all + 5 C0-C4 scoring ablation configs
    assert len(report.ablation) == len(ABLATION_CONFIGS) + 1 + len(SCORING_ABLATION_CONFIGS)


def test_build_report_hybrid_auc_high():
    # With clearly separable features, hybrid AUC should be 1.0
    report = build_report(_make_results(), "2026-04-25T00:00:00+00:00")
    hybrid = next(m for m in report.ablation if m.config_name == "hybrid_all")
    assert hybrid.auc == 1.0
