"""
services/conversation_service.py — Bước 3

Quản lý scenario practice sessions.
Session state in Redis (TTL 1 hour).
Conversation via Ollama local LLM.
Scoring via Ollama examiner prompt (JSON mode).

Randomization:
  SC01/SC02 — random map + starting_point + destination
  SC03/SC04 — random order from order_pool
"""
from __future__ import annotations

import asyncio
import json
import random
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

import re

from app.core.llm_client import get_llm_client, get_ollama_model
from app.core.minio_client import download_audio_object
from app.core.redis_client import get_redis
from app.logging.logger import get_logger

logger = get_logger(__name__)

SESSION_KEY_PREFIX = "scenario:session:"
SESSION_TTL = 3600  # 1 hour
SCENARIOS_DIR = Path(__file__).parent.parent.parent / "data" / "scenarios"


# ---------------------------------------------------------------------------
# Result dataclasses
# ---------------------------------------------------------------------------

@dataclass
class OpeningScore:
    score: int
    feedback_vi: str


@dataclass
class TurnFeedback:
    semantic_score: float
    semantic_ok: bool
    semantic_feedback_vi: str
    prosody_score: Optional[float]
    prosody_feedback_vi: str
    low_confidence: bool
    sentence_type: str


@dataclass
class ChatResult:
    reply: str
    opening_score: Optional[OpeningScore]
    session_status: str
    timer_expired: bool
    turn_feedback: Optional[TurnFeedback] = None


@dataclass
class CriteriaScore:
    criteria: str
    score: int
    max_score: int
    feedback_vi: str


@dataclass
class RubricResult:
    total_score: int
    criteria_scores: List[CriteriaScore]
    overall_feedback_vi: str


@dataclass
class SessionResult:
    total_score: int
    conversation_score: int
    prosody_score: Optional[int]
    overall_score: int
    criteria_scores: List[CriteriaScore]
    overall_feedback_vi: str
    per_turn: List[Dict[str, Any]]
    prosody_report: Optional[Dict[str, Any]]
    asr_quality: Optional[Dict[str, Any]] = None


# ---------------------------------------------------------------------------
# Redis helpers
# ---------------------------------------------------------------------------

def _load_session(session_id: str) -> Optional[Dict[str, Any]]:
    raw = get_redis().get(f"{SESSION_KEY_PREFIX}{session_id}")
    if raw is None:
        return None
    return json.loads(raw)


def _save_session(session_id: str, data: Dict[str, Any]) -> None:
    get_redis().setex(
        f"{SESSION_KEY_PREFIX}{session_id}",
        SESSION_TTL,
        json.dumps(data, ensure_ascii=False),
    )


def _load_scenario(scenario_id: str) -> Dict[str, Any]:
    path = SCENARIOS_DIR / f"{scenario_id}.json"
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        logger.error("Scenario file not found: %s", path)
        raise ValueError(f"Scenario not found: {scenario_id}")
    except json.JSONDecodeError as exc:
        logger.error("Invalid JSON in scenario %s: %s", path, exc)
        raise ValueError(f"Invalid scenario data: {scenario_id}") from exc


# ---------------------------------------------------------------------------
# Template rendering
# ---------------------------------------------------------------------------

def _render(template: str, context: Dict[str, Any]) -> str:
    """Safe string format — missing keys left as-is."""
    try:
        return template.format_map(context)
    except (KeyError, ValueError):
        return template


# ---------------------------------------------------------------------------
# Randomization
# ---------------------------------------------------------------------------

def _build_menu_text(menu: Dict[str, Any]) -> str:
    lines = ["【フード】"]
    for item in menu.get("food", []):
        aliases = item.get("aliases_vi", [])
        alias_str = f" ({', '.join(aliases)})" if aliases else ""
        lines.append(f"- {item['name']}{alias_str} ¥{item['price']}")
    lines.append("【ドリンク】")
    for item in menu.get("drink", []):
        aliases = item.get("aliases_vi", [])
        alias_str = f" ({', '.join(aliases)})" if aliases else ""
        lines.append(f"- {item['name']}{alias_str} ¥{item['price']}")
    lines.append("【デザート】")
    for item in menu.get("dessert", []):
        aliases = item.get("aliases_vi", [])
        alias_str = f" ({', '.join(aliases)})" if aliases else ""
        lines.append(f"- {item['name']}{alias_str} ¥{item['price']}")
    return "\n".join(lines)


def _randomize_scenario(scenario: Dict[str, Any]) -> Dict[str, Any]:
    """
    Generate runtime context for a session.
    SC01/SC02: random map + starting_point + destination
    SC03/SC04: random order from order_pool
    """
    sid = scenario["id"]

    if sid in ("SC01", "SC02"):
        maps = scenario.get("maps", {})
        map_key = random.choice(list(maps.keys()))
        chosen_map = maps[map_key]
        locations = chosen_map["locations"]
        starting_point = random.choice(locations)
        destination = random.choice([l for l in locations if l != starting_point])
        return {
            "map_key": map_key,
            "map_name": chosen_map["name"],
            "map_description": chosen_map["description_ja"],
            "map_image": chosen_map["image"],
            "starting_point": starting_point,
            "destination": destination,
            "city_name": chosen_map["name"],
        }

    if sid in ("SC03", "SC04"):
        order = random.choice(scenario.get("order_pool", ["コーヒー"]))
        menu_text = _build_menu_text(scenario.get("menu", {}))
        return {
            "order": order,
            "menu_text": menu_text,
        }

    return {}


# ---------------------------------------------------------------------------
# Public: start_session
# ---------------------------------------------------------------------------

