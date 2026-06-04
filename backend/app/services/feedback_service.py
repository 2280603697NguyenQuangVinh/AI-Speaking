"""
feedback_service.py — Workstream 4A

Nguyên tắc bắt buộc:
- LLM chỉ nhận structured facts từ rule engine.
- KHÔNG pass audio, KHÔNG pass raw F0 data.
- KHÔNG để LLM tự suy luận pitch từ bất cứ thứ gì ngoài error list.
"""
from __future__ import annotations

import asyncio
import concurrent.futures
import json
import logging
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional


# ---------------------------------------------------------------------------
# Dataclasses
# ---------------------------------------------------------------------------

@dataclass
class FeedbackInput:
    word: str                           # từ người học vừa nói
    reading: str                        # hiragana reading
    detected_accent_type: str           # heiban/atamadaka/nakadaka/odaka
    expected_accent_type: str
    detected_hl_pattern: List[str]      # ["H","L","L"]
    expected_hl_pattern: List[str]      # ["L","H","H","H"]
    match_percent: float                # 0.0–100.0
    pitch_score: Optional[float]
    mora_errors: List[Dict[str, Any]]   # từ pitch_analysis_records
    rule_results: List[Dict[str, Any]]  # từ pitch_rule_service
    overall_score: float                # từ scoring_breakdowns
    was_skipped: bool                   # pitch analysis bị skip không


@dataclass
class FeedbackResult:
    main_error: str         # lỗi chính cụ thể, tiếng Việt
    correction_tip: str     # cách sửa, tiếng Việt
    example: str            # ví dụ so sánh, tiếng Việt
    encouragement: str      # câu động viên ngắn, tiếng Việt
    improvement_score: int  # 0–100, LLM ước tính mức độ cần cải thiện
    source: str             # "llm" hoặc "template"


# ---------------------------------------------------------------------------
# Fallback templates
# ---------------------------------------------------------------------------

FALLBACK_TEMPLATES: Dict[str, FeedbackResult] = {
    "heiban": FeedbackResult(
        main_error="Từ này thuộc loại Heiban - giọng bắt đầu thấp rồi lên cao và giữ đều.",
        correction_tip="Hãy bắt đầu thấp ở mora đầu tiên, sau đó lên cao và duy trì đến cuối từ.",
        example="Pattern chuẩn: L→H→H→H (thấp rồi cao đều)",
        encouragement="Luyện tập thêm, bạn sẽ quen dần!",
        improvement_score=50,
        source="template",
    ),
    "atamadaka": FeedbackResult(
        main_error="Từ này thuộc loại Atamadaka - mora đầu cao, các mora sau thấp.",
        correction_tip="Hãy nhấn mạnh mora đầu tiên, sau đó hạ giọng xuống ngay.",
        example="Pattern chuẩn: H→L→L→L (cao rồi thấp ngay)",
        encouragement="Chú ý mora đầu tiên là quan trọng nhất!",
        improvement_score=50,
        source="template",
    ),
    "nakadaka": FeedbackResult(
        main_error="Từ này thuộc loại Nakadaka - giọng lên ở giữa rồi hạ xuống.",
        correction_tip="Bắt đầu thấp, lên cao ở mora giữa, sau đó hạ xuống.",
        example="Pattern chuẩn: L→H→H→L (thấp, cao, rồi thấp)",
        encouragement="Timing của điểm hạ giọng rất quan trọng!",
        improvement_score=50,
        source="template",
    ),
    "odaka": FeedbackResult(
        main_error="Từ này thuộc loại Odaka - giọng lên cao đến mora cuối rồi hạ.",
        correction_tip="Bắt đầu thấp, lên cao dần và hạ giọng sau mora cuối cùng.",
        example="Pattern chuẩn: L→H→H (thấp rồi cao đến cuối)",
        encouragement="Để ý điểm hạ giọng xuất hiện sau từ, không phải trong từ!",
        improvement_score=50,
        source="template",
    ),
    "skipped": FeedbackResult(
        main_error="Không thể phân tích pitch accent chi tiết cho từ này.",
        correction_tip="Hãy thử phát âm rõ hơn và đảm bảo từ nằm trong danh sách từ vựng N5/N4.",
        example="",
        encouragement="Hãy thử lại với từ khác!",
        improvement_score=0,
        source="template",
    ),
}


def get_fallback(expected_accent_type: str, was_skipped: bool) -> FeedbackResult:
    """Trả về template phù hợp khi LLM không khả dụng hoặc pitch bị skip."""
    if was_skipped:
        return FALLBACK_TEMPLATES["skipped"]
    return FALLBACK_TEMPLATES.get(expected_accent_type, FALLBACK_TEMPLATES["heiban"])


# ---------------------------------------------------------------------------
# Prompt templates
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = (
    "Bạn là giáo viên phát âm tiếng Nhật chuyên về pitch accent.\n"
    "Nhiệm vụ: phân tích lỗi phát âm và đưa ra phản hồi ngắn gọn bằng tiếng Việt.\n"
    "Chỉ dựa vào thông tin được cung cấp. Không suy luận thêm.\n"
    "Trả về JSON hợp lệ theo đúng schema được yêu cầu."
)

