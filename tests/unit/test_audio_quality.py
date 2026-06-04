"""
tests/unit/test_audio_quality.py

Test AudioQualityChecker với các test case:
  1. Audio sạch → is_acceptable=True, không có severe issues
  2. Audio 0.1s → TOO_SHORT severe
  3. Audio 48kHz → SAMPLE_RATE_MISMATCH minor
  4. Silence (rms=0) → TOO_QUIET moderate
  5. Audio thật từ backend/test_audio/
"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from app.services.audio_quality_service import (
    AudioIssueType,
    IssueSeverity,
    AudioQualityChecker,
)

CHECKER = AudioQualityChecker()
TEST_AUDIO_DIR = Path(__file__).parent.parent.parent / "backend" / "test_audio"
SR = 16000


def _make_wav(samples: np.ndarray, sr: int = SR) -> str:
    """Ghi ndarray ra file WAV tạm, trả path."""
    fd, path = tempfile.mkstemp(suffix=".wav")
    os.close(fd)
    sf.write(path, samples, sr)
    return path


# ---------------------------------------------------------------------------
# Test 1: Clean audio → acceptable
# ---------------------------------------------------------------------------

def test_clean_audio_acceptable():
    # Simulate thực tế: 150ms ambient noise nhỏ + 1.85s speech sine wave
    noise_len = int(0.15 * SR)
    speech_len = int(1.85 * SR)
    rng = np.random.default_rng(42)
    noise = (rng.standard_normal(noise_len) * 0.002).astype(np.float32)
    t = np.linspace(0, 1.85, speech_len, endpoint=False)
    speech = (0.3 * np.sin(2 * np.pi * 200 * t)).astype(np.float32)
    y = np.concatenate([noise, speech])
    path = _make_wav(y)
    try:
        report = CHECKER.check(path)
        assert report.is_acceptable, f"Expected acceptable, issues: {report.issues}"
        severe = [i for i in report.issues if i.severity == IssueSeverity.SEVERE]
        assert len(severe) == 0, f"Unexpected severe issues: {severe}"
    finally:
        os.unlink(path)


# ---------------------------------------------------------------------------
# Test 2: Duration 0.1s → TOO_SHORT severe
# ---------------------------------------------------------------------------

def test_too_short_audio():
    duration = 0.1
    y = (0.3 * np.ones(int(SR * duration))).astype(np.float32)
    path = _make_wav(y)
    try:
        report = CHECKER.check(path)
        assert not report.is_acceptable
        issue_types = {i.type for i in report.issues}
        assert AudioIssueType.TOO_SHORT in issue_types
        short_issues = [i for i in report.issues if i.type == AudioIssueType.TOO_SHORT]
        assert short_issues[0].severity == IssueSeverity.SEVERE
    finally:
        os.unlink(path)


# ---------------------------------------------------------------------------
# Test 3: Audio 48kHz → SAMPLE_RATE_MISMATCH minor
# ---------------------------------------------------------------------------

def test_sample_rate_mismatch():
    sr_48k = 48000
    noise_len = int(0.15 * sr_48k)
    speech_len = int(0.85 * sr_48k)
    rng = np.random.default_rng(42)
    noise = (rng.standard_normal(noise_len) * 0.002).astype(np.float32)
    t = np.linspace(0, 0.85, speech_len, endpoint=False)
    speech = (0.3 * np.sin(2 * np.pi * 200 * t)).astype(np.float32)
    y = np.concatenate([noise, speech])
    path = _make_wav(y, sr=sr_48k)
    try:
        report = CHECKER.check(path)
        issue_types = {i.type for i in report.issues}
        assert AudioIssueType.SAMPLE_RATE_MISMATCH in issue_types
        sr_issues = [i for i in report.issues if i.type == AudioIssueType.SAMPLE_RATE_MISMATCH]
        assert sr_issues[0].severity == IssueSeverity.MINOR
        # Không phải severe → vẫn acceptable
        assert report.is_acceptable
    finally:
        os.unlink(path)


# ---------------------------------------------------------------------------
# Test 4: Silence → TOO_QUIET moderate
# ---------------------------------------------------------------------------

def test_silence_too_quiet():
    duration = 1.0
    y = np.zeros(int(SR * duration), dtype=np.float32)
    path = _make_wav(y)
    try:
        report = CHECKER.check(path)
        issue_types = {i.type for i in report.issues}
        assert AudioIssueType.TOO_QUIET in issue_types
        quiet_issues = [i for i in report.issues if i.type == AudioIssueType.TOO_QUIET]
        assert quiet_issues[0].severity == IssueSeverity.MODERATE
    finally:
        os.unlink(path)


# ---------------------------------------------------------------------------
# Test 5: Audio thật từ test_audio/
# ---------------------------------------------------------------------------

@pytest.mark.skipif(
    not TEST_AUDIO_DIR.exists(),
    reason="test_audio directory not found",
)
def test_real_audio_native():
    wav = TEST_AUDIO_DIR / "data_native_01.wav"
    if not wav.exists():
        pytest.skip(f"{wav} not found")
    report = CHECKER.check(str(wav))
    # File thật của native speaker nên pass được
    assert report.duration_sec is not None
    assert report.duration_sec > 0
    assert report.sample_rate is not None
    # Không nên có CLIPPING
    clipping = [i for i in report.issues if i.type == AudioIssueType.CLIPPING]
    assert len(clipping) == 0, f"Unexpected clipping in native audio"


@pytest.mark.skipif(
    not TEST_AUDIO_DIR.exists(),
    reason="test_audio directory not found",
)
def test_real_audio_jsut():
    wav = TEST_AUDIO_DIR / "data_jsut_basic5000_sample_BASIC5000_0001.wav"
    if not wav.exists():
        pytest.skip(f"{wav} not found")
    report = CHECKER.check(str(wav))
    assert report.duration_sec is not None
    assert report.duration_sec > 0