def start_session(scenario_id: str, session_id: str, user_id: str) -> Dict[str, Any]:
    """
    Initialize a new scenario session in Redis.

    Returns dict with:
      scene_intro:      list of {delay_ms, text_vi, action?}  — placeholders rendered
      llm_opening_line: str | None
      runtime_display:  dict with info FE shows to user
    """
    scenario = _load_scenario(scenario_id)
    timer_seconds: Optional[int] = scenario.get("timer_seconds")
    llm_speaks_first: bool = scenario.get("llm_speaks_first", False)

    # --- Randomize ---
    runtime_ctx = _randomize_scenario(scenario)

    # --- llm_opening_line ---
    llm_opening_line: Optional[str] = None
    if llm_speaks_first:
        # Template form (SC02) or static form (SC04)
        template = scenario.get("llm_opening_line_template") or scenario.get("llm_opening_line")
        if template:
            llm_opening_line = _render(template, runtime_ctx)

    # --- History seed ---
    initial_history: List[Dict[str, str]] = []
    if llm_opening_line:
        initial_history = [{"role": "assistant", "content": llm_opening_line}]

    # --- Render scene_intro placeholders ---
    rendered_intro = []
    for item in scenario.get("scene_intro", []):
        rendered_item = dict(item)
        rendered_item["text_vi"] = _render(item.get("text_vi", ""), runtime_ctx)
        rendered_intro.append(rendered_item)

    # --- runtime_display for FE ---
    sid = scenario["id"]
    runtime_display: Dict[str, Any] = {
        "user_destination":    None,
        "user_starting_point": None,
        "user_order":          None,
        "map_image":           None,
        "menu_image":          None,
    }
    if sid == "SC01":
        runtime_display["user_destination"]    = runtime_ctx.get("destination")
        runtime_display["user_starting_point"] = runtime_ctx.get("starting_point")
    elif sid == "SC02":
        runtime_display["user_starting_point"] = runtime_ctx.get("starting_point")
        runtime_display["map_image"]           = runtime_ctx.get("map_image")
    elif sid == "SC03":
        runtime_display["menu_image"] = scenario.get("visual", {}).get("image")
    elif sid == "SC04":
        runtime_display["user_order"] = runtime_ctx.get("order")
        runtime_display["menu_image"] = scenario.get("visual", {}).get("image")

    # --- Persist session ---
    session_data: Dict[str, Any] = {
        "session_id":       session_id,
        "scenario_id":      scenario_id,
        "user_id":          user_id,
        "history":          initial_history,
        "runtime_context":  runtime_ctx,
        "timer_started_at": time.time() if timer_seconds else None,
        "timer_seconds":    timer_seconds,
        "opening_evaluated": False,
        "session_status":   "active",
        "turn_count":       0,
        "user_turn_count":  0,
        "turns":            [],
    }
    _save_session(session_id, session_data)

    try:
        from app.core.db import SessionLocal
        from app.repositories.scenario_session_repository import create_db_session

        db = SessionLocal()
        try:
            create_db_session(db, session_id, user_id, scenario_id)
        finally:
            db.close()
    except Exception as exc:
        logger.warning(
            "SCENARIO_DB_SESSION_CREATE_FAILED",
            extra={"extra": {"session_id": session_id, "error": str(exc)}},
        )

    return {
        "scene_intro":      rendered_intro,
        "llm_opening_line": llm_opening_line,
        "runtime_display":  runtime_display,
    }


# ---------------------------------------------------------------------------
# Public: check_timer
# ---------------------------------------------------------------------------

def check_timer(session_id: str) -> bool:
    session = _load_session(session_id)
    if session is None:
        return False
    timer_seconds: Optional[int] = session.get("timer_seconds")
    if not timer_seconds:
        return False
    if session.get("turn_count", 0) > 0:
        return False
    timer_started_at: Optional[float] = session.get("timer_started_at")
    if timer_started_at is None:
        return False
    return (time.time() - timer_started_at) > timer_seconds


# ---------------------------------------------------------------------------
# Public: chat
# ---------------------------------------------------------------------------