USER_PROMPT_TEMPLATE = """\
Người học phát âm từ: {word} ({reading})

Kết quả phân tích:
- Pattern người học: {detected_pattern}
- Pattern chuẩn: {expected_pattern}
- Loại accent người học: {detected_type}
- Loại accent chuẩn: {expected_type}
- Tỷ lệ khớp: {match_percent:.1f}%
- Điểm pitch: {pitch_score}

Các lỗi cụ thể:
{error_list}

Yêu cầu: Trả về JSON với đúng các field sau, không thêm field khác:
{{
  "main_error": "mô tả lỗi chính trong 1-2 câu tiếng Việt",
  "correction_tip": "cách sửa cụ thể trong 1-2 câu tiếng Việt",
  "example": "ví dụ so sánh pattern đúng vs sai",
  "encouragement": "câu động viên ngắn tiếng Việt",
  "improvement_score": số từ 0-100
}}"""

# Required JSON keys from LLM response
_REQUIRED_FIELDS = {"main_error", "correction_tip", "example", "encouragement", "improvement_score"}


# ---------------------------------------------------------------------------
# Helper: build error list text from FeedbackInput
# ---------------------------------------------------------------------------

def _build_error_list(fi: FeedbackInput) -> str:
    """
    Convert mora_errors và rule_results thành danh sách text tiếng Việt.
    Mỗi lỗi 1 dòng. Dùng explanation_vi từ rule_results nếu có.
    """
    lines: List[str] = []

    # Mora-level errors
    for err in fi.mora_errors:
        mora = err.get("mora", "?")
        mora_idx = err.get("mora_index", "?")
        expected = err.get("expected", "?")
        detected = err.get("detected", "?")
        direction = "lên cao" if expected == "H" else "xuống thấp"
        lines.append(
            f"- Mora thứ {mora_idx + 1 if isinstance(mora_idx, int) else mora_idx}"
            f" ({mora}) cần {direction} nhưng phát âm {'cao' if detected == 'H' else 'thấp'}"
        )

    # Rule-level results (chỉ lấy failed rules)
    for rule in fi.rule_results:
        if rule.get("passed", True):
            continue
        # Ưu tiên explanation_vi nếu có, fallback sang explanation_en
        explanation = (
            rule.get("explanation_vi")
            or rule.get("explanation_en")
            or rule.get("rule_name", "lỗi không xác định")
        )
        lines.append(f"- {explanation}")

    if not lines:
        lines.append("- Không có lỗi cụ thể được phát hiện")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Helper: strip markdown code fences from LLM response
# ---------------------------------------------------------------------------

def _strip_markdown_json(text: str) -> str:
    """Remove ```json ... ``` or ``` ... ``` wrapping if present."""
    text = text.strip()
    # Remove opening fence (```json or ```)
    text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
    # Remove closing fence
    text = re.sub(r"\s*```$", "", text)
    return text.strip()


# ---------------------------------------------------------------------------
# Core async function
# ---------------------------------------------------------------------------

