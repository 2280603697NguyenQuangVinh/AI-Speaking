"""
prosody_service.py  — Bước 6

Prosody deviation estimation cho câu trong kịch bản.
2 evaluator:
  statement → ProsodyMLP regression (0-1), input=embeddings(1024)+acoustic(4)=1028
  question  → QuestionContourEvaluator (rule-based)

Confidence < 0.5 → low_confidence=True, warning trong output.
F0 contour KHÔNG đưa vào model input (leakage, r=0.9964 → 0.286 sau fix).
"""

import json
import logging
import numpy as np
import librosa
import torch
import torch.nn as nn
from pathlib import Path
from typing import Optional

from app.services.prosody_question_service import QuestionContourEvaluator

logger = logging.getLogger(__name__)

BASE       = Path(__file__).resolve().parent.parent.parent  # backend/
MODEL_PATH = BASE / "data/models/prosody_mlp_v1.pt"
REFS_PATH  = BASE / "data/prosody_data/jsut_references.json"

EMBED_DIM    = 1024
ACOUSTIC_DIM = 4
INPUT_DIM    = EMBED_DIM + ACOUSTIC_DIM  # 1028 — F0 bỏ (label leakage)


# ─── MLP (must match train_prosody_mlp.py) ────────────────────────────────────

class ProsodyMLP(nn.Module):
    def __init__(self, input_dim: int = 1028):
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(input_dim, 256), nn.ReLU(), nn.Dropout(0.3),
            nn.Linear(256, 64),        nn.ReLU(), nn.Dropout(0.2),
            nn.Linear(64, 1),          nn.Sigmoid(),
        )

    def forward(self, x):
        return self.net(x).squeeze(-1)


# ─── ProsodyService ────────────────────────────────────────────────────────────