async def chat(
    session_id: str,
    message: str,
    audio_id: Optional[str] = None,
) -> ChatResult:
    session = _load_session(session_id)
    if session is None:
        return ChatResult(
            reply="セッションが見つかりません。",
            opening_score=None,
            session_status="error",
            timer_expired=False,
        )

    if session["session_status"] != "active":
        return ChatResult(
            reply="セッションはすでに終了しています。",
            opening_score=None,
            session_status=session["session_status"],
            timer_expired=False,
        )

    scenario = _load_scenario(session["scenario_id"])
    runtime_ctx: Dict[str, Any] = session.get("runtime_context", {})
    is_first_turn: bool = session["turn_count"] == 0

    # --- Timer ---
    timer_elapsed_s: Optional[float] = None
    timer_expired = False
    if session.get("timer_seconds") and session.get("timer_started_at"):
        timer_elapsed_s = time.time() - session["timer_started_at"]
        if is_first_turn:
            timer_expired = timer_elapsed_s > session["timer_seconds"]

    # --- Opening evaluation ---
    opening_score_result: Optional[OpeningScore] = None
    opening_eval: Dict[str, Any] = scenario.get("opening_evaluation", {})
    if is_first_turn and opening_eval.get("enabled"):
        opening_score_result = _evaluate_opening(
            message,
            opening_eval.get("criteria", []),
            timer_elapsed_s=timer_elapsed_s,
        )

    exchange_index = session.get("user_turn_count", 0)
    sentence_type = _detect_sentence_type(message, session_id)
    semantic = await _evaluate_semantic_turn_async(
        message, session, scenario, opening_score_result, is_first_turn
    )

    prosody_fields: Dict[str, Any] = {}
    user_audio_file_url: Optional[str] = None
    if audio_id:
        prosody_fields, user_audio_file_url = await _analyze_prosody_turn(
            audio_id, message, sentence_type
        )

    if _should_ask_user_to_repeat(message, semantic):
        system_prompt = ""
        reply = "申し訳ありません。\nもう一度お願いします。"
    else:
        # --- Build system prompt from template or fallback ---
        prompt_template = scenario.get("llm_system_prompt_template") or scenario.get("llm_system_prompt", "")
        system_prompt = _with_no_hallucination_fallback(_render(prompt_template, runtime_ctx))

        ollama_messages: List[Dict[str, str]] = [{"role": "system", "content": system_prompt}]
        for turn in session["history"]:
            ollama_messages.append({"role": turn["role"], "content": turn["content"]})
        ollama_messages.append({"role": "user", "content": message})

        reply = await _call_ollama(ollama_messages)

    # --- Full pipeline log (transcript → prompt → response) ---
    logger.info(
        "SCENARIO_TURN",
        extra={
            "extra": {
                "event":       "SCENARIO_TURN",
                "session_id":  session_id,
                "scenario_id": session["scenario_id"],
                "turn":        session.get("turn_count", 0),
                "transcript":  message,
                "system_prompt": system_prompt,
                "llm_response":  reply,
            }
        },
    )

    user_turn: Dict[str, Any] = {
        "exchange_index":       exchange_index,
        "role":                 "user",
        "transcript":           message,
        "audio_id":             audio_id,
        "sentence_type":        sentence_type,
        "user_audio_file_url":  user_audio_file_url,
        **semantic,
        **prosody_fields,
    }
    assistant_turn: Dict[str, Any] = {
        "exchange_index": exchange_index,
        "role":           "assistant",
        "transcript":     reply,
    }

    session.setdefault("turns", []).append(user_turn)
    session.setdefault("turns", []).append(assistant_turn)
    session["history"].append({"role": "user", "content": message})
    session["history"].append({"role": "assistant", "content": reply})
    session["user_turn_count"] = exchange_index + 1
    session["turn_count"] = exchange_index + 1
    if timer_expired:
        session["timer_expired"] = True
    if is_first_turn:
        session["opening_evaluated"] = True
    _save_session(session_id, session)

    _persist_turn_row(session_id, user_turn)
    _persist_turn_row(session_id, assistant_turn)

    turn_feedback: Optional[TurnFeedback] = None
    if message.strip():
        turn_feedback = TurnFeedback(
            semantic_score=float(semantic.get("semantic_score", 0.0)),
            semantic_ok=bool(semantic.get("semantic_ok", False)),
            semantic_feedback_vi=str(semantic.get("semantic_feedback_vi", "")),
            prosody_score=prosody_fields.get("prosody_score"),
            prosody_feedback_vi=str(prosody_fields.get("prosody_feedback_vi", "")),
            low_confidence=bool(prosody_fields.get("low_confidence", False)),
            sentence_type=sentence_type,
        )

    return ChatResult(
        reply=reply,
        opening_score=opening_score_result,
        session_status="active",
        timer_expired=timer_expired,
        turn_feedback=turn_feedback,
    )


# ---------------------------------------------------------------------------
# Public: finish_session
# ---------------------------------------------------------------------------

async def finish_session(
    session_id: str,
    user_input: Optional[str] = None,
) -> SessionResult:
    session = _load_session(session_id)
    if session is None:
        return _empty_session_result("Không tìm thấy session.")

    scenario = _load_scenario(session["scenario_id"])
    rubric: List[Dict[str, Any]] = scenario.get("scoring_rubric", [])
    history: List[Dict[str, Any]] = session.get("history", [])
    runtime_ctx: Dict[str, Any] = session.get("runtime_context", {})

    session["session_status"] = "completed"
    _save_session(session_id, session)

    # --- Build render context for examiner template ---
    rubric_lines = "\n".join(
        f"{i + 1}. {r['criteria']} ({r['weight']} điểm): {r.get('description', '')}"
        for i, r in enumerate(rubric)
    )
    history_lines = "\n".join(
        f"{'[NGƯỜI HỌC]' if t['role'] == 'user' else '[GIÁO VIÊN AI]'}: {t['content']}"
        for t in history
    )
    # Tách riêng câu của người học để Ollama đánh giá chính xác hơn
    learner_lines = "\n".join(
        f"- {t['content']}"
        for t in history if t['role'] == 'user'
    )
    user_input_block = (
        f"\n=== Người dùng ghi lại sau hội thoại ===\n{user_input}\n"
        if user_input else ""
    )
    criteria_json_example = json.dumps(
        [{"criteria": r["criteria"], "score": "SỐ_ĐIỂM_THẬT", "max_score": r["weight"], "feedback_vi": "nhận xét ngắn"}
         for r in rubric],
        ensure_ascii=False,
    )

    examiner_ctx = {
        **runtime_ctx,
        "rubric_lines":          rubric_lines,
        "history_lines":         history_lines,
        "user_input_block":      user_input_block,
        "criteria_json_example": criteria_json_example,
    }

    # --- Use examiner_prompt_template from JSON if present ---
    examiner_template = scenario.get("examiner_prompt_template")
    if examiner_template:
        examiner_prompt = _render(examiner_template, examiner_ctx)
    else:
        # Fallback generic prompt
        examiner_prompt = (
            f"Bạn là giáo viên tiếng Nhật chấm điểm hội thoại.\n\n"
            f"Kịch bản: {scenario.get('title_vi', '')}\n\n"
            f"=== NHỮNG GÌ NGƯỜI HỌC ĐÃ NÓI ===\n{learner_lines}\n\n"
            f"=== TOÀN BỘ HỘI THOẠI ===\n{history_lines}\n"
            f"{user_input_block}"
            f"=== TIÊU CHÍ CHẤM ĐIỂM ===\n{rubric_lines}\n\n"
            f"Chỉ đánh giá hành động của [NGƯỜI HỌC]. "
            f"SỐ_ĐIỂM_THẬT là số nguyên, KHÔNG phải 0 nếu người học đã cố gắng. "
            f"score không vượt max_score. Chỉ trả JSON:\n"
            f"{{\"criteria_scores\": {criteria_json_example}, "
            f"\"overall_feedback_vi\": \"nhận xét 2-3 câu tiếng Việt\"}}"
        )

    scoring_messages = [
        {
            "role": "system",
            "content": "Bạn là giáo viên tiếng Nhật chấm điểm hội thoại. Chỉ trả về JSON hợp lệ.",
        },
        {"role": "user", "content": examiner_prompt},
    ]

    raw = await _call_ollama(scoring_messages, format_json=True)
    llm_result = _parse_scoring_response(raw, rubric)
    aggregate = _aggregate_session_from_turns(session)
    result = SessionResult(
        total_score=llm_result.total_score,
        conversation_score=llm_result.total_score,
        prosody_score=aggregate["prosody_score_100"],
        overall_score=_overall_score_from_parts(
            llm_result.total_score, aggregate["prosody_score_100"]
        ),
        criteria_scores=llm_result.criteria_scores,
        overall_feedback_vi=llm_result.overall_feedback_vi,
        per_turn=aggregate["per_turn"],
        prosody_report=aggregate["prosody_report"],
        asr_quality=aggregate["asr_quality"],
    )
    _persist_session_complete(session_id, session, result)
    return result


