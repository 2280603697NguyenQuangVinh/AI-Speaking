"""
prosody_question_service.py

Rule-based evaluator cho câu hỏi tiếng Nhật.
Không dùng ML — dựa trên pattern intonation câu hỏi.

Lý do không dùng pseudo-label cho câu hỏi:
  Deep analysis cho thấy learner score CAO HƠN native
  trên DTW/corr (sep hướng ngược), nên formula ML
  không đáng tin cho sentence_type=question.
"""

import numpy as np
from typing import Optional


class QuestionContourEvaluator:

    NATIVE_PITCH_RANGE_MEAN = 91.5   # Hz (từ deep_analyze_features.py)
    NATIVE_PITCH_RANGE_STD  = 56.71  # Hz
    OVER_EXAG_THRESHOLD = 176.6      # mean + 1.5*std → penalty=1.0
    OVER_EXAG_SOFT      = 130.0      # mean + 0.68*std → penalty=0.5

    def evaluate(
        self,
        f0_contour: list,   # 100 frames, z-score normalized
        f0_raw: list,       # raw Hz values (unvoiced=NaN hoặc 0)
        dtw_sim: float,
    ) -> dict:
        rise_presence = self._compute_rise_presence(f0_contour)
        rise_timing   = self._compute_rise_timing(f0_contour)
        smoothness    = self._compute_smoothness(f0_contour)
        over_exag     = self._compute_over_exaggeration(f0_raw)

        score = (
            0.35 * rise_presence
            + 0.30 * rise_timing
            + 0.20 * smoothness
            + 0.15 * dtw_sim
            - 0.10 * over_exag
        )
        score = float(np.clip(score, 0.0, 1.0))

        return {
            "score":               score,
            "rise_presence":       round(rise_presence, 4),
            "rise_timing_match":   round(rise_timing, 4),
            "contour_smoothness":  round(smoothness, 4),
            "over_exaggeration":   round(over_exag, 4),
            "dtw_sim":             round(dtw_sim, 4),
        }

    def _compute_rise_presence(self, f0: list) -> float:
        arr = np.array(f0)
        last_30 = arr[70:]
        x = np.arange(len(last_30))
        slope = np.polyfit(x, last_30, 1)[0]
        if slope > 0.03:
            return 1.0
        elif slope > 0:
            return 0.6
        else:
            return 0.0

    def _compute_rise_timing(self, f0: list) -> float:
        arr = np.array(f0)
        rise_start: Optional[float] = None
        for i in range(0, 90, 5):
            window = arr[i: i + 10]
            window_slope = np.polyfit(np.arange(10), window, 1)[0]
            if window_slope > 0.02:
                rise_start = i / 100.0
                break

        if rise_start is None:
            return 0.0

        deviation = abs(rise_start - 0.75)
        if deviation < 0.15:
            return 1.0
        elif deviation < 0.30:
            return 0.6
        else:
            return 0.2

    def _compute_smoothness(self, f0: list) -> float:
        arr = np.array(f0)
        diffs = np.diff(arr)
        std_diffs = np.std(diffs)
        return float(np.clip(1.0 / (1.0 + std_diffs * 3), 0.0, 1.0))

    def _compute_over_exaggeration(self, f0_raw: list) -> float:
        f0_valid = [v for v in f0_raw
                    if v is not None and not np.isnan(float(v)) and float(v) > 0]
        if not f0_valid:
            return 0.0
        arr = np.array(f0_valid, dtype=float)
        pitch_range = float(np.percentile(arr, 95) - np.percentile(arr, 5))
        if pitch_range > self.OVER_EXAG_THRESHOLD:
            return 1.0
        elif pitch_range > self.OVER_EXAG_SOFT:
            return 0.5
        else:
            return 0.0

    def get_feedback_vi(self, result: dict) -> str:
        score  = result["score"]
        rise   = result["rise_presence"]
        timing = result["rise_timing_match"]
        smooth = result["contour_smoothness"]
        over   = result["over_exaggeration"]

        if score >= 0.75:
            return "Câu hỏi nghe tự nhiên ✅"

        issues = []
        if rise < 0.5:
            issues.append("Chưa lên giọng ở cuối câu hỏi ↗")
        if timing < 0.5 and rise >= 0.5:
            issues.append(
                "Lên giọng chưa đúng thời điểm "
                "(nên lên ở 3/4 cuối câu)"
            )
        if smooth < 0.4:
            issues.append(
                "Đường pitch thay đổi hơi gấp, "
                "thử lên giọng mượt hơn"
            )
        if over >= 0.5:
            issues.append(
                "Lên giọng quá mạnh, "
                "tiếng Nhật cần lên nhẹ hơn ↗"
            )

        return (
            " | ".join(issues)
            if issues
            else "Cần luyện thêm intonation câu hỏi"
        )
