import sys
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.services.visualization_service import generate_visualization  # noqa: E402


def test_generate_visualization_uses_cached_pitch_data(monkeypatch) -> None:
    fake_samples = np.linspace(-1.0, 1.0, num=1200, dtype=np.float32)

    def fake_load_audio_samples(file_url: str):
        assert file_url == "s3://audio-recordings/test.wav"
        return fake_samples, 16000

    monkeypatch.setattr(
        "app.services.visualization_service._load_audio_samples",
        fake_load_audio_samples,
    )

    analysis_record = SimpleNamespace(
        id=uuid4(),
        audio_id=uuid4(),
        expected_hl_pattern="L-H-H-L",
        detected_hl_pattern="L-H-L-L",
        contour_data_json=[
            {"time_ms": 0.0, "f0_hz": 110.0, "hl_label": "L"},
            {"time_ms": 100.0, "f0_hz": 180.0, "hl_label": "H"},
        ],
        mora_segments_json=[
            {"mora": "あ", "start_ms": 0.0, "end_ms": 100.0, "hl": "L", "is_error": False, "is_uncertain": False},
            {"mora": "り", "start_ms": 100.0, "end_ms": 200.0, "hl": "H", "is_error": False, "is_uncertain": False},
            {"mora": "が", "start_ms": 200.0, "end_ms": 300.0, "hl": "L", "is_error": True, "is_uncertain": False},
        ],
        error_details_json={
            "mora_errors": [
                {"mora_index": 2, "mora": "が", "expected": "H", "detected": "L"},
            ],
            "rule_results": [
                {"passed": False, "rule_name": "Drop Position", "mora_index": 2},
                {"passed": False, "rule_name": "Keep Low After Drop", "mora_index": 3},
            ],
        },
    )

    payload = generate_visualization(
        audio_path="s3://audio-recordings/test.wav",
        analysis_record=analysis_record,
    )

    assert payload["audio_id"] == analysis_record.audio_id
    assert payload["analysis_id"] == analysis_record.id
    assert len(payload["waveform_data"]) == 500
    assert payload["f0_contour"][1]["hl_label"] == "H"
    assert payload["mora_timeline"][2]["hl_expected"] == "H"
    assert payload["mora_timeline"][2]["hl_detected"] == "L"
    assert payload["mora_timeline"][2]["is_error"] is True
    assert {"mora_index": 2, "type": "hl_mismatch", "severity": "high"} in payload["error_highlights"]
    assert {"mora_index": 2, "type": "drop_position", "severity": "high"} in payload["error_highlights"]
    assert {"mora_index": 3, "type": "rule_fail", "severity": "medium"} in payload["error_highlights"]
    assert payload["pitch_skipped"] is False
    assert payload["skip_reason"] is None


def test_generate_visualization_exposes_skip_reason(monkeypatch) -> None:
    fake_samples = np.zeros(100, dtype=np.float32)

    monkeypatch.setattr(
        "app.services.visualization_service._load_audio_samples",
        lambda _url: (fake_samples, 16000),
    )

    analysis_record = SimpleNamespace(
        id=uuid4(),
        audio_id=uuid4(),
        expected_hl_pattern=None,
        detected_hl_pattern=None,
        contour_data_json=[],
        mora_segments_json=[],
        error_details_json={
            "mora_errors": [],
            "rule_results": [],
            "skip_reason": "word_not_in_lexicon",
        },
    )

    payload = generate_visualization(
        audio_path="s3://audio-recordings/skipped.wav",
        analysis_record=analysis_record,
    )

    assert payload["pitch_skipped"] is True
    assert payload["skip_reason"] == "word_not_in_lexicon"
    assert payload["f0_contour"] == []
    assert payload["mora_timeline"] == []
    assert payload["error_highlights"] == []