# ---------------------------------------------------------------------------
# Internal: Prosody (await trong chat — không race với /done)
# ---------------------------------------------------------------------------

async def _analyze_prosody_turn(
    audio_id: str,
    transcript: str,
    sentence_type: str,
) -> tuple[Dict[str, Any], Optional[str]]:
    """Trả prosody + waveform + reference URL cho user turn."""
    empty: Dict[str, Any] = {}
    try:
        from app.core.db import SessionLocal
        from app.models.db_models import AudioRecord
        from app.services.turn_media_service import (
            extract_waveform,
            resolve_reference_audio,
        )
        import uuid as _uuid

        loop = asyncio.get_running_loop()

        def _db_fetch() -> Optional[str]:
            db = SessionLocal()
            try:
                record = db.query(AudioRecord).filter(
                    AudioRecord.id == _uuid.UUID(audio_id)
                ).first()
                return record.file_url if record else None
            finally:
                db.close()

        file_url: Optional[str] = await loop.run_in_executor(None, _db_fetch)
        if not file_url:
            logger.warning("PROSODY_AUDIO_NOT_FOUND: audio_id=%s", audio_id)
            return empty, None

        def _fetch_and_infer() -> tuple[dict, str, List[float], List[float], Optional[str], Optional[str], str]:
            local_path = download_audio_object(file_url)
            with open(local_path, "rb") as f:
                audio_bytes = f.read()
            from app.services.prosody_service import ProsodyService

            result = ProsodyService.analyze(
                audio_bytes=audio_bytes,
                sentence_type=sentence_type,
            )
            wave_user = extract_waveform(file_url)
            ref_url, ref_file, ref_src = resolve_reference_audio(transcript, sentence_type)
            wave_ref = extract_waveform(ref_file) if ref_file else []
            return result, file_url, wave_user, wave_ref, ref_url, ref_file, ref_src

        (
            result,
            file_url,
            wave_user,
            wave_ref,
            ref_presigned,
            ref_file,
            ref_src,
        ) = await loop.run_in_executor(None, _fetch_and_infer)

        method = str(result.get("method", "unknown"))
        return {
            "prosody_score":         result.get("score"),
            "prosody_confidence":    result.get("confidence", 0.0),
            "low_confidence":        result.get("low_confidence", False),
            "f0_user":               result.get("f0_user", []),
            "f0_reference":          result.get("f0_reference", []),
            "prosody_feedback_vi":   result.get("feedback_vi", ""),
            "method":                method,
            "reference_source":      ref_src,
            "waveform_user":         wave_user,
            "waveform_reference":    wave_ref,
            "reference_audio_url":   ref_presigned,
            "reference_audio_file_url": ref_file,
        }, file_url
    except Exception as exc:
        logger.warning(
            "PROSODY_TURN_FAILED",
            extra={"extra": {"event": "PROSODY_TURN_FAILED", "error": str(exc)}},
        )
        return empty, None


# ---------------------------------------------------------------------------
# Internal: Semantic per-turn (LLM + rule fallback)
# ---------------------------------------------------------------------------

async def _evaluate_semantic_turn_async(
    transcript: str,
    session: Dict[str, Any],
    scenario: Dict[str, Any],
    opening_score: Optional[OpeningScore],
    is_first_turn: bool,
) -> Dict[str, Any]:
    rule_result = _evaluate_semantic_turn(
        transcript, session, scenario, opening_score, is_first_turn
    )
    llm_result = await _evaluate_semantic_turn_llm(
        transcript, session, scenario, is_first_turn
    )
    if llm_result is None:
        return rule_result
    # Kết hợp: ưu tiên LLM score, giữ feedback rule nếu LLM không có
    merged = dict(rule_result)
    merged["semantic_score"] = llm_result.get("semantic_score", rule_result["semantic_score"])
    merged["semantic_ok"] = llm_result.get("semantic_ok", rule_result["semantic_ok"])
    if llm_result.get("semantic_feedback_vi"):
        merged["semantic_feedback_vi"] = llm_result["semantic_feedback_vi"]
    merged["semantic_method"] = "llm"
    return merged


