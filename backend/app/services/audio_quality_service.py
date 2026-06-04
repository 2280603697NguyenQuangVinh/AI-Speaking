"""
services/audio_quality_service.py

Detect và auto-fix các vấn đề chất lượng audio trước khi đưa vào pipeline.

Public API:
    AudioQualityChecker().check(audio_path) → AudioQualityReport
    AudioPreprocessor().process(audio_path, report) → cleaned_path
    check_and_preprocess_audio(audio_path) → (cleaned_path, report)
"""
from __future__ import annotations

import tempfile
import os
from dataclasses import dataclass, field
from enum import Enum
from typing import List, Optional

from app.logging.logger import get_logger

logger = get_logger(__name__)


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

class AudioIssueType(str, Enum):
    SAMPLE_RATE_MISMATCH  = "sample_rate_mismatch"
    HIGH_NOISE            = "high_noise"
    MODERATE_NOISE        = "moderate_noise"
    ECHO                  = "echo"
    TOO_QUIET             = "too_quiet"
    TOO_LOUD              = "too_loud"
    CLIPPING              = "clipping"
    COMPRESSION_ARTIFACT  = "compression_artifact"
    TOO_SHORT             = "too_short"
    TOO_LONG              = "too_long"


class IssueSeverity(str, Enum):
    SEVERE   = "severe"    # Không fix được → reject
    MODERATE = "moderate"  # Fix được, cảnh báo
    MINOR    = "minor"     # Fix được, silent


@dataclass
class AudioIssue:
    type:     AudioIssueType
    severity: IssueSeverity
    detail:   str
    value:    Optional[float] = None


@dataclass
class AudioQualityReport:
    is_acceptable:  bool
    can_proceed:    bool
    issues:         List[AudioIssue] = field(default_factory=list)
    snr_db:         Optional[float] = None
    rms_energy:     Optional[float] = None
    sample_rate:    Optional[int]   = None
    duration_sec:   Optional[float] = None
    feedback_vi:    str = ""


# ---------------------------------------------------------------------------
# RT60 estimate helper
# ---------------------------------------------------------------------------

def _estimate_rt60_simple(y, sr: int) -> float:
    """Estimate RT60 bằng energy decay. Đủ dùng cho detect echo."""
    import numpy as np
    frame_size = int(0.01 * sr)  # 10ms frames
    frames = [y[i:i + frame_size] for i in range(0, len(y) - frame_size, frame_size)]
    energy = [float(sum(f ** 2)) for f in frames]
    if len(energy) < 10:
        return 0.0
    import operator
    peak_idx = max(range(len(energy)), key=lambda i: energy[i])
    peak_energy = energy[peak_idx]
    target = peak_energy * 0.001  # −60 dB
    for i in range(peak_idx, len(energy)):
        if energy[i] <= target:
            return float(min((i - peak_idx) * 0.01, 2.0))
    return 2.0


# ---------------------------------------------------------------------------
# Feedback builder
# ---------------------------------------------------------------------------

def _build_feedback_vi(issues: List[AudioIssue]) -> str:
    msgs = []
    for issue in issues:
        if issue.severity == IssueSeverity.SEVERE:
            if issue.type == AudioIssueType.TOO_SHORT:
                msgs.append("⚠️ Ghi âm quá ngắn — hãy nói rõ và đủ câu")
            elif issue.type == AudioIssueType.CLIPPING:
                msgs.append("⚠️ Âm thanh bị vỡ — giữ micro cách miệng 15–20cm")
            elif issue.type == AudioIssueType.HIGH_NOISE:
                msgs.append("⚠️ Tiếng ồn quá lớn — hãy ghi âm ở nơi yên tĩnh hơn")
        elif issue.severity == IssueSeverity.MODERATE:
            if issue.type == AudioIssueType.TOO_QUIET:
                msgs.append("💡 Giọng hơi nhỏ — thử nói to hơn hoặc giữ micro gần hơn")
            elif issue.type == AudioIssueType.MODERATE_NOISE:
                msgs.append("💡 Có tiếng ồn nền — đã tự động lọc, kết quả có thể kém chính xác hơn")
            elif issue.type == AudioIssueType.ECHO:
                msgs.append("💡 Phòng có tiếng vang — thử ghi âm gần micro hơn")
            elif issue.type == AudioIssueType.TOO_LONG:
                msgs.append("💡 Ghi âm quá dài — chỉ lấy 30 giây đầu")
    return " | ".join(msgs) if msgs else ""


# ---------------------------------------------------------------------------
# AudioQualityChecker
# ---------------------------------------------------------------------------

