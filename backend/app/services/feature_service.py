from typing import Dict, List, Optional, Tuple
import asyncio
import time

import librosa
import numpy as np

from app.logging.logger import get_logger
from app.services.hybrid_scoring_service import asr_logprob_to_confidence


logger = get_logger(__name__)


class FeatureService:
    """
    Service trích xuất feature từ audio + transcript.
    Tính các feature cơ bản:
    - speech_rate: số từ / giây
    - pause_ratio: tỉ lệ thời gian im lặng
    - pitch_range: khoảng dao động F0 (Hz)
    - confidence_mean: hiện tạm thời placeholder, có thể thay bằng ASR confidence sau.
    """

    def _sync_load_audio(self, path: str) -> Tuple[np.ndarray, int, float]:
        y, sr = librosa.load(path, sr=None, mono=True)
        duration = float(librosa.get_duration(y=y, sr=sr))
        return y, sr, duration

    def _compute_features(
        self,
        path: str,
        transcript: str,
        asr_avg_logprobs: Optional[List[float]] = None,
        sample_rate: Optional[int] = None,
    ) -> Dict:
        y, sr, duration = self._sync_load_audio(path)

        if duration <= 0:
            duration = max(len(y) / float(sr or 1), 1e-6)

        # speech_rate: words per second
        words = len(transcript.split())
        speech_rate = float(words) / duration if duration > 0 else 0.0

        # pause_ratio: 1 - (speech_duration / total_duration)
        intervals = librosa.effects.split(y, top_db=30)
        speech_time = 0.0
        for start, end in intervals:
            speech_time += (end - start) / float(sr)
        speech_time = min(speech_time, duration)
        pause_ratio = float(max(0.0, min(1.0, 1.0 - speech_time / duration)))

        # pitch_range: approx từ F0 bằng YIN
        try:
            f0 = librosa.yin(
                y,
                fmin=librosa.note_to_hz("C2"),
                fmax=librosa.note_to_hz("C7"),
                sr=sr,
            )
            f0_valid = f0[(~np.isnan(f0)) & (f0 > 0)]
            if f0_valid.size > 0:
                pitch_range = float(f0_valid.max() - f0_valid.min())
            else:
                pitch_range = 0.0
        except Exception as exc:  # noqa: BLE001
            logger.warning("Pitch range extraction failed: %s", exc)
            pitch_range = 0.0

        if asr_avg_logprobs:
            mean_logprob = float(np.mean(asr_avg_logprobs))
            confidence_mean = asr_logprob_to_confidence(mean_logprob)
        else:
            confidence_mean = 0.0

        result = {
            "speech_rate": speech_rate,
            "pause_ratio": pause_ratio,
            "pitch_range": pitch_range,
            "confidence_mean": confidence_mean,
        }
        if sample_rate is not None:
            result["sample_rate"] = sample_rate
        return result

    async def extract_features(
        self,
        local_path: str,
        transcript: str,
        asr_avg_logprobs: Optional[List[float]] = None,
        sample_rate: Optional[int] = None,
    ) -> Dict:
        start = time.time()
        loop = asyncio.get_running_loop()

        try:
            features = await loop.run_in_executor(
                None, self._compute_features, local_path, transcript, asr_avg_logprobs, sample_rate
            )
        except Exception as exc:  # noqa: BLE001
            latency_ms = int((time.time() - start) * 1000)
            logger.error(
                "FEATURE_EXTRACTION_FAILED",
                extra={
                    "extra": {
                        "event": "FEATURE_EXTRACTION_FAILED",
                        "audio_path": local_path,
                        "feature_latency_ms": latency_ms,
                        "error_type": "FEATURE_EXTRACTION_FAIL",
                        "error_msg": str(exc),
                    }
                },
            )
            raise

        latency_ms = int((time.time() - start) * 1000)

        logger.info(
            "FEATURE_EXTRACTION_COMPLETED",
            extra={
                "extra": {
                    "event": "FEATURE_EXTRACTION_COMPLETED",
                    "feature_latency_ms": latency_ms,
                    "features": features,
                }
            },
        )

        features["feature_latency"] = latency_ms
        return features