async def _evaluate_semantic_turn_llm(
    transcript: str,
    session: Dict[str, Any],
    scenario: Dict[str, Any],
    is_first_turn: bool,
) -> Optional[Dict[str, Any]]:
    if not transcript.strip():
        return None
    prev_assistant = ""
    for msg in reversed(session.get("history", [])):
        if msg.get("role") == "assistant":
            prev_assistant = msg.get("content", "")
            break

    prompt = (
        f"Bạn chấm 1 lượt nói trong kịch bản tiếng Nhật.\n"
        f"Kịch bản: {scenario.get('title_vi', '')}\n"
        f"Vai người học: {scenario.get('user_role', '')}\n"
        f"Vai AI: {scenario.get('llm_role', '')}\n"
        f"Lượt đầu: {'có' if is_first_turn else 'không'}\n"
        f"AI vừa nói: {prev_assistant or '(không có)'}\n"
        f"Người học nói: {transcript}\n\n"
        f"Đánh giá người học có đúng ý, đúng ngữ cảnh, đúng nhiệm vụ không.\n"
        f"Chỉ trả JSON: "
        f'{{"semantic_score":0.0-1.0,"semantic_ok":true/false,"feedback_vi":"tiếng Việt ngắn"}}'
    )
    raw = await _call_ollama(
        [
            {"role": "system", "content": "Bạn là giáo viên tiếng Nhật. Chỉ trả JSON hợp lệ."},
            {"role": "user", "content": prompt},
        ],
        format_json=True,
    )
    try:
        cleaned = _strip_markdown_json(raw)
        parsed = json.loads(cleaned)
        score = float(parsed.get("semantic_score", 0.5))
        return {
            "semantic_score": round(min(1.0, max(0.0, score)), 3),
            "semantic_ok": bool(parsed.get("semantic_ok", score >= 0.55)),
            "semantic_feedback_vi": str(parsed.get("feedback_vi", "")),
        }
    except (json.JSONDecodeError, TypeError, ValueError):
        logger.warning("SEMANTIC_TURN_LLM_PARSE_FAILED")
        return None


def _evaluate_semantic_turn(
    transcript: str,
    session: Dict[str, Any],
    scenario: Dict[str, Any],
    opening_score: Optional[OpeningScore],
    is_first_turn: bool,
) -> Dict[str, Any]:
    t = transcript.strip()
    if not t:
        return {
            "semantic_score": 0.0,
            "semantic_ok": False,
            "semantic_feedback_vi": "Không nhận diện được nội dung nói.",
        }

    score = 0.65
    feedback_parts: List[str] = []
    ok = True
    sid = scenario.get("id", "")
    runtime = session.get("runtime_context", {})

    prev_assistant: Optional[str] = None
    for msg in reversed(session.get("history", [])):
        if msg.get("role") == "assistant":
            prev_assistant = msg.get("content", "")
            break

    if prev_assistant and re.search(r"[か？?]", prev_assistant):
        if len(t) < 2:
            score = 0.35
            ok = False
            feedback_parts.append("Câu trả lời quá ngắn so với câu hỏi của đối phương.")
        else:
            score = max(score, 0.72)
            feedback_parts.append("Đã phản hồi trong ngữ cảnh hội thoại.")

    if is_first_turn and opening_score is not None:
        opening_max = sum(int(c.get("score", 0)) for c in scenario.get("opening_evaluation", {}).get("criteria", []))
        opening_max = opening_max or 25
        score = max(score, min(1.0, opening_score.score / opening_max))
        feedback_parts.append(opening_score.feedback_vi)

    if sid == "SC01" and is_first_turn:
        if "すみません" in t or "あのう" in t:
            score = max(score, 0.8)
        if any(k in t for k in ("どこ", "店", "教えて")):
            score = max(score, 0.85)
            feedback_parts.append("Nêu được mục tiêu hỏi đường.")

    if sid == "SC02":
        direction_kw = ("まっすぐ", "曲が", "右", "左", "行", "駅", "信号")
        if any(k in t for k in direction_kw):
            score = max(score, 0.8)
            feedback_parts.append("Có nội dung chỉ đường.")

    if sid == "SC03" and is_first_turn:
        if "いらっしゃい" in t:
            score = max(score, 0.9)
            feedback_parts.append("Chào khách đúng vai nhân viên.")
        elif session.get("timer_expired"):
            score = min(score, 0.45)
            ok = False
            feedback_parts.append("Chào muộn sau khi hết giờ.")

    if sid == "SC04":
        if "ください" in t or "お願い" in t:
            score = max(score, 0.78)
            feedback_parts.append("Cách gọi món lịch sự.")

    order_target = runtime.get("order") or runtime.get("target_order")
    if order_target and isinstance(order_target, str) and sid in ("SC03", "SC04"):
        if order_target[:4] in t or order_target in t:
            score = max(score, 0.88)
            feedback_parts.append("Nội dung khớp món trong kịch bản.")

    dest = runtime.get("destination")
    if dest and sid == "SC01" and dest in t:
        score = max(score, 0.82)

    return {
        "semantic_score": round(min(1.0, max(0.0, score)), 3),
        "semantic_ok": ok and score >= 0.55,
        "semantic_feedback_vi": " ".join(feedback_parts) or "Phù hợp ngữ cảnh hội thoại.",
        "semantic_method": "rule",
    }


def _should_ask_user_to_repeat(transcript: str, semantic: Dict[str, Any]) -> bool:
    if not transcript.strip():
        return False
    score = float(semantic.get("semantic_score") or 0.0)
    return bool(semantic.get("semantic_ok") is False and score <= 0.35)


def _with_no_hallucination_fallback(system_prompt: str) -> str:
    guardrail = (
        "\n\n【聞き取れない時の厳守ルール】\n"
        "相手の発話が意味不明、文脈に合わない、または聞き取れないと思った場合、"
        "住所・道順・店名・メニュー内容を推測して作らないでください。"
        "必ず次の文だけを返してください：\n"
        "申し訳ありません。\nもう一度お願いします。"
    )
    return f"{system_prompt}{guardrail}"