class ProsodyService:
    _wav2vec2_model     = None
    _wav2vec2_extractor = None
    _mlp_model          = None
    _device             = None
    _refs               = None          # jsut_references.json cache
    _q_evaluator        = QuestionContourEvaluator()

    # ── Lazy loaders ──────────────────────────────────────────────────────────

    @classmethod
    def _get_device(cls) -> torch.device:
        if cls._device is None:
            if torch.backends.mps.is_available():
                cls._device = torch.device("mps")
            elif torch.cuda.is_available():
                cls._device = torch.device("cuda")
            else:
                cls._device = torch.device("cpu")
        return cls._device

    @classmethod
    def _load_refs(cls) -> dict:
        if cls._refs is None:
            if REFS_PATH.exists():
                cls._refs = json.loads(REFS_PATH.read_text())
            else:
                cls._refs = {}
                logger.warning("PROSODY_REFS_NOT_FOUND: %s", REFS_PATH)
        return cls._refs

    @classmethod
    def _load_wav2vec2(cls):
        if cls._wav2vec2_model is None:
            from transformers import Wav2Vec2Model, Wav2Vec2FeatureExtractor
            model_name = "jonatasgrosman/wav2vec2-large-xlsr-53-japanese"
            logger.info("Loading %s ...", model_name)
            cls._wav2vec2_extractor = Wav2Vec2FeatureExtractor.from_pretrained(model_name)
            cls._wav2vec2_model     = Wav2Vec2Model.from_pretrained(model_name)
            cls._wav2vec2_model.eval()
            cls._wav2vec2_model     = cls._wav2vec2_model.to(cls._get_device())
            logger.info("Wav2Vec2 loaded.")

    @classmethod
    def _load_mlp(cls):
        if cls._mlp_model is None:
            if not MODEL_PATH.exists():
                raise FileNotFoundError(
                    f"prosody_mlp_v1.pt not found at {MODEL_PATH}. "
                    "Run train_prosody_mlp.py first."
                )
            cls._mlp_model = ProsodyMLP(INPUT_DIM).to(cls._get_device())
            cls._mlp_model.load_state_dict(
                torch.load(str(MODEL_PATH), map_location=cls._get_device())
            )
            cls._mlp_model.eval()
            logger.info("ProsodyMLP loaded (input_dim=%d).", INPUT_DIM)

    # ── Feature extraction ────────────────────────────────────────────────────

    @classmethod
    def _extract_f0(cls, y: np.ndarray, sr: int = 16000):
        """Returns (f0_100_norm, f0_raw_hz, voiced_ratio)."""
        f0, voiced_flag, _ = librosa.pyin(y, fmin=70, fmax=400, sr=sr, hop_length=256)
        voiced_ratio = float(np.sum(voiced_flag) / max(len(voiced_flag), 1))

        f0_raw  = f0.copy()
        f0_norm = f0.copy().astype(np.float64)
        f0_norm[~voiced_flag] = np.nan

        if np.all(np.isnan(f0_norm)):
            return [0.0] * 100, f0_raw.tolist(), 0.0

        idx  = np.arange(len(f0_norm))
        mask = np.isnan(f0_norm)
        f0_norm[mask] = np.interp(idx[mask], idx[~mask], f0_norm[~mask])

        mean_f0, std_f0 = np.mean(f0_norm), np.std(f0_norm)
        if std_f0 > 1e-6:
            f0_norm = (f0_norm - mean_f0) / std_f0

        f0_100 = np.interp(
            np.linspace(0, len(f0_norm) - 1, 100),
            np.arange(len(f0_norm)),
            f0_norm,
        ).tolist()
        return f0_100, f0_raw.tolist(), voiced_ratio

    @classmethod
    def _extract_embedding(cls, y: np.ndarray) -> list:
        cls._load_wav2vec2()
        inputs = cls._wav2vec2_extractor(
            y, sampling_rate=16000, return_tensors="pt", padding=True
        )
        inputs = {k: v.to(cls._get_device()) for k, v in inputs.items()}
        with torch.no_grad():
            out = cls._wav2vec2_model(**inputs)
        return out.last_hidden_state.mean(dim=1).squeeze().cpu().numpy().tolist()

    @classmethod
    def _estimate_confidence(
        cls,
        snr: float,
        voiced_ratio: float,
        rms: float,
        asr_avg_logprob: Optional[float] = None,
        no_speech_prob: Optional[float]  = None,
    ) -> float:
        score  = min(1.0, snr / 20.0)          * 0.30
        score += min(1.0, voiced_ratio / 0.7)   * 0.25
        score += min(1.0, rms / 0.05)           * 0.20
        score += (min(1.0, asr_avg_logprob + 1.0) * 0.15
                  if asr_avg_logprob is not None else 0.075)
        score += ((1.0 - no_speech_prob) * 0.10
                  if no_speech_prob is not None else 0.05)
        return float(np.clip(score, 0.0, 1.0))

    @staticmethod
    def _dtw_sim(f0: list, ref: list) -> float:
        try:
            from dtaidistance import dtw
            dist = float(dtw.distance(
                np.array(f0, dtype=np.float64),
                np.array(ref, dtype=np.float64)
            ))
            return 1.0 / (1.0 + dist / 100.0)
        except Exception:
            return 0.5

    # ── Public API ────────────────────────────────────────────────────────────

    @classmethod
    def analyze(
        cls,
        audio_bytes: bytes,
        sentence_type: str,                     # "question" | "statement"
        question_ref: Optional[list] = None,
        statement_ref: Optional[list] = None,
        snr: float = 15.0,
        asr_avg_logprob: Optional[float] = None,
        no_speech_prob: Optional[float]  = None,
    ) -> dict:
        """
        Main entry point. Returns dict with:
          score, sentence_type, method, confidence, low_confidence,
          f0_user, f0_reference, feedback_vi, [warning]
        """
        import io
        import soundfile as sf

        # Load audio
        y, sr = sf.read(io.BytesIO(audio_bytes))
        if sr != 16000:
            y = librosa.resample(y, orig_sr=sr, target_sr=16000)
        y = y.astype(np.float32)
        rms = float(np.sqrt(np.mean(y ** 2)))

        f0_100, f0_raw, voiced_ratio = cls._extract_f0(y)

        confidence = cls._estimate_confidence(
            snr, voiced_ratio, rms, asr_avg_logprob, no_speech_prob
        )
        low_confidence = confidence < 0.5

        # Default refs from jsut_references.json
        refs = cls._load_refs()
        if question_ref is None:
            question_ref  = refs.get("question", [])
        if statement_ref is None:
            statement_ref = refs.get("statement", [])

        if sentence_type == "question":
            dtw_s       = cls._dtw_sim(f0_100, question_ref) if question_ref else 0.5
            result      = cls._q_evaluator.evaluate(f0_100, f0_raw, dtw_s)
            score       = result["score"]
            feedback_vi = cls._q_evaluator.get_feedback_vi(result)
            sub_scores  = result
            method      = "rule"
            ref_f0      = question_ref

        else:  # statement
            cls._load_mlp()
            device   = cls._get_device()
            emb      = cls._extract_embedding(y)
            acoustic = [
                0.1,          # pause_ratio (placeholder)
                float(rms),   # energy_mean
                1.0,          # duration_ratio (placeholder)
                voiced_ratio,
            ]
            vec = emb + acoustic
            assert len(vec) == INPUT_DIM, f"Input dim mismatch: {len(vec)} != {INPUT_DIM}"
            x = torch.tensor([vec], dtype=torch.float32).to(device)
            with torch.no_grad():
                score = float(cls._mlp_model(x).item())
            feedback_vi = cls._statement_feedback(score, voiced_ratio)
            sub_scores  = {"mlp_score": round(score, 4),
                           "voiced_ratio": round(voiced_ratio, 4)}
            method  = "mlp"
            ref_f0  = statement_ref

        out = {
            "score":          round(score, 4),
            "sentence_type":  sentence_type,
            "method":         method,
            "confidence":     round(confidence, 4),
            "low_confidence": low_confidence,
            "f0_user":        f0_100,
            "f0_reference":   ref_f0,
            "feedback_vi":    feedback_vi,
            **sub_scores,
        }
        if low_confidence:
            out["warning"] = "Kết quả có thể không chính xác (audio chất lượng thấp)"
        return out

    @staticmethod
    def _statement_feedback(score: float, voiced_ratio: float) -> str:
        if score >= 0.75:
            return "Ngữ điệu câu trần thuật nghe tự nhiên ✅"
        if score >= 0.55:
            return "Ngữ điệu khá tốt, thử luyện thêm để tự nhiên hơn"
        if voiced_ratio < 0.4:
            return "Giọng hơi nhỏ hoặc thiếu rõ ràng, thử nói to và rõ hơn"
        return "Ngữ điệu chưa khớp với câu trần thuật tiếng Nhật — thử nghe lại mẫu"
