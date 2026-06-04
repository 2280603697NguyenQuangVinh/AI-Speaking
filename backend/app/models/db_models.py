from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    Index,
    UniqueConstraint,
    text
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship

import uuid
from datetime import datetime

from app.core.db import Base


class User(Base):
    __tablename__ = "users"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid())
    external_id = Column(String, unique=True, nullable=True)
    email = Column(String, nullable=True)
    name = Column(String, nullable=True)
    avatar_url = Column(String, nullable=True)
    jlpt_level = Column(String, nullable=True)
    password_hash = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    sessions = relationship("LearningSession", back_populates="user")


class AudioRecord(Base):
    __tablename__ = "audio_records"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid())
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    file_url = Column(Text, nullable=False)
    status = Column(String, nullable=False, default="PENDING")
    duration = Column(Numeric(10, 3), nullable=True)
    size_bytes = Column(BigInteger, nullable=True)
    sample_rate = Column(Integer, nullable=True)
    language = Column(String, nullable=True)
    transcript = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class FeatureRecord(Base):
    __tablename__ = "feature_records"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid())
    audio_id = Column(UUID(as_uuid=True), ForeignKey("audio_records.id"), nullable=False)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    feature_vector = Column(JSONB, nullable=False)
    normalized_feature_vector = Column(JSONB, nullable=False)
    score = Column(Numeric(5, 2), nullable=True)
    level = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class EventLog(Base):
    __tablename__ = "event_logs"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    event_type = Column(String, nullable=False)
    # 'metadata' là reserved attribute name trong SQLAlchemy Declarative.
    # Giữ tên cột DB là "metadata" để không phá schema, nhưng đổi tên attribute Python.
    event_metadata = Column("metadata", JSONB, nullable=True)
    timestamp = Column(DateTime(timezone=True), nullable=False)