# ---------------------------------------------------------------------------
# Internal: Aggregate + persist
# ---------------------------------------------------------------------------

def _overall_score_from_parts(conversation: int, prosody_100: Optional[int]) -> int:
    if prosody_100 is None:
        return conversation
    return int(round(conversation * 0.6 + prosody_100 * 0.4))


_LOCATION_JA = {
    "Town Hall": "タウンホール",
    "Supermarket": "スーパー",
    "Cafe": "カフェ",
    "Library": "ライブラリ",
    "Bank": "銀行",
    "Hospital": "病院",
    "Gas Station": "ガソリンスタンド",
    "Shopping Mall": "ショッピングモール",
    "Park": "公園",
    "Bus Stop": "バス停",
}


def _normalize_asr_text(text: str) -> str:
    return re.sub(r"[\s、。！？!?・（）()「」『』\"']", "", text or "").lower()


def _text_similarity(left: str, right: str) -> float:
    from difflib import SequenceMatcher

    a = _normalize_asr_text(left)
    b = _normalize_asr_text(right)
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a, b).ratio()


def _expected_user_utterance(
    turn: Dict[str, Any],
    session: Dict[str, Any],
    scenario: Dict[str, Any],
    previous_assistant: str,
) -> Optional[str]:
    sid = scenario.get("id", "")
    runtime = session.get("runtime_context", {})
    transcript = str(turn.get("transcript", ""))
    index = int(turn.get("exchange_index", 0))

    if sid == "SC01" and index == 0:
        destination = runtime.get("destination")
        if isinstance(destination, str):
            place = _LOCATION_JA.get(destination, destination)
            return f"{place}はどこですか"

    if sid == "SC02":
        if any(k in transcript for k in ("右", "左", "まっすぐ", "信号", "曲が")):
            return None
        if previous_assistant and re.search(r"(どこ|どう|行き|行く|道)", previous_assistant):
            return "まっすぐ行って、必要なところで右か左に曲がってください"

    if sid == "SC03":
        if index == 0:
            return "いらっしゃいませ"
        if re.search(r"(注文|ご注文|お願いします|ください)", previous_assistant):
            return "ご注文を確認いたします"

    if sid == "SC04" and index == 0:
        order = runtime.get("order")
        if isinstance(order, str) and order:
            return f"{order}をください"

    return None


def _build_asr_quality_report(
    per_turn: List[Dict[str, Any]],
    session: Dict[str, Any],
    scenario: Dict[str, Any],
) -> Dict[str, Any]:
    issues: List[Dict[str, Any]] = []
    previous_assistant = ""
    assistant_by_exchange = {
        int(t.get("exchange_index", 0)): str(t.get("transcript", ""))
        for t in session.get("turns", [])
        if t.get("role") == "assistant"
    }

    for turn in per_turn:
        index = int(turn.get("turn", 0))
        expected = _expected_user_utterance(turn, session, scenario, previous_assistant)
        recognized = str(turn.get("transcript", ""))
        similarity = _text_similarity(expected or "", recognized)
        warning = bool(expected and recognized and similarity < 0.55)

        turn["expected_transcript"] = expected
        turn["asr_similarity"] = round(similarity, 3) if expected else None
        turn["asr_warning"] = warning

        if warning:
            issues.append({
                "turn": index,
                "expected": expected,
                "recognized": recognized,
                "message_vi": "⚠️ Có thể ASR nhận diện sai.",
            })

        previous_assistant = assistant_by_exchange.get(index, previous_assistant)

    return {
        "issues": issues,
        "summary_vi": (
            "Có lượt có khả năng ASR nhận diện sai."
            if issues else "Không phát hiện lệch ASR rõ ràng theo rule hiện tại."
        ),
    }


def _aggregate_session_from_turns(session: Dict[str, Any]) -> Dict[str, Any]:
    import numpy as np

    scenario = _load_scenario(session.get("scenario_id", ""))
    user_turns = [t for t in session.get("turns", []) if t.get("role") == "user"]
    per_turn: List[Dict[str, Any]] = []
    for t in user_turns:
        per_turn.append({
            "turn": int(t.get("exchange_index", 0)),
            "transcript": t.get("transcript", ""),
            "sentence_type": t.get("sentence_type", "statement"),
            "semantic_score": t.get("semantic_score"),
            "semantic_ok": t.get("semantic_ok"),
            "semantic_feedback_vi": t.get("semantic_feedback_vi", ""),
            "prosody_score": t.get("prosody_score"),
            "confidence": t.get("prosody_confidence", 0.0),
            "low_confidence": t.get("low_confidence", False),
            "f0_user": t.get("f0_user", []),
            "f0_reference": t.get("f0_reference", []),
            "feedback_vi": t.get("prosody_feedback_vi", ""),
            "reference_source": t.get("reference_source"),
            "method": t.get("method"),
            "user_audio_file_url": t.get("user_audio_file_url"),
            "reference_audio_file_url": t.get("reference_audio_file_url"),
            "reference_audio_url": t.get("reference_audio_url"),
            "waveform_user": t.get("waveform_user", []),
            "waveform_reference": t.get("waveform_reference", []),
        })

    asr_quality = _build_asr_quality_report(per_turn, session, scenario)

    valid = [
        t for t in per_turn
        if t.get("prosody_score") is not None and not t.get("low_confidence")
    ]
    prosody_report: Optional[Dict[str, Any]] = None
    prosody_100: Optional[int] = None

    if not user_turns:
        prosody_report = {
            "overall_prosody_score": None,
            "confidence": 0.0,
            "per_turn": [],
            "summary_feedback": "Không có lượt nói để đánh giá prosody.",
        }
    elif not valid:
        prosody_report = {
            "overall_prosody_score": None,
            "confidence": 0.0,
            "per_turn": per_turn,
            "summary_feedback": "Không đủ dữ liệu prosody (âm thanh không rõ).",
        }
    else:
        scores = [float(t["prosody_score"]) for t in valid]
        mean_score = float(np.mean(scores))
        mean_conf = float(np.mean([t["confidence"] for t in valid]))
        if mean_score >= 0.75:
            summary = "Ngữ điệu tự nhiên, nghe gần với người bản xứ ✅"
        elif mean_score >= 0.55:
            summary = "Ngữ điệu khá tốt, còn một số chỗ cần cải thiện"
        else:
            summary = f"Cần luyện thêm ngữ điệu. {valid[0].get('feedback_vi', '')}".strip()
        prosody_100 = int(round(mean_score * 100))
        prosody_report = {
            "overall_prosody_score": round(mean_score, 3),
            "confidence": round(mean_conf, 3),
            "per_turn": per_turn,
            "summary_feedback": summary,
        }

    return {
        "per_turn": per_turn,
        "prosody_report": prosody_report,
        "prosody_score_100": prosody_100,
        "asr_quality": asr_quality,
    }


