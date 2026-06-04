"""
train_ml_models.py — WS6

Train XGBoost + 1D-CNN trên synthetic data từ training_data_pool.
Ghi kết quả vào model_registry.

Chạy:
  PYTHONPATH=backend python3 scripts/train_ml_models.py
"""
from __future__ import annotations

import pickle
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

import numpy as np
import torch
import torch.nn as nn
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score
from xgboost import XGBClassifier

from app.core.db import get_session
from app.models.db_models import ModelRegistry, TrainingDataPool

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

LABEL_MAP = {"heiban": 0, "atamadaka": 1, "nakadaka": 2, "odaka": 3}
INV_LABEL_MAP = {v: k for k, v in LABEL_MAP.items()}
TABULAR_FEATURES = [
    "f0_mean", "f0_std", "f0_slope", "f0_peak_position",
    "mora_count", "drop_position", "f0_range", "initial_direction",
]
N_FRAMES = 100
MODELS_DIR = ROOT / "backend" / "data" / "models"
MODELS_DIR.mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------------------
# 1D-CNN architecture
# ---------------------------------------------------------------------------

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


# ---------------------------------------------------------------------------
# Data loading
# ---------------------------------------------------------------------------

def _load_data(db) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    rows = db.query(TrainingDataPool).filter(
        TrainingDataPool.is_synthetic == True  # noqa: E712
    ).all()
    if not rows:
        raise RuntimeError("No synthetic data in training_data_pool. Run generate_synthetic_data.py first.")

    X_tab, X_seq, y = [], [], []
    for row in rows:
        feats = row.f0_features_json
        tab = [feats.get(k, 0.0) for k in TABULAR_FEATURES]
        seq = row.f0_sequence_json[:N_FRAMES]
        label = LABEL_MAP.get(row.pseudo_label)
        if label is None:
            continue
        X_tab.append(tab)
        X_seq.append(seq)
        y.append(label)

    return (
        np.array(X_tab, dtype=np.float32),
        np.array(X_seq, dtype=np.float32),
        np.array(y, dtype=np.int64),
        np.array(y, dtype=np.int64),  # same y for both
    )


# ---------------------------------------------------------------------------
# Train XGBoost
# ---------------------------------------------------------------------------

def train_xgboost(
    X_tab: np.ndarray,
    y: np.ndarray,
    db,
) -> float:
    X_train, X_test, y_train, y_test = train_test_split(
        X_tab, y, test_size=0.20, random_state=42, stratify=y
    )

    model = XGBClassifier(
        n_estimators=200,
        max_depth=6,
        learning_rate=0.05,
        n_jobs=-1,
        random_state=42,
        eval_metric="mlogloss",
        verbosity=0,
    )
    model.fit(
        X_train, y_train,
        eval_set=[(X_test, y_test)],
        verbose=False,
    )

    acc = float(accuracy_score(y_test, model.predict(X_test)))
    print(f"  XGBoost held-out accuracy: {acc:.4f}")

    model_path = MODELS_DIR / "accent_xgb_v1.pkl"
    with open(model_path, "wb") as f:
        pickle.dump(model, f)
    print(f"  Saved → {model_path}")

    _register_model(db, "accent_xgb", "v1", acc, len(X_train), str(model_path))
    _mark_used(db)
    return acc


# ---------------------------------------------------------------------------
# Train 1D-CNN
# ---------------------------------------------------------------------------

def train_cnn(
    X_seq: np.ndarray,
    y: np.ndarray,
    db,
) -> float:
    X_train, X_test, y_train, y_test = train_test_split(
        X_seq, y, test_size=0.20, random_state=42, stratify=y
    )

    # Normalise sequences per-sample to [0,1]
    X_train_min = X_train.min(axis=1, keepdims=True)
    X_train_max = X_train.max(axis=1, keepdims=True)
    X_train_n = (X_train - X_train_min) / (X_train_max - X_train_min + 1e-8)
    X_test_min = X_test.min(axis=1, keepdims=True)
    X_test_max = X_test.max(axis=1, keepdims=True)
    X_test_n = (X_test - X_test_min) / (X_test_max - X_test_min + 1e-8)

    # Tensors: (batch, channels=1, length=100)
    Xt = torch.tensor(X_train_n, dtype=torch.float32).unsqueeze(1)
    Xv = torch.tensor(X_test_n,  dtype=torch.float32).unsqueeze(1)
    yt = torch.tensor(y_train,   dtype=torch.long)
    yv = torch.tensor(y_test,    dtype=torch.long)

    loader = torch.utils.data.DataLoader(
        torch.utils.data.TensorDataset(Xt, yt), batch_size=128, shuffle=True
    )

    model = AccentCNN(n_classes=4)
    optimizer = torch.optim.Adam(model.parameters(), lr=1e-3)
    criterion = nn.CrossEntropyLoss()

    model.train()
    for epoch in range(30):
        total_loss = 0.0
        for xb, yb in loader:
            optimizer.zero_grad()
            loss = criterion(model(xb), yb)
            loss.backward()
            optimizer.step()
            total_loss += loss.item()
        if (epoch + 1) % 10 == 0:
            print(f"    epoch {epoch+1:2d}/30  loss={total_loss/len(loader):.4f}")

    model.eval()
    with torch.no_grad():
        preds = model(Xv).argmax(dim=1).numpy()
    acc = float(accuracy_score(y_test, preds))
    print(f"  CNN held-out accuracy: {acc:.4f}")

    model_path = MODELS_DIR / "accent_cnn_v1.pt"
    torch.save(model.state_dict(), model_path)
    print(f"  Saved → {model_path}")

    _register_model(db, "accent_cnn", "v1", acc, len(X_train), str(model_path))
    return acc


# ---------------------------------------------------------------------------
# Model registry helpers
# ---------------------------------------------------------------------------

def _register_model(
    db,
    model_type: str,
    version: str,
    accuracy: float,
    training_samples: int,
    model_path: str,
) -> None:
    from datetime import datetime, timezone
    existing = (
        db.query(ModelRegistry)
        .filter(ModelRegistry.model_type == model_type, ModelRegistry.version == version)
        .first()
    )
    if existing:
        existing.accuracy = accuracy
        existing.training_samples = training_samples
        existing.model_path = model_path
        existing.is_active = True
        existing.deployed_at = datetime.now(timezone.utc)
    else:
        db.add(ModelRegistry(
            id=uuid.uuid4(),
            model_type=model_type,
            version=version,
            accuracy=accuracy,
            training_samples=training_samples,
            model_path=model_path,
            is_active=True,
            deployed_at=datetime.now(timezone.utc),
        ))
    db.commit()


def _mark_used(db) -> None:
    db.query(TrainingDataPool).filter(
        TrainingDataPool.is_synthetic == True,  # noqa: E712
        TrainingDataPool.is_used_in_training == False,  # noqa: E712
    ).update({"is_used_in_training": True})
    db.commit()


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    print("Loading data from training_data_pool...")
    with get_session() as db:
        X_tab, X_seq, y, _ = _load_data(db)
        print(f"  {len(y)} samples loaded — label distribution: "
              + ", ".join(f"{k}={int((y==v).sum())}" for k, v in LABEL_MAP.items()))

        print("\n[1/2] Training XGBoost...")
        xgb_acc = train_xgboost(X_tab, y, db)

        print("\n[2/2] Training 1D-CNN...")
        cnn_acc = train_cnn(X_seq, y, db)

    print(f"\nDone. XGBoost={xgb_acc:.4f}  CNN={cnn_acc:.4f}")
    print("Models registered in model_registry with is_active=True.")


if __name__ == "__main__":
    main()
