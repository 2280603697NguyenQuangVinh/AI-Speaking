"""
routers/sentence_practice.py — Chức năng 2: Luyện nói câu đơn

Endpoints:
  POST /api/v1/sentence-practice/upload          — upload audio + transcript
  GET  /api/v1/sentence-practice/{audio_id}/status  — processing status
  GET  /api/v1/sentence-practice/{audio_id}/result  — full analysis result

Nếu sentence_bilstm_v1.pt chưa tồn tại → trả 503 (per CLAUDE.md rule 16).
"""
from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, UploadFile, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.audio_utils import get_presigned_url
from app.core.dependencies import get_db
from app.core.exceptions import get_user_audio_or_404, not_ready
from app.core.minio_client import client as minio_client, save_audio_object, upload_cleaned_audio
from app.logging.logger import get_logger
from app.models.db_models import AudioRecord
from app.routers.auth import get_current_user
from app.schemas.common import F0Point, StatusResponse, UploadResponse

_MODEL_PATH = (
    Path(__file__).parent.parent.parent / "data" / "models" / "sentence_bilstm_v1.pt"
)

router = APIRouter()
logger = get_logger(__name__)

_503_RESPONSE = JSONResponse(
    status_code=503,
    content={
        "error": {
            "code": "SERVICE_UNAVAILABLE",
            "message": "Sentence analysis model not yet available. Coming soon.",
        }
    },
)


def _model_ready() -> bool:
    return _MODEL_PATH.exists()




# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------


class TokenResult(BaseModel):
    surface: str
    reading: str
    is_particle: bool
    pitch_score: float
    detected_accent_type: str
    expected_accent_type: str
    is_error: bool
    context_effect: str
    feedback_vi: str


class SentencePracticeResult(BaseModel):
    sentence: Optional[str]
    sentence_score: Optional[float]
    intonation_type: Optional[str]
    intonation_feedback_vi: Optional[str] = None
    audio: Dict[str, Optional[str]]
    pitch_contour: List[F0Point]
    tokens: List[TokenResult]
    overall_feedback_vi: Optional[str]
    skip_reason: Optional[str]
    score_breakdown: Optional[Dict[str, Any]] = None


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


_SAMPLE_SENTENCES = [
    {"id": "S01",  "text": "水を飲みます",                              "reading": "みずをのみます",                              "level": "N5", "sentence_type": "statement", "sentence_type_vi": "Câu khẳng định", "group": 1},
    {"id": "S02",  "text": "日本語が好きです",                          "reading": "にほんごがすきです",                          "level": "N5", "sentence_type": "statement", "sentence_type_vi": "Câu khẳng định", "group": 1},
    {"id": "S03",  "text": "今日は学校に行きます",                      "reading": "きょうはがっこうにいきます",                  "level": "N5", "sentence_type": "statement", "sentence_type_vi": "Câu khẳng định", "group": 1},
    {"id": "S04",  "text": "これは何ですか",                            "reading": "これはなんですか",                            "level": "N5", "sentence_type": "question",   "sentence_type_vi": "Câu hỏi",       "group": 1},
    {"id": "S05",  "text": "ありがとうございます",                      "reading": "ありがとうございます",                        "level": "N5", "sentence_type": "statement", "sentence_type_vi": "Câu khẳng định", "group": 1},
    {"id": "S06",  "text": "駅はどこですか",                            "reading": "えきはどこですか",                            "level": "N5", "sentence_type": "question",   "sentence_type_vi": "Câu hỏi",       "group": 2},
    {"id": "S07",  "text": "駅はあそこです",                            "reading": "えきはあそこです",                            "level": "N5", "sentence_type": "statement", "sentence_type_vi": "Câu khẳng định", "group": 2},
    {"id": "S08",  "text": "日本語が話せますか",                        "reading": "にほんごがはなせますか",                      "level": "N5", "sentence_type": "question",   "sentence_type_vi": "Câu hỏi",       "group": 2},
    {"id": "S09",  "text": "日本語が少し話せます",                      "reading": "にほんごがすこしはなせます",                  "level": "N5", "sentence_type": "statement", "sentence_type_vi": "Câu khẳng định", "group": 2},
    {"id": "S10",  "text": "東京に行きたいです",                        "reading": "とうきょうにいきたいです",                    "level": "N5", "sentence_type": "statement", "sentence_type_vi": "Câu khẳng định", "group": 3},
    {"id": "S11",  "text": "友達と映画を見ました",                      "reading": "ともだちとえいがをみました",                  "level": "N5", "sentence_type": "statement", "sentence_type_vi": "Câu khẳng định", "group": 3},
    {"id": "S12",  "text": "毎朝コーヒーを飲みます",                    "reading": "まいあさこーひーをのみます",                  "level": "N5", "sentence_type": "statement", "sentence_type_vi": "Câu khẳng định", "group": 3},
    {"id": "S13",  "text": "日本語を毎日勉強しています",                "reading": "にほんごをまいにちべんきょうしています",      "level": "N5", "sentence_type": "statement", "sentence_type_vi": "Câu khẳng định", "group": 3},
    {"id": "S14",  "text": "電車が遅れているので遅刻しそうです",        "reading": "でんしゃがおくれているのでちこくしそうです",  "level": "N4", "sentence_type": "statement", "sentence_type_vi": "Câu khẳng định", "group": 4},
    {"id": "S15",  "text": "日本に来てから日本語が上手になりました",    "reading": "にほんにきてからにほんごがじょうずになりました","level": "N4", "sentence_type": "statement", "sentence_type_vi": "Câu khẳng định", "group": 4},
    {"id": "S16",  "text": "もう少しゆっくり話していただけますか",      "reading": "もうすこしゆっくりはなしていただけますか",    "level": "N4", "sentence_type": "question",   "sentence_type_vi": "Câu hỏi",       "group": 4},
    {"id": "S17",  "text": "駅までどうやって行けばいいですか",          "reading": "えきまでどうやっていけばいいですか",          "level": "N4", "sentence_type": "question",   "sentence_type_vi": "Câu hỏi",       "group": 4},
    {"id": "S18",  "text": "最近日本語の勉強が楽しくなってきました",    "reading": "さいきんにほんごのべんきょうがたのしくなってきました", "level": "N3", "sentence_type": "statement", "sentence_type_vi": "Câu khẳng định", "group": 5},
    {"id": "S19",  "text": "環境問題について真剣に考える必要があります", "reading": "かんきょうもんだいについてしんけんにかんがえるひつようがあります", "level": "N3", "sentence_type": "statement", "sentence_type_vi": "Câu khẳng định", "group": 5},
    {"id": "S20",  "text": "慣れるまでは難しいかもしれませんが頑張ります", "reading": "なれるまではむずかしいかもしれませんがかんばります", "level": "N3", "sentence_type": "statement", "sentence_type_vi": "Câu khẳng định", "group": 5},
]