class AudioQualityChecker:
    MIN_DURATION_SEC  = 0.3
    MAX_DURATION_SEC  = 30.0
    TARGET_SR         = 16000
    MIN_SNR_DB        = 5.0
    WARN_SNR_DB       = 15.0
    MIN_RMS           = 0.005
    MAX_RMS           = 0.95
    CLIP_THRESHOLD    = 0.99
    MAX_RT60          = 0.5
    WARN_RT60         = 0.3
    MAX_SPECTRAL_FLAT = 0.25

    def check(self, audio_path: str) -> AudioQualityReport:
        import librosa
        import numpy as np

        issues: List[AudioIssue] = []

        try:
            y_orig, sr_orig = librosa.load(audio_path, sr=None, mono=True)
        except Exception as exc:
            return AudioQualityReport(
                is_acceptable=False,
                can_proceed=False,
                feedback_vi=f"Không đọc được file audio: {exc}",
            )

        duration = len(y_orig) / sr_orig

        # CHECK 1: Duration
        if duration < self.MIN_DURATION_SEC:
            issues.append(AudioIssue(
                type=AudioIssueType.TOO_SHORT,
                severity=IssueSeverity.SEVERE,
                detail=f"Duration {duration:.2f}s < {self.MIN_DURATION_SEC}s",
                value=duration,
            ))
        if duration > self.MAX_DURATION_SEC:
            issues.append(AudioIssue(
                type=AudioIssueType.TOO_LONG,
                severity=IssueSeverity.MODERATE,
                detail=f"Duration {duration:.2f}s > {self.MAX_DURATION_SEC}s",
                value=duration,
            ))

        # CHECK 2: Sample rate
        if sr_orig != self.TARGET_SR:
            issues.append(AudioIssue(
                type=AudioIssueType.SAMPLE_RATE_MISMATCH,
                severity=IssueSeverity.MINOR,
                detail=f"Sample rate {sr_orig}Hz != {self.TARGET_SR}Hz",
                value=float(sr_orig),
            ))

        # Resample về 16kHz để check phần còn lại
        if sr_orig != self.TARGET_SR:
            y = librosa.resample(y_orig, orig_sr=sr_orig, target_sr=self.TARGET_SR)
            sr = self.TARGET_SR
        else:
            y = y_orig
            sr = sr_orig

        # CHECK 3: Clipping
        max_amp = float(np.max(np.abs(y)))
        if max_amp > self.CLIP_THRESHOLD:
            issues.append(AudioIssue(
                type=AudioIssueType.CLIPPING,
                severity=IssueSeverity.SEVERE,
                detail=f"Max amplitude {max_amp:.3f} > {self.CLIP_THRESHOLD}",
                value=max_amp,
            ))

        # CHECK 4: Volume (RMS)
        rms = float(np.sqrt(np.mean(y ** 2)))
        if rms < self.MIN_RMS:
            issues.append(AudioIssue(
                type=AudioIssueType.TOO_QUIET,
                severity=IssueSeverity.MODERATE,
                detail=f"RMS {rms:.4f} < {self.MIN_RMS}",
                value=rms,
            ))
        elif rms > self.MAX_RMS:
            issues.append(AudioIssue(
                type=AudioIssueType.TOO_LOUD,
                severity=IssueSeverity.MODERATE,
                detail=f"RMS {rms:.4f} > {self.MAX_RMS}",
                value=rms,
            ))

        # CHECK 5: SNR (100ms đầu làm noise floor estimate)
        snr: Optional[float] = None
        noise_frames = int(0.1 * sr)
        if len(y) > noise_frames * 2:
            noise_rms = float(np.sqrt(np.mean(y[:noise_frames] ** 2)))
            signal_rms = float(np.sqrt(np.mean(y[noise_frames:] ** 2)))
            if noise_rms > 1e-10:
                snr = float(20 * np.log10(signal_rms / noise_rms))
            else:
                snr = 60.0

            if snr < self.MIN_SNR_DB:
                issues.append(AudioIssue(
                    type=AudioIssueType.HIGH_NOISE,
                    severity=IssueSeverity.SEVERE,
                    detail=f"SNR {snr:.1f}dB < {self.MIN_SNR_DB}dB",
                    value=snr,
                ))
            elif snr < self.WARN_SNR_DB:
                issues.append(AudioIssue(
                    type=AudioIssueType.MODERATE_NOISE,
                    severity=IssueSeverity.MODERATE,
                    detail=f"SNR {snr:.1f}dB < {self.WARN_SNR_DB}dB",
                    value=snr,
                ))

        # CHECK 6: Echo/Reverb (RT60 estimate)
        try:
            rt60 = _estimate_rt60_simple(y, sr)
            if rt60 > self.MAX_RT60:
                issues.append(AudioIssue(
                    type=AudioIssueType.ECHO,
                    severity=IssueSeverity.MODERATE,
                    detail=f"RT60 {rt60:.2f}s > {self.MAX_RT60}s",
                    value=rt60,
                ))
            elif rt60 > self.WARN_RT60:
                issues.append(AudioIssue(
                    type=AudioIssueType.ECHO,
                    severity=IssueSeverity.MINOR,
                    detail=f"RT60 {rt60:.2f}s > {self.WARN_RT60}s",
                    value=rt60,
                ))
        except Exception:
            pass

        # CHECK 7: Compression artifact (spectral flatness)
        try:
            flatness = librosa.feature.spectral_flatness(y=y)
            mean_flat = float(flatness.mean())
            if mean_flat > self.MAX_SPECTRAL_FLAT:
                issues.append(AudioIssue(
                    type=AudioIssueType.COMPRESSION_ARTIFACT,
                    severity=IssueSeverity.MINOR,
                    detail=f"Spectral flatness {mean_flat:.3f}",
                    value=mean_flat,
                ))
        except Exception:
            pass

        severe = [i for i in issues if i.severity == IssueSeverity.SEVERE]
        is_acceptable = len(severe) == 0

        return AudioQualityReport(
            is_acceptable=is_acceptable,
            can_proceed=is_acceptable,
            issues=issues,
            snr_db=snr,
            rms_energy=rms,
            sample_rate=sr_orig,
            duration_sec=duration,
            feedback_vi=_build_feedback_vi(issues),
        )