class ProcessingMetric(Base):
    __tablename__ = "processing_metrics"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    audio_id = Column(UUID(as_uuid=True), ForeignKey("audio_records.id"), nullable=True)
    asr_latency_ms = Column(Integer, nullable=True)
    feature_latency_ms = Column(Integer, nullable=True)
    total_latency_ms = Column(Integer, nullable=True)
    success_flag = Column(Boolean, nullable=False, default=True)
    error_type = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class UserDailyStat(Base):
    __tablename__ = "user_daily_stats"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    date = Column(Date, nullable=False)
    avg_score_7d = Column(Numeric(5, 2), nullable=True)
    consistency_score = Column(Numeric(5, 2), nullable=True)
    engagement_score = Column(Numeric(5, 2), nullable=True)
    churn_signal = Column(Numeric(5, 2), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class Scenario(Base):
    __tablename__ = "scenarios"

    id = Column(String, primary_key=True)
    title = Column(String, nullable=False)
    title_ja = Column(String, nullable=False)
    level = Column(String, nullable=False)
    category = Column(String, nullable=False)
    description = Column(String, nullable=False)
    context = Column(Text, nullable=False)
    background_image = Column(String, nullable=False)
    ai_role = Column(String, nullable=False)
    user_role = Column(String, nullable=False)
    objectives = Column(JSONB, nullable=False)
    duration = Column(String, nullable=False)
    difficulty = Column(String, nullable=False)
    steps = Column(JSONB, nullable=False)
    vocabulary = Column(JSONB, nullable=False)
    grammar = Column(JSONB, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    sessions = relationship("LearningSession", back_populates="scenario")


class LearningSession(Base):
    __tablename__ = "learning_sessions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    scenario_id = Column(String, ForeignKey("scenarios.id"), nullable=False, index=True)
    status = Column(String, nullable=False, default="active")
    current_step_index = Column(Integer, nullable=False, default=0)
    started_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    completed_at = Column(DateTime(timezone=True), nullable=True)

    user = relationship("User", back_populates="sessions")
    scenario = relationship("Scenario", back_populates="sessions")

    __table_args__ = (
        Index("ix_learning_sessions_active_unique", "user_id", "scenario_id", unique=True, postgresql_where=text("status = 'active'")),
        Index("ix_learning_sessions_user_status", "user_id", "status"),
    )


class SessionMessage(Base):
    __tablename__ = "session_messages"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    session_id = Column(UUID(as_uuid=True), ForeignKey("learning_sessions.id"), nullable=False, index=True)
    step_index = Column(Integer, nullable=False)
    role = Column(String, nullable=False)
    content = Column(Text, nullable=False)
    is_step_complete = Column(Boolean, nullable=False, default=False)
    score = Column(Numeric(5, 2), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    __table_args__ = (
        Index("ix_session_messages_session_step", "session_id", "step_index"),
        Index("ix_session_messages_session_complete", "session_id", "is_step_complete"),
    )


class PitchPattern(Base):
    __tablename__ = "pitch_patterns"

    id = Column(Integer, primary_key=True, autoincrement=True)
    surface_form = Column(String, nullable=False)
    reading_kana = Column(String, nullable=False)
    jlpt_level = Column(String, nullable=False)
    accent_type = Column(String, nullable=False)
    drop_position = Column(Integer, nullable=False)
    hl_pattern = Column(String, nullable=True)
    mora_count = Column(Integer, nullable=True)
    source = Column(String, nullable=False, default="kanjium")
    needs_review = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    __table_args__ = (
        UniqueConstraint("surface_form", "reading_kana", name="uq_surface_reading"),
    )


class PitchAnalysisRecord(Base):
    __tablename__ = "pitch_analysis_records"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    audio_id = Column(UUID(as_uuid=True), ForeignKey("audio_records.id"), nullable=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    transcript = Column(String, nullable=True)
    normalized_reading = Column(String, nullable=True)
    detected_accent_type = Column(String, nullable=True)
    expected_accent_type = Column(String, nullable=True)
    detected_hl_pattern = Column(String, nullable=True)
    expected_hl_pattern = Column(String, nullable=True)
    match_percent = Column(Float, nullable=True)
    pitch_score = Column(Float, nullable=True)
    error_details_json = Column(JSONB, nullable=True)
    contour_data_json = Column(JSONB, nullable=True)
    mora_segments_json = Column(JSONB, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class ScoringBreakdown(Base):
    __tablename__ = "scoring_breakdowns"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    audio_id = Column(UUID(as_uuid=True), ForeignKey("audio_records.id"), nullable=True)
    rule_pitch_score = Column(Float, nullable=True)
    dolphin_soe_score = Column(Float, nullable=True)
    fluency_score = Column(Float, nullable=True)
    asr_confidence_score = Column(Float, nullable=True)
    overall_score = Column(Float, nullable=True)
    weights_json = Column(JSONB, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)



class LLMFeedbackRecord(Base):
    __tablename__ = "llm_feedback_records"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    audio_id = Column(UUID(as_uuid=True), ForeignKey("audio_records.id"), nullable=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    main_error = Column(Text, nullable=True)
    correction_tip = Column(Text, nullable=True)
    example = Column(Text, nullable=True)
    encouragement = Column(Text, nullable=True)
    improvement_score = Column(Integer, nullable=True)
    source = Column(String, nullable=True)       # "llm" or "template"
    prompt_used = Column(Text, nullable=True)    # log prompt for debugging
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class ModelRegistry(Base):
    __tablename__ = "model_registry"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    model_type = Column(String, nullable=False)   # "accent_xgb" | "accent_cnn"
    version = Column(String, nullable=False)       # "v1", "v2", ...
    accuracy = Column(Float, nullable=True)        # trên held-out test set cố định
    training_samples = Column(Integer, nullable=True)
    model_path = Column(String, nullable=False)    # đường dẫn .pkl hoặc .pt
    is_active = Column(Boolean, nullable=False, default=False)
    deployed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    confusion_matrix = Column(JSONB, nullable=True)
    evaluation_report = Column(JSONB, nullable=True)


class ScenarioPracticeSession(Base):
    __tablename__ = "scenario_practice_sessions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    scenario_id = Column(String, nullable=False)
    status = Column(String, nullable=False, default="active")
    conversation_score = Column(Integer, nullable=True)
    prosody_score = Column(Integer, nullable=True)
    overall_score = Column(Integer, nullable=True)
    overall_feedback_vi = Column(Text, nullable=True)
    result_json = Column(JSONB, nullable=True)
    started_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    completed_at = Column(DateTime(timezone=True), nullable=True)

    turns = relationship("ScenarioPracticeTurn", back_populates="session", cascade="all, delete-orphan")


class ScenarioPracticeTurn(Base):
    __tablename__ = "scenario_practice_turns"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    session_id = Column(
        UUID(as_uuid=True),
        ForeignKey("scenario_practice_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    exchange_index = Column(Integer, nullable=False)
    role = Column(String, nullable=False)
    transcript = Column(Text, nullable=False)
    audio_id = Column(UUID(as_uuid=True), ForeignKey("audio_records.id"), nullable=True)
    sentence_type = Column(String, nullable=True)
    semantic_score = Column(Float, nullable=True)
    semantic_ok = Column(Boolean, nullable=True)
    semantic_feedback_vi = Column(Text, nullable=True)
    prosody_score = Column(Float, nullable=True)
    prosody_confidence = Column(Float, nullable=True)
    low_confidence = Column(Boolean, nullable=False, default=False)
    f0_user = Column(JSONB, nullable=True)
    f0_reference = Column(JSONB, nullable=True)
    prosody_feedback_vi = Column(Text, nullable=True)
    reference_source = Column(String, nullable=True)
    method = Column(String, nullable=True)
    user_audio_file_url = Column(Text, nullable=True)
    reference_audio_file_url = Column(Text, nullable=True)
    waveform_user = Column(JSONB, nullable=True)
    waveform_reference = Column(JSONB, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    session = relationship("ScenarioPracticeSession", back_populates="turns")


class TrainingDataPool(Base):
    __tablename__ = "training_data_pool"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    audio_id = Column(UUID(as_uuid=True), ForeignKey("audio_records.id"), nullable=True)
    f0_features_json = Column(JSONB, nullable=False)    # 8 tabular features cho XGBoost
    f0_sequence_json = Column(JSONB, nullable=False)    # 100-frame F0 sequence cho CNN
    pseudo_label = Column(String, nullable=False)       # accent_type từ pitch_patterns
    user_confirmed_label = Column(String, nullable=True)
    quality_score = Column(Float, nullable=True)        # SNR proxy: voiced_ratio × asr_confidence
    is_synthetic = Column(Boolean, nullable=False, default=True)
    is_used_in_training = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
