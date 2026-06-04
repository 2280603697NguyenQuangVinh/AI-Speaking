"""
sentence_analysis_service.py — Bước 6E

Phân tích phát âm câu đơn: F0 extraction + Bi-LSTM intonation prediction
+ MeCab segmentation + token-level pitch score.

Public API:
    analyze_sentence(audio_path, transcript) → SentenceAnalysisResult
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

import librosa
import numpy as np

from app.services.segmentation_service import segment_to_dict

_BACKEND_ROOT = Path(__file__).parent.parent.parent
N_FRAMES = 100

# Lazy-loaded model + path (resolved from model_registry at first use)
_model      = None
_model_path: Path | None = None
_label_map  = {"statement": 0, "question": 1}
_inv_label  = {0: "statement", 1: "question"}


def _resolve_model_path() -> Path | None:
    """Lấy model_path từ model_registry (is_active=True, model_type=sentence_bilstm).
    Fallback về v1 hardcoded nếu DB không có hoặc lỗi."""
    try:
        from app.core.db import get_session
        from app.models.db_models import ModelRegistry
        with get_session() as db:
            row = (
                db.query(ModelRegistry)
                .filter(
                    ModelRegistry.model_type == "sentence_bilstm",
                    ModelRegistry.is_active == True,
                )
                .first()
            )
        if row is None:
            return None
        p = Path(row.model_path)
        if not p.is_absolute():
            p = _BACKEND_ROOT / p
        return p if p.exists() else None
    except Exception as exc:
        import logging
        logging.getLogger(__name__).warning(
            "Failed to resolve sentence model from DB, using fallback: %s", exc,
        )
        fallback = _BACKEND_ROOT / "data" / "models" / "sentence_bilstm_v1.pt"
        return fallback if fallback.exists() else None


def _load_model():
    global _model, _model_path
    if _model is not None:
        return _model
    resolved = _resolve_model_path()
    if resolved is None:
        return None
    _model_path = resolved
    try:
        import torch
        ckpt = torch.load(_model_path, map_location="cpu", weights_only=False)

        from app.ml.train_sentence_model import SentenceBiLSTM  # noqa: F401 — local import
        cfg = ckpt["config"]
        m = SentenceBiLSTM(
            input_size=cfg["input_size"],
            hidden=cfg["hidden"],
            n_classes=cfg["n_classes"],
        )
        m.load_state_dict(ckpt["model_state"])
        m.eval()
        _model = m
        return _model
    except Exception as exc:
        import logging
        logging.getLogger(__name__).warning(
            "Failed to load sentence BiLSTM model from %s: %s", resolved, exc,
        )
        return None


def _extract_f0(audio_path: str, duration: Optional[float] = None):
    """Extract smoothed F0 contour and per-frame HL labels."""
    y, sr = librosa.load(audio_path, sr=None, mono=True, duration=duration)
    f0, voiced, _ = librosa.pyin(
        y,
        fmin=librosa.note_to_hz("C2"),
        fmax=librosa.note_to_hz("C7"),
        sr=sr,
    )
    voiced = np.where(np.isnan(voiced), False, voiced).astype(bool)
    times_ms = librosa.times_like(f0, sr=sr) * 1000.0

    voiced_f0 = f0[voiced & ~np.isnan(f0)]
    if len(voiced_f0) == 0:
        return f0, voiced, times_ms, 0.0, 0.0

    mean_f0 = float(np.mean(voiced_f0))
    std_f0 = float(np.std(voiced_f0)) if len(voiced_f0) > 1 else 1.0
    return f0, voiced, times_ms, mean_f0, std_f0


def _f0_to_sequence(f0: np.ndarray) -> np.ndarray:
    """Normalize F0 and resample to N_FRAMES."""
    f0_filled = np.nan_to_num(f0, nan=0.0)
    mx = f0_filled.max()
    if mx > 0:
        f0_norm = f0_filled / mx
    else:
        f0_norm = f0_filled
    n = len(f0_norm)
    return np.interp(
        np.linspace(0, max(n - 1, 1), N_FRAMES),
        np.arange(n),
        f0_norm,
    ).astype(np.float32)


@dataclass
class TokenScore:
    surface: str
    reading: str
    is_particle: bool
    pitch_score: float          # 0.0–100.0, heuristic
    detected_accent_type: str
    expected_accent_type: str
    is_error: bool
    context_effect: str         # "low", "mid", "high"
    feedback_vi: str


@dataclass
class SentenceAnalysisResult:
    sentence: str
    sentence_score: float
    intonation_type: str        # "statement" | "question"
    f0_contour: List[dict]      # [{time_ms, f0_hz, hl_label}]
    tokens: List[TokenScore]
    overall_feedback_vi: str
    skip_reason: Optional[str] = None
    score_breakdown: Optional[dict] = None
    intonation_feedback_vi: Optional[str] = None


def _heuristic_token_score(
    token_surface: str,
    is_particle: bool,
    f0_segment: np.ndarray,
    voiced_segment: np.ndarray,
) -> tuple[float, str, str, bool, str]:
    """
    Simple heuristic: particles expected low, content words vary.
    Returns (score, detected_accent, expected_accent, is_error, context_effect).
    """
    voiced_f0 = f0_segment[voiced_segment & ~np.isnan(f0_segment)]
    if len(voiced_f0) == 0:
        return 50.0, "unknown", "unknown", False, "low"

    mean_hz = float(np.mean(voiced_f0))

    if is_particle:
        # Particles should be relatively low
        expected = "heiban"
        detected = "heiban" if mean_hz < 200 else "atamadaka"
        is_error = detected != expected
        score = 80.0 if not is_error else 40.0
        effect = "low"
    else:
        # Content words: classify roughly by mean F0
        if mean_hz > 280:
            detected = "atamadaka"
            effect = "high"
        elif mean_hz > 180:
            detected = "heiban"
            effect = "mid"
        else:
            detected = "nakadaka"
            effect = "low"
        expected = "heiban"  # default expectation
        is_error = False
        score = 70.0

    return score, detected, expected, is_error, effect


_QUESTION_SUFFIXES = ("か？", "か?", "かな", "か")

_SR_SLOPE   = 16000
_HOP_SLOPE  = 256
_FMIN_SLOPE = 70.0
_FMAX_SLOPE = 400.0
_FRAMES_PER_100MS = _SR_SLOPE / _HOP_SLOPE / 10.0  # 6.25


def _extract_f0_slope(audio_path: str, last_ms: int = 500) -> Optional[float]:
    """F0 slope (Hz/100ms) from the last `last_ms` ms. Returns None if < 3 voiced frames."""
    try:
        y, _ = librosa.load(audio_path, sr=_SR_SLOPE, mono=True)
        f0, voiced_flag, _ = librosa.pyin(
            y, fmin=_FMIN_SLOPE, fmax=_FMAX_SLOPE, sr=_SR_SLOPE, hop_length=_HOP_SLOPE,
        )
    except Exception:
        return None

    voiced_bool = voiced_flag > 0.5 if voiced_flag.dtype != bool else voiced_flag
    valid = voiced_bool & ~np.isnan(f0)

    n_last = int(last_ms / 1000.0 * _SR_SLOPE / _HOP_SLOPE)
    last_f0, last_valid = f0[-n_last:], valid[-n_last:]
    if int(last_valid.sum()) < 3:
        return None

    indices = np.where(last_valid)[0].astype(np.float32)
    values  = last_f0[last_valid].astype(np.float32)
    slope_hz_per_frame = float(np.polyfit(indices, values, 1)[0])
    return slope_hz_per_frame * _FRAMES_PER_100MS


def detect_intonation_hybrid(
    audio_path: str,
    transcript: str,
    model_result: str,
    confidence: float,
) -> tuple[str, str]:
    """
    Returns (intonation_type, intonation_feedback_vi).
    か-ending: F0 slope override (threshold 8 Hz/100ms).
    Others: slope < 5 → note flatness; else trust model_result.
    """
    text = transcript.strip()
    ends_with_ka = any(text.endswith(s) for s in _QUESTION_SUFFIXES)
    slope = _extract_f0_slope(audio_path)

    if ends_with_ka:
        if slope is None:
            return "question", "Câu hỏi — không phát hiện được độ lên giọng cuối câu"
        if slope > 8.0:
            return "question", "Câu hỏi — giọng lên đúng ở cuối câu ✓"
        return "question", f"Câu hỏi — cần lên giọng hơn ở cuối câu (slope={slope:.1f} Hz/100ms)"

    if slope is None:
        fb = "Câu hỏi — phát hiện qua mô hình AI" if model_result == "question" \
             else "Câu khẳng định — giọng ổn định"
        return model_result, fb

    if abs(slope) < 5.0:
        fb = "Ngữ điệu phẳng — khó phân biệt câu hỏi/khẳng định, cần nhấn mạnh hơn"
        return model_result, fb

    fb = "Câu hỏi — giọng lên ở cuối câu" if model_result == "question" \
         else "Câu khẳng định — giọng đi xuống ổn định"
    return model_result, fb


def analyze_sentence(audio_path: str, transcript: str) -> SentenceAnalysisResult:
    """
    Full sentence-level pitch analysis.

    Args:
        audio_path: local path to WAV file
        transcript:  user-provided sentence text

    Returns:
        SentenceAnalysisResult with all fields populated.
        On error, returns result with skip_reason set.
    """
    # 1. Segmentation
    try:
        tokens_raw = segment_to_dict(transcript)
    except Exception:
        tokens_raw = []

    # 2. F0 extraction
    try:
        f0, voiced, times_ms, mean_f0, std_f0 = _extract_f0(audio_path)
    except Exception as exc:
        return SentenceAnalysisResult(
            sentence=transcript,
            sentence_score=0.0,
            intonation_type="statement",
            f0_contour=[],
            tokens=[],
            overall_feedback_vi="Không thể trích xuất đặc trưng âm thanh.",
            skip_reason=f"f0_extraction_failed: {exc}",
        )

    voiced_ratio = float(voiced.mean())
    if voiced_ratio < 0.1:
        return SentenceAnalysisResult(
            sentence=transcript,
            sentence_score=0.0,
            intonation_type="statement",
            f0_contour=[],
            tokens=[],
            overall_feedback_vi="Âm thanh quá nhiễu hoặc không có giọng nói.",
            skip_reason="too_noisy",
        )

    # 3. F0 contour for response
    f0_contour = [
        {
            "time_ms": float(times_ms[i]),
            "f0_hz": None if np.isnan(f0[i]) else float(f0[i]),
            "hl_label": "H" if (not np.isnan(f0[i]) and f0[i] > mean_f0) else "L",
        }
        for i in range(len(f0))
    ]

    # 4. Intonation classification via Bi-LSTM
    model = _load_model()
    f0_seq = _f0_to_sequence(f0)
    if model is not None:
        try:
            import torch
            n_particle = sum(1 for t in tokens_raw if t.get("is_particle"))
            particle_ratio = n_particle / max(1, len(tokens_raw))
            pr_seq = np.full(N_FRAMES, particle_ratio, dtype=np.float32)
            x = torch.tensor(np.stack([f0_seq, pr_seq], axis=1)).unsqueeze(0)  # (1, 100, 2)
            with torch.no_grad():
                logits = model(x)
                pred_idx = int(logits.argmax(dim=1).item())
                confidence = float(torch.softmax(logits, dim=1)[0, pred_idx].item())
            intonation_type = _inv_label[pred_idx]
        except Exception:
            intonation_type = "statement"
            confidence = 0.5
    else:
        # Fallback: rising F0 at end → question
        last = f0_seq[75:]
        last_nz = [v for v in last if v > 0.01]
        if last_nz and last_nz[-1] > last_nz[0] * 1.1:
            intonation_type = "question"
        else:
            intonation_type = "statement"
        confidence = 0.5

    # 4b. Hybrid slope override
    intonation_type, intonation_feedback_vi = detect_intonation_hybrid(
        audio_path, transcript, intonation_type, confidence
    )

    # 5. Token-level scoring (heuristic, proportional F0 segments)
    token_scores: List[TokenScore] = []
    n_tokens = len(tokens_raw)
    n_frames = len(f0)

    for idx, tok in enumerate(tokens_raw):
        # Slice F0 proportional to token position
        seg_start = int(idx / max(1, n_tokens) * n_frames)
        seg_end = int((idx + 1) / max(1, n_tokens) * n_frames)
        f0_seg = f0[seg_start:seg_end] if seg_end > seg_start else np.array([np.nan])
        v_seg = voiced[seg_start:seg_end] if seg_end > seg_start else np.array([False])

        score, detected, expected, is_error, effect = _heuristic_token_score(
            tok["surface"], tok["is_particle"], f0_seg, v_seg
        )

        if is_error:
            fb = f"Âm '{tok['surface']}' cần phát âm thấp hơn."
        elif tok["is_particle"]:
            fb = f"Trợ từ '{tok['surface']}' phát âm đúng."
        else:
            fb = f"'{tok['surface']}' OK."

        token_scores.append(TokenScore(
            surface=tok["surface"],
            reading=tok["reading_kana"],
            is_particle=tok["is_particle"],
            pitch_score=score,
            detected_accent_type=detected,
            expected_accent_type=expected,
            is_error=is_error,
            context_effect=effect,
            feedback_vi=fb,
        ))

    # 6. Sentence-level score
    if token_scores:
        sentence_score = float(np.mean([t.pitch_score for t in token_scores]))
    else:
        sentence_score = 50.0

    # 7. Score breakdown
    n_errors = sum(1 for t in token_scores if t.is_error)
    n_all = len(token_scores) if token_scores else 1
    content_ts = [t for t in token_scores if not t.is_particle]

    mora_score_val = max(0, int((1 - n_errors / n_all) * 50))
    mora_fb = f"{n_all - n_errors}/{n_all} từ đúng pitch"
    if mora_score_val >= 45:
        mora_fb += " — Xuất sắc!"
    elif mora_score_val >= 35:
        mora_fb += " — Khá tốt"
    else:
        mora_fb += " — Cần luyện thêm"

    if content_ts:
        downstep_val = max(0, int(float(np.mean([t.pitch_score for t in content_ts])) * 25 / 100))
    else:
        downstep_val = 12
    downstep_fb = "Nhận biết pitch tốt" if downstep_val >= 18 else "Cần chú ý downstep thêm"

    inton_val = max(12, int(confidence * 25))
    inton_fb = intonation_feedback_vi

    score_breakdown = {
        "intonation_score": inton_val,
        "intonation_max": 25,
        "intonation_feedback": inton_fb,
        "downstep_score": downstep_val,
        "downstep_max": 25,
        "downstep_feedback": downstep_fb,
        "mora_score": mora_score_val,
        "mora_max": 50,
        "mora_feedback": mora_fb,
        "model_note": "Chức năng đang beta — kết quả có thể chưa chính xác 100%",
    }

    # 8. Overall feedback
    n_errors = sum(1 for t in token_scores if t.is_error)
    if n_errors == 0:
        overall = "Phát âm câu tốt! Tiếp tục duy trì nhịp điệu tự nhiên."
    elif n_errors <= 2:
        error_words = [t.surface for t in token_scores if t.is_error]
        overall = f"Cần chú ý phát âm: {', '.join(error_words)}. Các phần còn lại tốt."
    else:
        overall = "Cần luyện tập thêm về pitch accent trong câu. Chú ý trợ từ thường phát âm thấp."

    intonation_note = "câu hỏi" if intonation_type == "question" else "câu khẳng định"
    overall += f" Ngữ điệu: {intonation_note}."

    return SentenceAnalysisResult(
        sentence=transcript,
        sentence_score=round(sentence_score, 1),
        intonation_type=intonation_type,
        f0_contour=f0_contour,
        tokens=token_scores,
        overall_feedback_vi=overall,
        score_breakdown=score_breakdown,
        intonation_feedback_vi=intonation_feedback_vi,
    )