class SentenceItem(BaseModel):
    id: str
    text: str
    reading: str
    level: str
    sentence_type: str
    sentence_type_vi: str
    group: int


class SentencesResponse(BaseModel):
    sentences: List[SentenceItem]


@router.get(
    "/sentences",
    response_model=SentencesResponse,
    status_code=status.HTTP_200_OK,
    summary="List sample sentences for practice selection",
)
async def get_sentences(
    level: Optional[str] = None,
    sentence_type: Optional[str] = None,
    current_user=Depends(get_current_user),
):
    items = _SAMPLE_SENTENCES
    if level:
        items = [s for s in items if s["level"] == level.upper()]
    if sentence_type:
        items = [s for s in items if s["sentence_type"] == sentence_type]
    return SentencesResponse(sentences=[SentenceItem(**s) for s in items])


@router.post(
    "/upload",
    response_model=UploadResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Upload audio for sentence practice analysis",
)
async def upload_sentence_audio(
    audio_file: UploadFile = File(...),
    transcript: str = Form(...),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    if not _model_ready():
        return _503_RESPONSE

    local_path, file_url, meta = await save_audio_object(current_user.id, audio_file)

    # Audio quality check + auto-fix
    from app.services.audio_quality_service import check_and_preprocess_audio
    cleaned_path, _ = await check_and_preprocess_audio(local_path, context="sentence")

    # Upload bản cleaned lên MinIO; file_url trỏ tới bản cleaned
    cleaned_file_url = upload_cleaned_audio(file_url, cleaned_path)

    audio_record = AudioRecord(
        id=uuid.uuid4(),
        user_id=current_user.id,
        file_url=cleaned_file_url,
        status="PENDING",
        size_bytes=meta["size_bytes"],
        transcript=transcript,
    )
    db.add(audio_record)
    db.commit()

    # Run analysis inline (no separate worker for sentence practice yet)
    try:
        from app.services.sentence_analysis_service import analyze_sentence
        result = analyze_sentence(cleaned_path, transcript)
        audio_record.status = "COMPLETED"
        # Store result in a simple JSON column via error_details_json as scratch space
        # (proper storage can be added with a dedicated table later)
        db.commit()

        logger.info(
            "SENTENCE_PRACTICE_ANALYZED",
            extra={
                "extra": {
                    "event": "SENTENCE_PRACTICE_ANALYZED",
                    "audio_id": str(audio_record.id),
                    "sentence_score": result.sentence_score,
                    "skip_reason": result.skip_reason,
                }
            },
        )
    except Exception as exc:
        audio_record.status = "FAILED"
        db.commit()
        logger.warning(
            "SENTENCE_PRACTICE_FAILED",
            extra={"extra": {"event": "SENTENCE_PRACTICE_FAILED", "error": str(exc)}},
        )
        return UploadResponse(audio_id=audio_record.id, status="failed")

    return UploadResponse(audio_id=audio_record.id, status="queued")


@router.get(
    "/{audio_id}/status",
    response_model=StatusResponse,
    status_code=status.HTTP_200_OK,
    summary="Get processing status for a sentence practice audio",
)
async def get_sentence_practice_status(
    audio_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    if not _model_ready():
        return _503_RESPONSE

    audio = get_user_audio_or_404(db, audio_id, current_user.id)
    return StatusResponse(status=audio.status)


@router.get(
    "/{audio_id}/result",
    response_model=SentencePracticeResult,
    status_code=status.HTTP_200_OK,
    summary="Get full result for a completed sentence practice session",
)
async def get_sentence_practice_result(
    audio_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    if not _model_ready():
        return _503_RESPONSE

    audio = get_user_audio_or_404(db, audio_id, current_user.id)
    if audio.status not in {"COMPLETED", "FAILED"}:
        raise not_ready(audio.status)

    # Re-run analysis to serve the result (stateless — no separate result table yet)
    try:
        from app.services.sentence_analysis_service import analyze_sentence

        # Resolve the local path from the s3:// URL
        local_path = audio.file_url
        if local_path.startswith("s3://"):
            from urllib.parse import urlparse
            parsed = urlparse(local_path)
            object_name = parsed.path.lstrip("/")
            import tempfile
            import os
            tmp_fd, tmp_path = tempfile.mkstemp(suffix=".wav")
            os.close(tmp_fd)
            try:
                minio_client.fget_object(parsed.netloc, object_name, tmp_path)
                local_path = tmp_path
            except Exception as exc:
                logger.warning(
                    "SENTENCE_MINIO_DOWNLOAD_FAILED",
                    extra={"extra": {"event": "SENTENCE_MINIO_DOWNLOAD_FAILED",
                                     "audio_id": str(audio_id), "error": str(exc)}},
                )
                local_path = tmp_path

        result = analyze_sentence(local_path, audio.transcript or "")
    except Exception as exc:
        logger.warning(
            "SENTENCE_RESULT_FAILED",
            extra={"extra": {"event": "SENTENCE_RESULT_FAILED", "error": str(exc)}},
        )
        return SentencePracticeResult(
            sentence=audio.transcript,
            sentence_score=None,
            intonation_type=None,
            audio={"user_url": get_presigned_url(audio.file_url), "reference_url": None},
            pitch_contour=[],
            tokens=[],
            overall_feedback_vi="Không thể phân tích câu.",
            skip_reason=f"analysis_error: {exc}",
        )
    finally:
        # Clean up temp file if created
        if "tmp_path" in dir() and audio.file_url.startswith("s3://"):
            try:
                import os
                os.unlink(tmp_path)
            except OSError as exc:
                logger.debug(
                    "TEMP_FILE_CLEANUP_FAILED",
                    extra={"extra": {"event": "TEMP_FILE_CLEANUP_FAILED", "error": str(exc)}},
                )

    return SentencePracticeResult(
        sentence=result.sentence,
        sentence_score=result.sentence_score,
        intonation_type=result.intonation_type,
        intonation_feedback_vi=result.intonation_feedback_vi,
        audio={
            "user_url": get_presigned_url(audio.file_url),
            "reference_url": None,
        },
        pitch_contour=[
            F0Point(
                time_ms=pt["time_ms"],
                f0_hz=pt.get("f0_hz"),
                hl_label=pt.get("hl_label"),
            )
            for pt in result.f0_contour
        ],
        tokens=[
            TokenResult(
                surface=t.surface,
                reading=t.reading,
                is_particle=t.is_particle,
                pitch_score=t.pitch_score,
                detected_accent_type=t.detected_accent_type,
                expected_accent_type=t.expected_accent_type,
                is_error=t.is_error,
                context_effect=t.context_effect,
                feedback_vi=t.feedback_vi,
            )
            for t in result.tokens
        ],
        overall_feedback_vi=result.overall_feedback_vi,
        skip_reason=result.skip_reason,
        score_breakdown=result.score_breakdown,
    )
