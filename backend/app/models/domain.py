from __future__ import annotations
from datetime import date, datetime
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class AnalysisFeatures(BaseModel):
    speech_rate: float
    pause_ratio: float
    pitch_range: float
    confidence_mean: float
    feature_latency: int


class AnalysisResult(BaseModel):
    audio_id: UUID
    transcript: str
    duration: float
    language: str
    asr_latency: int
    features: AnalysisFeatures
    score: float = Field(ge=0, le=100)
    level: str


class UploadAudioAsyncResponse(BaseModel):
    audio_id: UUID
    status: str


class EventLogRequest(BaseModel):
    user_id: UUID
    event_type: str
    metadata: Dict[str, Any]
    timestamp: datetime


class UserDailyScore(BaseModel):
    date: date
    score: float


class UserProgressResponse(BaseModel):
    user_id: UUID
    last_7_days: List[UserDailyScore]
    avg_score_7d: Optional[float] = None
    consistency_score: Optional[float] = None
    engagement_score: Optional[float] = None
    churn_signal: Optional[float] = None


class AuthLoginRequest(BaseModel):
    email: str
    password: str


class AuthRegisterRequest(BaseModel):
    email: str
    password: str
    displayName: Optional[str] = None
    jlptLevel: Optional[str] = None

    @field_validator("password")
    @classmethod
    def password_min_length(cls, v: str) -> str:
        if len(v) < 8:
            raise ValueError("Password must be at least 8 characters")
        return v


class AuthUser(BaseModel):
    id: UUID
    email: str
    displayName: Optional[str] = None
    avatarUrl: Optional[str] = None
    jlptLevel: Optional[str] = None
    isAdmin: bool = False


class AuthLoginResponse(BaseModel):
    user: AuthUser
    accessToken: str


class AuthMeResponse(BaseModel):
    id: UUID
    email: str
    displayName: Optional[str] = None
    avatarUrl: Optional[str] = None
    jlptLevel: Optional[str] = None
    createdAt: Optional[datetime] = None
    isAdmin: bool = False


class ScenarioStep(BaseModel):
    id: str
    userGoal: str
    aiPrompt: str
    expectedKeywords: List[str]
    hints: List[str]

class Vocabulary(BaseModel):
    word: str
    reading: str
    meaning: str

class Grammar(BaseModel):
    pattern: str
    usage: str
    example: str

class ScenarioDetail(BaseModel):
    id: str
    title: str
    titleJa: str
    level: str
    category: str
    description: str
    context: str
    backgroundImage: str
    aiRole: str
    userRole: str
    objectives: List[str]
    duration: str
    difficulty: str
    steps: List[ScenarioStep]
    vocabulary: List[Vocabulary]
    grammar: List[Grammar]

class ScenariosResponse(BaseModel):
    scenarios: List[ScenarioDetail]

class ScenarioResponse(BaseModel):
    scenario: ScenarioDetail


class CreateLearningSessionRequest(BaseModel):
    scenarioId: str

class LearningSessionDto(BaseModel):
    id: UUID
    scenarioId: str
    status: str
    currentStepIndex: int
    startedAt: datetime
    completedAt: Optional[datetime] = None
    score: float = 0.0

class LearningSessionResponse(BaseModel):
    session: LearningSessionDto

class ChatMessageRequest(BaseModel):
    sessionId: str
    content: str

class ChatMessageResponse(BaseModel):
    id: UUID
    role: str
    content: str
    timestamp: datetime


class ChatMessageMeta(BaseModel):
    isStepComplete: bool
    nextStepIndex: Optional[int]


class ChatMessageWithMetaResponse(ChatMessageResponse):
    meta: Optional[ChatMessageMeta] = None

class StepEvaluation(BaseModel):
    stepId: str
    score: float
    feedback: str

class EvaluationResultDto(BaseModel):
    sessionId: str
    steps: List[StepEvaluation]
    avgScore: float
    grammar: Optional[float] = None
    vocabulary: Optional[float] = None
    pronunciation: Optional[float] = None
    fluency: Optional[float] = None
    overallScore: Optional[float] = None
    feedback: Optional[str] = None

class EvaluationResponse(BaseModel):
    evaluation: EvaluationResultDto