def _empty_session_result(message: str) -> SessionResult:
    return SessionResult(
        total_score=0,
        conversation_score=0,
        prosody_score=None,
        overall_score=0,
        criteria_scores=[],
        overall_feedback_vi=message,
        per_turn=[],
        prosody_report=None,
        asr_quality=None,
    )


def _persist_turn_row(session_id: str, turn: Dict[str, Any]) -> None:
    try:
        from app.core.db import SessionLocal
        from app.repositories.scenario_session_repository import save_turn_row

        db = SessionLocal()
        try:
            save_turn_row(db, session_id, turn)
        finally:
            db.close()
    except Exception as exc:
        logger.warning(
            "SCENARIO_TURN_PERSIST_FAILED",
            extra={"extra": {"session_id": session_id, "error": str(exc)}},
        )


def _persist_session_complete(
    session_id: str,
    session: Dict[str, Any],
    result: SessionResult,
) -> None:
    try:
        from app.core.db import SessionLocal
        from app.repositories.scenario_session_repository import complete_db_session

        db = SessionLocal()
        try:
            complete_db_session(
                db,
                session_id,
                conversation_score=result.conversation_score,
                prosody_score=result.prosody_score,
                overall_score=result.overall_score,
                overall_feedback_vi=result.overall_feedback_vi,
                result_json={
                    "criteria_scores": [
                        {
                            "criteria": c.criteria,
                            "score": c.score,
                            "max_score": c.max_score,
                            "feedback_vi": c.feedback_vi,
                        }
                        for c in result.criteria_scores
                    ],
                    "per_turn": result.per_turn,
                    "prosody_report": result.prosody_report,
                    "asr_quality": result.asr_quality,
                },
            )
        finally:
            db.close()
    except Exception as exc:
        logger.warning(
            "SCENARIO_DB_COMPLETE_FAILED",
            extra={"extra": {"session_id": session_id, "error": str(exc)}},
        )


# ---------------------------------------------------------------------------
# Internal: Ollama call
# ---------------------------------------------------------------------------

async def _call_ollama(
    messages: List[Dict[str, str]],
    format_json: bool = False,
) -> str:
    llm_client = get_llm_client()
    if llm_client is None:
        logger.warning(
            "CONVERSATION_OLLAMA_UNAVAILABLE",
            extra={"extra": {"event": "CONVERSATION_OLLAMA_UNAVAILABLE"}},
        )
        if format_json:
            return '{"criteria_scores":[],"overall_feedback_vi":"Không thể kết nối AI."}'
        return "申し訳ありません、もう一度お願いします。"

    model = get_ollama_model()
    kwargs: Dict[str, Any] = {
        "model": model,
        "messages": messages,
        "options": {
            "temperature": 0.2 if format_json else 0.7,
            "num_predict": 2048 if format_json else 256,
        },
    }
    if format_json:
        kwargs["format"] = "json"

    try:
        loop = asyncio.get_running_loop()
        response = await loop.run_in_executor(None, lambda: llm_client.chat(**kwargs))
        return response["message"]["content"]
    except Exception as exc:
        logger.warning(
            "CONVERSATION_OLLAMA_ERROR",
            extra={"extra": {"event": "CONVERSATION_OLLAMA_ERROR", "error": str(exc)}},
        )
        if format_json:
            return '{"criteria_scores":[],"overall_feedback_vi":"Không thể kết nối AI."}'
        return "申し訳ありません、もう一度お願いします。"


# ---------------------------------------------------------------------------
# Internal: opening evaluation
# ---------------------------------------------------------------------------

def _evaluate_opening(
    message: str,
    criteria: List[Dict[str, Any]],
    timer_elapsed_s: Optional[float] = None,
) -> OpeningScore:
    score = 0
    parts: List[str] = []

    for c in criteria:
        name: str = c.get("name", "")
        max_score: int = int(c.get("score", 0))
        passed = False

        if "すみません" in name:
            passed = "すみません" in message or "あのう" in message
        elif "ですか" in name or "lịch sự" in name:
            passed = "ですか" in message or "ますか" in message or "ください" in message
        elif "địa điểm" in name or "rõ" in name:
            location_kw = ["店", "どこ", "場所", "駅", "病院", "学校", "を教えて",
                           "Hall", "Market", "Library", "Cafe", "Bank", "Hospital",
                           "Station", "Mall", "Park", "Stop"]
            passed = any(k in message for k in location_kw)
        elif "いらっしゃいませ" in name:
            passed = "いらっしゃいませ" in message or "いらっしゃい" in message
        elif "3 giây" in name or "3s" in name:
            passed = timer_elapsed_s is not None and timer_elapsed_s <= 3.0

        score += max_score if passed else 0
        parts.append(f"{'✓' if passed else '✗'} {name}")

    return OpeningScore(score=score, feedback_vi=" | ".join(parts))