# ---------------------------------------------------------------------------
# AudioPreprocessor
# ---------------------------------------------------------------------------

class AudioPreprocessor:
    """Auto-fix những issue có thể fix. Không modify file gốc."""

    def process(self, audio_path: str, report: AudioQualityReport) -> str:
        import librosa
        import numpy as np
        import soundfile as sf

        y, sr = librosa.load(audio_path, sr=None, mono=True)
        issue_types = {i.type for i in report.issues}

        # Fix 1: Resample
        if AudioIssueType.SAMPLE_RATE_MISMATCH in issue_types:
            y = librosa.resample(y, orig_sr=sr, target_sr=16000)
            sr = 16000

        # Fix 2: Truncate nếu quá dài
        if AudioIssueType.TOO_LONG in issue_types:
            max_samples = int(30.0 * sr)
            y = y[:max_samples]

        # Fix 3: Noise reduction
        if AudioIssueType.MODERATE_NOISE in issue_types:
            try:
                import noisereduce as nr
                y = nr.reduce_noise(y=y, sr=sr, stationary=True, prop_decrease=0.75)
            except ImportError:
                logger.warning("AUDIO_QUALITY_NOISEREDUCE_MISSING",
                               extra={"extra": {"event": "noisereduce not installed, skip"}})

        # Fix 4: Volume normalization
        if AudioIssueType.TOO_QUIET in issue_types or AudioIssueType.TOO_LOUD in issue_types:
            max_val = float(np.max(np.abs(y)))
            if max_val > 1e-6:
                y = y / max_val * 0.9

        # Fix 5: Trim silence
        y, _ = librosa.effects.trim(y, top_db=20)

        # Save cleaned file to temp
        fd, output_path = tempfile.mkstemp(suffix="_cleaned.wav")
        os.close(fd)
        sf.write(output_path, y, sr)
        return output_path


# ---------------------------------------------------------------------------
# Helper dùng trong endpoints
# ---------------------------------------------------------------------------

async def check_and_preprocess_audio(
    audio_path: str,
    context: str = "general",
) -> tuple[str, AudioQualityReport]:
    """
    Dùng trong mọi endpoint nhận audio.
    Returns: (cleaned_path, report)
    Raises HTTPException 422 nếu severe issues.
    """
    from fastapi import HTTPException

    checker = AudioQualityChecker()
    report = checker.check(audio_path)

    logger.info(
        "AUDIO_QUALITY_CHECKED",
        extra={
            "extra": {
                "event": "AUDIO_QUALITY_CHECKED",
                "context": context,
                "is_acceptable": report.is_acceptable,
                "issues": [
                    {"type": i.type, "severity": i.severity}
                    for i in report.issues
                ],
                "snr_db": report.snr_db,
                "duration_sec": report.duration_sec,
            }
        },
    )

    if not report.is_acceptable:
        raise HTTPException(
            status_code=422,
            detail={
                "error": "audio_quality_error",
                "feedback_vi": report.feedback_vi,
                "issues": [
                    {
                        "type": i.type,
                        "severity": i.severity,
                        "detail": i.detail,
                    }
                    for i in report.issues
                    if i.severity == IssueSeverity.SEVERE
                ],
            },
        )

    preprocessor = AudioPreprocessor()
    cleaned_path = preprocessor.process(audio_path, report)
    return cleaned_path, report
