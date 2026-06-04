import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.services.feedback_service import (  # noqa: E402
    FeedbackInput,
    generate_feedback,
    generate_feedback_sync,
)


def test_generate_feedback_sync_falls_back_without_llm_client() -> None:
    feedback_input = FeedbackInput(
        word="七",
        reading="なな",
        detected_accent_type="heiban",
        expected_accent_type="atamadaka",
        detected_hl_pattern=["L", "H"],
        expected_hl_pattern=["H", "L"],
        match_percent=0.0,
        pitch_score=30.0,
        mora_errors=[],
        rule_results=[],
        overall_score=45.0,
        was_skipped=False,
    )

    result = generate_feedback_sync(feedback_input, None)

    assert result.source == "template"
    assert "Atamadaka" in result.main_error
    assert result.improvement_score == 50


def test_generate_feedback_sync_returns_skipped_template() -> None:
    feedback_input = FeedbackInput(
        word="",
        reading="",
        detected_accent_type="unknown",
        expected_accent_type="heiban",
        detected_hl_pattern=[],
        expected_hl_pattern=[],
        match_percent=0.0,
        pitch_score=None,
        mora_errors=[],
        rule_results=[],
        overall_score=0.0,
        was_skipped=True,
    )

    result = generate_feedback_sync(feedback_input, None)

    assert result.source == "template"
    assert result.improvement_score == 0
    assert "Không thể phân tích pitch accent" in result.main_error


class _FakeOllamaClient:
    __module__ = "ollama._client"

    def chat(self, **kwargs):
        return {
            "message": {
                "content": """
```json
{
  "main_error": "Bạn hạ giọng chưa đúng vị trí.",
  "correction_tip": "Hãy giữ cao thêm một mora rồi mới hạ xuống.",
  "example": "Đúng: L→H→H→L, sai: L→H→L→L.",
  "encouragement": "Bạn đang tiến bộ tốt.",
  "improvement_score": 62
}
```"""
            }
        }


def test_generate_feedback_supports_ollama_client() -> None:
    feedback_input = FeedbackInput(
        word="ありがとう",
        reading="ありがとう",
        detected_accent_type="heiban",
        expected_accent_type="nakadaka",
        detected_hl_pattern=["L", "H", "L", "L", "L"],
        expected_hl_pattern=["L", "H", "H", "L", "L"],
        match_percent=60.0,
        pitch_score=58.0,
        mora_errors=[{"mora": "が", "mora_index": 2, "expected": "H", "detected": "L"}],
        rule_results=[],
        overall_score=61.0,
        was_skipped=False,
    )

    result = asyncio.run(generate_feedback(feedback_input, _FakeOllamaClient()))

    assert result.source == "llm"
    assert result.improvement_score == 62
    assert "hạ giọng" in result.main_error
