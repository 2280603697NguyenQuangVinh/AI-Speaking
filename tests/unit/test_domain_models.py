import sys
from pathlib import Path
from datetime import date, datetime
from uuid import uuid4

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from pydantic import ValidationError  # noqa: E402
from app.models.domain import (  # noqa: E402
    AnalysisFeatures,
    AnalysisResult,
    AuthLoginRequest,
    AuthRegisterRequest,
    AuthUser,
    ChatMessageRequest,
    CreateLearningSessionRequest,
    EventLogRequest,
    ScenarioStep,
    StepEvaluation,
    UserDailyScore,
    UserProgressResponse,
    Vocabulary,
    Grammar,
)


# ---------------------------------------------------------------------------
# AnalysisFeatures
# ---------------------------------------------------------------------------

def test_analysis_features_valid() -> None:
    f = AnalysisFeatures(
        speech_rate=3.5,
        pause_ratio=0.2,
        pitch_range=120.0,
        confidence_mean=0.85,
        feature_latency=42,
    )
    assert f.speech_rate == 3.5
    assert f.feature_latency == 42


# ---------------------------------------------------------------------------
# AnalysisResult — score must be in [0, 100]
# ---------------------------------------------------------------------------

def test_analysis_result_valid() -> None:
    r = AnalysisResult(
        audio_id=uuid4(),
        transcript="こんにちは",
        duration=2.5,
        language="ja",
        asr_latency=200,
        features=AnalysisFeatures(
            speech_rate=3.5,
            pause_ratio=0.2,
            pitch_range=120.0,
            confidence_mean=0.85,
            feature_latency=42,
        ),
        score=75.0,
        level="N3",
    )
    assert r.score == 75.0


def test_analysis_result_score_too_high() -> None:
    with pytest.raises(ValidationError):
        AnalysisResult(
            audio_id=uuid4(),
            transcript="test",
            duration=1.0,
            language="ja",
            asr_latency=100,
            features=AnalysisFeatures(
                speech_rate=1.0,
                pause_ratio=0.1,
                pitch_range=50.0,
                confidence_mean=0.5,
                feature_latency=10,
            ),
            score=150.0,
            level="N5",
        )


def test_analysis_result_score_too_low() -> None:
    with pytest.raises(ValidationError):
        AnalysisResult(
            audio_id=uuid4(),
            transcript="test",
            duration=1.0,
            language="ja",
            asr_latency=100,
            features=AnalysisFeatures(
                speech_rate=1.0,
                pause_ratio=0.1,
                pitch_range=50.0,
                confidence_mean=0.5,
                feature_latency=10,
            ),
            score=-5.0,
            level="N5",
        )


# ---------------------------------------------------------------------------
# Auth models
# ---------------------------------------------------------------------------

def test_auth_login_request() -> None:
    req = AuthLoginRequest(email="user@test.com", password="secret")
    assert req.email == "user@test.com"


def test_auth_register_request_optional_fields() -> None:
    req = AuthRegisterRequest(email="a@b.com", password="pw")
    assert req.displayName is None
    assert req.jlptLevel is None


def test_auth_register_request_with_all_fields() -> None:
    req = AuthRegisterRequest(
        email="a@b.com",
        password="pw",
        displayName="John",
        jlptLevel="N3",
    )
    assert req.displayName == "John"


def test_auth_user_defaults() -> None:
    u = AuthUser(id=uuid4(), email="x@y.com")
    assert u.isAdmin is False
    assert u.displayName is None
    assert u.avatarUrl is None


# ---------------------------------------------------------------------------
# EventLogRequest
# ---------------------------------------------------------------------------

def test_event_log_request() -> None:
    ev = EventLogRequest(
        user_id=uuid4(),
        event_type="audio_upload",
        metadata={"file_size": 1024},
        timestamp=datetime.utcnow(),
    )
    assert ev.event_type == "audio_upload"


# ---------------------------------------------------------------------------
# UserDailyScore / UserProgressResponse
# ---------------------------------------------------------------------------

def test_user_daily_score() -> None:
    s = UserDailyScore(date=date(2026, 1, 1), score=85.0)
    assert s.score == 85.0


def test_user_progress_response_optional_fields() -> None:
    resp = UserProgressResponse(
        user_id=uuid4(),
        last_7_days=[],
    )
    assert resp.avg_score_7d is None
    assert resp.churn_signal is None


# ---------------------------------------------------------------------------
# Scenario-related models
# ---------------------------------------------------------------------------

def test_scenario_step() -> None:
    step = ScenarioStep(
        id="step1",
        userGoal="Greet the shopkeeper",
        aiPrompt="Welcome!",
        expectedKeywords=["こんにちは"],
        hints=["Try a greeting"],
    )
    assert step.id == "step1"
    assert len(step.expectedKeywords) == 1


def test_vocabulary() -> None:
    v = Vocabulary(word="食べる", reading="たべる", meaning="to eat")
    assert v.word == "食べる"


def test_grammar() -> None:
    g = Grammar(pattern="〜ている", usage="ongoing action", example="食べている")
    assert g.pattern == "〜ている"


# ---------------------------------------------------------------------------
# Chat / Session models
# ---------------------------------------------------------------------------

def test_create_learning_session_request() -> None:
    req = CreateLearningSessionRequest(scenarioId="sc-001")
    assert req.scenarioId == "sc-001"


def test_chat_message_request() -> None:
    req = ChatMessageRequest(sessionId="sess1", content="こんにちは")
    assert req.content == "こんにちは"


def test_step_evaluation() -> None:
    se = StepEvaluation(stepId="s1", score=72.5, feedback="Good job")
    assert se.score == 72.5
