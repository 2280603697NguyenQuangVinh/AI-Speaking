"""ml_accent_service.py — WS6: Singleton ML inference service (XGBoost + 1D-CNN)."""
from __future__ import annotations

import pickle
from pathlib import Path

import numpy as np

PROJECT_ROOT = Path(__file__).parent.parent.parent  # backend/
MODELS_DIR = PROJECT_ROOT / "data" / "models"
LABEL_MAP = {"heiban": 0, "atamadaka": 1, "nakadaka": 2, "odaka": 3}
INV_LABEL_MAP = {v: k for k, v in LABEL_MAP.items()}
TABULAR_FEATURES = [
    "f0_mean", "f0_std", "f0_slope", "f0_peak_position",
    "mora_count", "drop_position", "f0_range", "initial_direction",
]
N_FRAMES = 100

try:
    import torch
    import torch.nn as nn

    class AccentCNN(nn.Module):
        def __init__(self, n_classes: int = 4) -> None:
            super().__init__()
            self.conv = nn.Sequential(
                nn.Conv1d(1, 32, kernel_size=5, padding=2), nn.ReLU(),
                nn.Conv1d(32, 64, kernel_size=3, padding=1), nn.ReLU(),
                nn.AdaptiveAvgPool1d(16),
            )
            self.fc = nn.Sequential(
                nn.Linear(64 * 16, 128), nn.ReLU(),
                nn.Dropout(0.3),
                nn.Linear(128, n_classes),
            )

        def forward(self, x: torch.Tensor) -> torch.Tensor:
            return self.fc(self.conv(x).view(x.size(0), -1))

    _TORCH_AVAILABLE = True
except ImportError:
    _TORCH_AVAILABLE = False


class MLAccentService:
    _instance: MLAccentService | None = None

    def __init__(self) -> None:
        xgb_path = MODELS_DIR / "accent_xgb_v1.pkl"
        with open(xgb_path, "rb") as f:
            self._xgb = pickle.load(f)

        self._cnn = None
        if _TORCH_AVAILABLE:
            cnn_path = MODELS_DIR / "accent_cnn_v1.pt"
            if cnn_path.exists():
                model = AccentCNN(n_classes=4)
                model.load_state_dict(torch.load(cnn_path, map_location="cpu"))
                model.eval()
                self._cnn = model

    @classmethod
    def get(cls) -> MLAccentService:
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def predict(self, f0_tabular: dict, f0_sequence: np.ndarray) -> tuple[str, float]:
        tab = np.array([[f0_tabular.get(k, 0.0) for k in TABULAR_FEATURES]], dtype=np.float32)
        xgb_probs = self._xgb.predict_proba(tab)[0]

        if self._cnn is not None and _TORCH_AVAILABLE:
            n = len(f0_sequence)
            seq = np.interp(
                np.linspace(0, max(n - 1, 1), N_FRAMES),
                np.arange(n),
                f0_sequence,
            ).astype(np.float32)
            mn, mx = seq.min(), seq.max()
            seq_n = (seq - mn) / (mx - mn + 1e-8)
            t = torch.tensor(seq_n).unsqueeze(0).unsqueeze(0)
            with torch.no_grad():
                cnn_probs = torch.softmax(self._cnn(t), dim=1).numpy()[0]
            ensemble = 0.5 * xgb_probs + 0.5 * cnn_probs
        else:
            ensemble = xgb_probs

        pred_idx = int(np.argmax(ensemble))
        return INV_LABEL_MAP[pred_idx], float(ensemble[pred_idx])

    def build_tabular_features(
        self,
        f0_smooth: np.ndarray,
        mora_count: int,
        drop_position: int,
    ) -> dict:
        f0_filled = np.nan_to_num(f0_smooth, nan=float(np.nanmean(f0_smooth)) if np.any(~np.isnan(f0_smooth)) else 150.0)
        valid = f0_filled[f0_filled > 0]
        if len(valid) == 0:
            valid = np.array([150.0])
        slope = float(np.polyfit(np.arange(len(f0_filled)), f0_filled, 1)[0])
        peak_frame = int(np.argmax(f0_filled))
        return {
            "f0_mean": float(np.mean(valid)),
            "f0_std": float(np.std(valid)),
            "f0_slope": slope,
            "f0_peak_position": peak_frame / max(1, len(f0_filled)) * mora_count,
            "mora_count": float(mora_count),
            "drop_position": float(drop_position),
            "f0_range": float(np.max(valid) - np.min(valid)),
            "initial_direction": float(f0_filled[1] - f0_filled[0]) if len(f0_filled) > 1 else 0.0,
        }