async def generate_feedback(
    feedback_input: FeedbackInput,
    llm_client,  # anthropic.AsyncAnthropic | openai.AsyncOpenAI | ollama.Client | None
) -> FeedbackResult:
    """
    Generate LLM feedback for a pitch analysis result.

    - If was_skipped=True → return fallback template immediately.
    - If llm_client is None → return fallback template.
    - Call LLM with max_tokens=300, temperature=0.3.
    - Parse JSON; if parse fails or fields missing → return fallback.
    - Returns FeedbackResult with source="llm" on success.
    """
    # Fast path: pitch was skipped or no LLM client
    if feedback_input.was_skipped or llm_client is None:
        return get_fallback(feedback_input.expected_accent_type, feedback_input.was_skipped)

    # Build prompt
    pitch_score_str = (
        f"{feedback_input.pitch_score:.1f}"
        if feedback_input.pitch_score is not None
        else "N/A"
    )
    error_list_text = _build_error_list(feedback_input)
    user_prompt = USER_PROMPT_TEMPLATE.format(
        word=feedback_input.word,
        reading=feedback_input.reading,
        detected_pattern="→".join(feedback_input.detected_hl_pattern) or "N/A",
        expected_pattern="→".join(feedback_input.expected_hl_pattern) or "N/A",
        detected_type=feedback_input.detected_accent_type,
        expected_type=feedback_input.expected_accent_type,
        match_percent=feedback_input.match_percent,
        pitch_score=pitch_score_str,
        error_list=error_list_text,
    )

    raw_response: Optional[str] = None

    try:
        # Detect client type by module name to avoid hard import dependency
        client_module = type(llm_client).__module__

        if "anthropic" in client_module:
            # Anthropic AsyncAnthropic
            response = await llm_client.messages.create(
                model="claude-3-haiku-20240307",
                max_tokens=300,
                temperature=0.3,
                system=SYSTEM_PROMPT,
                messages=[{"role": "user", "content": user_prompt}],
            )
            raw_response = response.content[0].text

        elif "openai" in client_module:
            # OpenAI AsyncOpenAI
            response = await llm_client.chat.completions.create(
                model="gpt-4o-mini",
                max_tokens=300,
                temperature=0.3,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt},
                ],
            )
            raw_response = response.choices[0].message.content

        elif "ollama" in client_module:
            from app.core.llm_client import get_ollama_model

            model = get_ollama_model()
            loop = asyncio.get_running_loop()
            response = await loop.run_in_executor(
                None,
                lambda: llm_client.chat(
                    model=model,
                    messages=[
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": user_prompt},
                    ],
                    options={
                        "temperature": 0.3,
                        "num_predict": 300,
                    },
                    format="json",
                ),
            )
            raw_response = response["message"]["content"]

        else:
            # Unknown client type → fallback
            return get_fallback(feedback_input.expected_accent_type, feedback_input.was_skipped)

    except Exception as exc:  # noqa: BLE001 — any LLM error → fallback
        import logging
        logging.getLogger(__name__).warning(
            "LLM feedback generation failed (%s): %s",
            type(exc).__name__, exc,
        )
        return get_fallback(feedback_input.expected_accent_type, feedback_input.was_skipped)

    # Parse JSON response
    try:
        cleaned = _strip_markdown_json(raw_response or "")
        parsed: Dict[str, Any] = json.loads(cleaned)
    except (json.JSONDecodeError, TypeError):
        return get_fallback(feedback_input.expected_accent_type, feedback_input.was_skipped)

    # Validate required fields
    if not _REQUIRED_FIELDS.issubset(parsed.keys()):
        return get_fallback(feedback_input.expected_accent_type, feedback_input.was_skipped)

    # Clamp improvement_score to [0, 100]
    try:
        improvement_score = int(max(0, min(100, int(parsed["improvement_score"]))))
    except (ValueError, TypeError):
        improvement_score = 50

    return FeedbackResult(
        main_error=str(parsed["main_error"]),
        correction_tip=str(parsed["correction_tip"]),
        example=str(parsed["example"]),
        encouragement=str(parsed["encouragement"]),
        improvement_score=improvement_score,
        source="llm",
    )


def generate_feedback_sync(
    feedback_input: FeedbackInput,
    llm_client,  # anthropic.AsyncAnthropic | openai.AsyncOpenAI | ollama.Client | None
) -> FeedbackResult:
    """
    Sync wrapper for worker processes.

    Uses asyncio.run() when no loop is active.
    If called from a running event loop, execute the coroutine in a helper
    thread to avoid RuntimeError.
    """
    if feedback_input.was_skipped or llm_client is None:
        return get_fallback(feedback_input.expected_accent_type, feedback_input.was_skipped)

    logger = logging.getLogger(__name__)
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        try:
            return asyncio.run(generate_feedback(feedback_input, llm_client))
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "generate_feedback_sync failed (no loop): %s", exc,
            )
            return get_fallback(feedback_input.expected_accent_type, feedback_input.was_skipped)

    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(asyncio.run, generate_feedback(feedback_input, llm_client))
        try:
            return future.result()
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "generate_feedback_sync failed (thread pool): %s", exc,
            )
            return get_fallback(feedback_input.expected_accent_type, feedback_input.was_skipped)


# ---------------------------------------------------------------------------
# Utility: build FeedbackInput from raw DB field dicts
# (used by feedback_worker to avoid import cycles)
# ---------------------------------------------------------------------------

def build_feedback_input_from_records(
    *,
    transcript: Optional[str],
    normalized_reading: Optional[str],
    detected_accent_type: Optional[str],
    expected_accent_type: Optional[str],
    detected_hl_pattern: Optional[str],      # stored as "H-L-H"
    expected_hl_pattern: Optional[str],
    match_percent: Optional[float],
    pitch_score: Optional[float],
    error_details_json: Optional[Dict[str, Any]],
    overall_score: float,
    pitch_was_skipped: bool,
) -> FeedbackInput:
    """Convert flat DB record fields into a FeedbackInput dataclass."""
    def _parse_pattern(p: Optional[str]) -> List[str]:
        if not p:
            return []
        return [tok for tok in p.split("-") if tok]

    error_details = error_details_json or {}
    mora_errors: List[Dict[str, Any]] = error_details.get("mora_errors", [])
    rule_results: List[Dict[str, Any]] = error_details.get("rule_results", [])

    return FeedbackInput(
        word=transcript or "",
        reading=normalized_reading or "",
        detected_accent_type=detected_accent_type or "unknown",
        expected_accent_type=expected_accent_type or "unknown",
        detected_hl_pattern=_parse_pattern(detected_hl_pattern),
        expected_hl_pattern=_parse_pattern(expected_hl_pattern),
        match_percent=float(match_percent or 0.0),
        pitch_score=pitch_score,
        mora_errors=mora_errors,
        rule_results=rule_results,
        overall_score=float(overall_score),
        was_skipped=pitch_was_skipped,
    )