# ---------------------------------------------------------------------------
# Internal: parse LLM scoring JSON
# ---------------------------------------------------------------------------

_INTERROGATIVE_WORDS = re.compile(
    r"(どこ|なに|なん|いつ|だれ|どう|いくら|どちら|どれ|なぜ|なんで|どんな|どの|いかが)"
)
_QUESTION_ENDINGS = re.compile(
    r"(ですか|ますか|でしょうか|ませんか|いいですか|よろしいですか|できますか|ありますか|いますか|か|かな)[。！？!?]*$"
)
_STATEMENT_ENDINGS = re.compile(
    r"(ください|お願いします|いたします|します|ました|です|ます|でした|ありがとう|すみません|いらっしゃいませ)[。！？!]*$"
)


def _detect_sentence_type(transcript: str, session_id: str) -> str:
    """
    Suy luận sentence type từ ngữ cảnh hội thoại trước, rule chỉ là fallback.

    Tier 1 (context): LLM vừa hỏi → user trả lời thường là statement/reply
    Tier 2 (context): vai trò kịch bản — nhân viên chào/order, khách hỏi/order
    Tier 3 (transcript): đuôi か/？ hoặc từ hỏi — question
    Fallback: statement
    """
    t = transcript.strip()
    session = _load_session(session_id)
    scenario: Optional[Dict[str, Any]] = None
    if session:
        try:
            scenario = _load_scenario(session.get("scenario_id", ""))
        except ValueError:
            scenario = None

    # Tier 1 — dấu hiệu mạnh trong chính câu nói, không chỉ dựa dấu câu cuối
    if _QUESTION_ENDINGS.search(t):
        return "question"
    if _INTERROGATIVE_WORDS.search(t) and not _STATEMENT_ENDINGS.search(t):
        return "question"
    if _STATEMENT_ENDINGS.search(t):
        return "statement"

    # Tier 2 — lịch sử hội thoại (history, không phải messages)
    if session:
        history: List[Dict[str, Any]] = session.get("history", [])
        for msg in reversed(history):
            if msg.get("role") == "assistant":
                prev_reply = msg.get("content", "")
                if re.search(r"[か？?]", prev_reply):
                    return "statement"
                break

    # Tier 3 — gợi ý từ vai trò người học trong kịch bản
    if scenario:
        user_role = str(scenario.get("user_role", "")).lower()
        if any(k in user_role for k in ("nhân viên", "phục vụ", "staff")):
            if re.search(r"(いらっしゃい|ご注文|かしこまり|少々|お待ち)", t):
                return "statement"
        if any(k in user_role for k in ("khách", "du lịch", "hỏi đường")):
            if re.search(r"(ください|お願い|注文)", t) and not re.search(r"[か？?]$", t):
                return "statement"

    # Tier 4 — rule fallback
    if re.search(r"[？?]$", t):
        return "question"

    return "statement"


def _strip_markdown_json(text: str) -> str:
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s*```$", "", text)
    return text.strip()


def _parse_scoring_response(
    raw: str,
    rubric: List[Dict[str, Any]],
) -> RubricResult:
    fallback_scores = [
        CriteriaScore(
            criteria=r["criteria"],
            score=0,
            max_score=r["weight"],
            feedback_vi="Không thể đánh giá — lỗi kết nối AI.",
        )
        for r in rubric
    ]

    try:
        cleaned = _strip_markdown_json(raw)
        parsed: Dict[str, Any] = json.loads(cleaned)
    except (json.JSONDecodeError, TypeError):
        logger.warning(
            "SCORING_JSON_PARSE_FAILED",
            extra={"extra": {"event": "SCORING_JSON_PARSE_FAILED", "raw_preview": raw[:200]}},
        )
        return RubricResult(
            total_score=0,
            criteria_scores=fallback_scores,
            overall_feedback_vi="Không thể chấm điểm — lỗi phân tích JSON.",
        )

    raw_list = parsed.get("criteria_scores", [])
    if not isinstance(raw_list, list) or len(raw_list) == 0:
        return RubricResult(
            total_score=0,
            criteria_scores=fallback_scores,
            overall_feedback_vi=str(parsed.get("overall_feedback_vi", "Không có nhận xét.")),
        )

    criteria_scores: List[CriteriaScore] = []
    total = 0
    for item in raw_list:
        if not isinstance(item, dict):
            continue
        raw_score = int(item.get("score", 0))
        max_s = int(item.get("max_score", 0))
        clamped = max(0, min(raw_score, max_s))
        total += clamped
        criteria_scores.append(
            CriteriaScore(
                criteria=str(item.get("criteria", "")),
                score=clamped,
                max_score=max_s,
                feedback_vi=str(item.get("feedback_vi", "")),
            )
        )

    if len(criteria_scores) != len(rubric):
        logger.warning(
            "SCORING_CRITERIA_COUNT_MISMATCH",
            extra={"extra": {
                "event": "SCORING_CRITERIA_COUNT_MISMATCH",
                "expected": len(rubric),
                "got": len(criteria_scores),
            }},
        )
        return RubricResult(
            total_score=0,
            criteria_scores=fallback_scores,
            overall_feedback_vi=str(parsed.get("overall_feedback_vi", "Không có nhận xét.")),
        )

    return RubricResult(
        total_score=total,
        criteria_scores=criteria_scores,
        overall_feedback_vi=str(parsed.get("overall_feedback_vi", "Không có nhận xét.")),
    )
