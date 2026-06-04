from __future__ import annotations

import io
from typing import Any, Dict, List, Tuple
from urllib.parse import urlparse

import numpy as np
import soundfile as sf

from app.core.minio_client import client as minio_client


MAX_WAVEFORM_POINTS = 500


def _parse_s3_url(file_url: str) -> Tuple[str, str]:
    parsed = urlparse(file_url)
    if parsed.scheme != "s3" or not parsed.netloc or not parsed.path:
        raise ValueError(f"Unsupported file_url: {file_url}")
    bucket = parsed.netloc
    object_name = parsed.path.lstrip("/")
    return bucket, object_name


def _load_audio_samples(file_url: str) -> tuple[np.ndarray, int]:
    bucket, object_name = _parse_s3_url(file_url)
    response = minio_client.get_object(bucket, object_name)
    try:
        raw = response.read()
    finally:
        response.close()
        response.release_conn()

    samples, sample_rate = sf.read(io.BytesIO(raw), dtype="float32")
    if samples.ndim > 1:
        samples = np.mean(samples, axis=1)
    return np.asarray(samples, dtype=np.float32), int(sample_rate)


def _downsample_waveform(samples: np.ndarray, max_points: int = MAX_WAVEFORM_POINTS) -> List[float]:
    if samples.size == 0:
        return []
    if samples.size <= max_points:
        return [float(v) for v in samples.tolist()]

    indices = np.linspace(0, samples.size - 1, num=max_points, dtype=int)
    return [float(samples[i]) for i in indices.tolist()]


def _parse_hl_pattern(pattern: str | None) -> list[str]:
    if not pattern:
        return []
    return [token for token in pattern.split("-") if token]


def _normalize_f0_contour(contour_data: Any) -> List[Dict[str, Any]]:
    if not isinstance(contour_data, list):
        return []

    contour: List[Dict[str, Any]] = []
    for point in contour_data:
        if not isinstance(point, dict):
            continue
        contour.append(
            {
                "time_ms": float(point.get("time_ms", 0.0)),
                "f0_hz": None if point.get("f0_hz") is None else float(point.get("f0_hz")),
                "hl_label": point.get("hl_label"),
            }
        )
    return contour


def _build_mora_timeline(
    mora_segments: Any,
    expected_pattern: list[str],
    detected_pattern: list[str],
) -> List[Dict[str, Any]]:
    if not isinstance(mora_segments, list):
        return []

    timeline: List[Dict[str, Any]] = []
    for idx, segment in enumerate(mora_segments):
        if not isinstance(segment, dict):
            continue

        hl_detected = segment.get("hl")
        if hl_detected is None and idx < len(detected_pattern):
            hl_detected = detected_pattern[idx]

        hl_expected = expected_pattern[idx] if idx < len(expected_pattern) else None
        timeline.append(
            {
                "mora": segment.get("mora", ""),
                "index": idx,
                "start_ms": float(segment.get("start_ms", 0.0)),
                "end_ms": float(segment.get("end_ms", 0.0)),
                "hl_expected": hl_expected,
                "hl_detected": hl_detected,
                "is_error": bool(segment.get("is_error", hl_expected != hl_detected)),
                "is_uncertain": bool(segment.get("is_uncertain", False)),
            }
        )
    return timeline


def _build_error_highlights(error_details: Any) -> List[Dict[str, Any]]:
    if not isinstance(error_details, dict):
        return []

    highlights: List[Dict[str, Any]] = []

    mora_errors = error_details.get("mora_errors", [])
    if isinstance(mora_errors, list):
        for err in mora_errors:
            if not isinstance(err, dict):
                continue
            mora_index = err.get("mora_index")
            if isinstance(mora_index, int):
                highlights.append(
                    {
                        "mora_index": mora_index,
                        "type": "hl_mismatch",
                        "severity": "high",
                    }
                )

    rule_results = error_details.get("rule_results", [])
    if isinstance(rule_results, list):
        for rule in rule_results:
            if not isinstance(rule, dict) or rule.get("passed", True):
                continue

            rule_name = str(rule.get("rule_name", "")).lower()
            mora_index = rule.get("mora_index", -1)
            highlight_type = "drop_position" if "drop position" in rule_name else "rule_fail"
            severity = "high" if highlight_type == "drop_position" else "medium"
            highlights.append(
                {
                    "mora_index": int(mora_index) if isinstance(mora_index, int) else -1,
                    "type": highlight_type,
                    "severity": severity,
                }
            )

    return highlights


def generate_visualization(
    audio_path: str,
    analysis_record,
) -> Dict[str, Any]:
    """
    Build visualization payload from cached pitch analysis data.

    - waveform_data: loaded from stored audio object and downsampled to <= 500 points
    - f0_contour: formatted from contour_data_json
    - mora_timeline: formatted from mora_segments_json + stored HL patterns
    - error_highlights: formatted from error_details_json
    - pitch_skipped: True when analyze_pitch returned early (no F0 data)
    - skip_reason: the early-return reason, or None when analysis succeeded
    """
    samples, _ = _load_audio_samples(audio_path)

    expected_pattern = _parse_hl_pattern(getattr(analysis_record, "expected_hl_pattern", None))
    detected_pattern = _parse_hl_pattern(getattr(analysis_record, "detected_hl_pattern", None))

    error_details = getattr(analysis_record, "error_details_json", None)
    skip_reason: str | None = None
    if isinstance(error_details, dict):
        skip_reason = error_details.get("skip_reason") or None

    return {
        "audio_id": analysis_record.audio_id,
        "analysis_id": analysis_record.id,
        "waveform_data": _downsample_waveform(samples),
        "f0_contour": _normalize_f0_contour(getattr(analysis_record, "contour_data_json", None)),
        "mora_timeline": _build_mora_timeline(
            getattr(analysis_record, "mora_segments_json", None),
            expected_pattern,
            detected_pattern,
        ),
        "error_highlights": _build_error_highlights(error_details),
        "pitch_skipped": skip_reason is not None,
        "skip_reason": skip_reason,
    }
