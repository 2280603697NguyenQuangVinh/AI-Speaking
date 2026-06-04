from __future__ import annotations
from typing import Dict, List, Tuple
import asyncio
import time

import numpy as np
from faster_whisper import WhisperModel
import librosa

from app.logging.logger import get_logger


logger = get_logger(__name__)


class ASRService:
    """
    Wrapper cho Whisper (faster-whisper).
    Trả về transcript, duration, language và confidence_mean.
    """

    def __init__(self, model_name: str):
        self.model_name = model_name
        self._model: WhisperModel | None = None

    def _ensure_model(self) -> None:
        if self._model is None:
            # device="cpu" để dễ chạy ở mọi môi trường; có thể đổi sang "cuda"
            self._model = WhisperModel(
                self.model_name,
                device="cpu",
                compute_type="int8",
            )

    def _sync_transcribe(self, local_path: str) -> Tuple[List[object], object]:
        self._ensure_model()
        assert self._model is not None
        segments_iter, info = self._model.transcribe(
            local_path,
            beam_size=5,
            vad_filter=True,
            language="ja",
            initial_prompt="道案内の会話。左折、右折、まっすぐ、交差点、北、南、東、西、角、信号、渡る。",
            condition_on_previous_text=False,
            temperature=0.0,
        )
        segments = list(segments_iter)
        return segments, info

    async def transcribe(self, local_path: str) -> Dict:
        start = time.time()
        loop = asyncio.get_running_loop()

        try:
            segments, info = await loop.run_in_executor(
                None, self._sync_transcribe, local_path
            )
        except Exception as exc:  # noqa: BLE001
            latency_ms = int((time.time() - start) * 1000)
            logger.error(
                "ASR_FAILED",
                extra={
                    "extra": {
                        "event": "ASR_FAILED",
                        "audio_path": local_path,
                        "asr_latency_ms": latency_ms,
                        "error_type": "ASR_ERROR",
                        "error_msg": str(exc),
                    }
                },
            )
            raise

        # tổng hợp kết quả
        transcript_parts: List[str] = []
        avg_logprobs: List[float] = []
        end_times: List[float] = []

        for seg in segments:
            # seg.text, seg.avg_logprob, seg.end
            text = getattr(seg, "text", "") or ""
            transcript_parts.append(text.strip())
            if hasattr(seg, "avg_logprob") and seg.avg_logprob is not None:
                avg_logprobs.append(float(seg.avg_logprob))
            if hasattr(seg, "end") and seg.end is not None:
                end_times.append(float(seg.end))

        transcript = " ".join(p for p in transcript_parts if p).strip()

        if hasattr(info, "language"):
            language = info.language or "unknown"
        else:
            language = "unknown"

        # duration: ưu tiên info.duration nếu có, fallback end_times hoặc librosa
        duration = None
        if hasattr(info, "duration") and info.duration is not None:
            duration = float(info.duration)
        elif end_times:
            duration = max(end_times)
        else:
            try:
                duration = float(librosa.get_duration(path=local_path))
            except Exception as exc:  # noqa: BLE001
                logger.warning("Failed to get audio duration for %s: %s", local_path, exc)
                duration = 0.0

        if avg_logprobs:
            mean_logprob = float(np.mean(avg_logprobs))
            confidence = float(np.exp(mean_logprob))
            confidence = float(max(0.0, min(1.0, confidence)))
        else:
            confidence = 0.0

        latency_ms = int((time.time() - start) * 1000)

        logger.info(
            "ASR_COMPLETED",
            extra={
                "extra": {
                    "event": "ASR_COMPLETED",
                    "audio_path": local_path,
                    "asr_latency_ms": latency_ms,
                    "language": language,
                    "duration": duration,
                }
            },
        )

        return {
            "transcript": transcript,
            "duration": duration,
            "language": language,
            "asr_latency": latency_ms,
            "confidence": confidence,
            "avg_logprobs": avg_logprobs,
        }

