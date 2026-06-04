"""
scripts/train_sentence_model_v2.py — Retrain Bi-LSTM với data thật

Dùng sentence_training_data_v2.json (128 real pairs + 20 native).
Cùng architecture SentenceBiLSTM, nhưng:
  epochs=100, early_stopping patience=15, dropout=0.3
Lưu: backend/data/models/sentence_bilstm_v2.pt
Cập nhật model_registry: v2 active, v1 inactive.

Usage:
    PYTHONPATH=backend python3 backend/scripts/train_sentence_model_v2.py
"""
from __future__ import annotations

import json
import sys
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

try:
    import torch
    import torch.nn as nn
    from torch.utils.data import DataLoader, TensorDataset
except ImportError:
    print("ERROR: torch not installed. Run: pip install torch --index-url https://download.pytorch.org/whl/cpu")
    sys.exit(1)

try:
    from app.core.db import get_session
    from app.models.db_models import ModelRegistry
    from app.ml.train_sentence_model import SentenceBiLSTM
except ImportError:
    print("ERROR: Run with PYTHONPATH=backend")
    sys.exit(1)

BACKEND_ROOT = Path(__file__).resolve().parent.parent
DATA_V2      = BACKEND_ROOT / "data" / "sentence_training_data_v2.json"
DATA_V1      = BACKEND_ROOT / "data" / "sentence_training_data.json"
MODEL_V1     = BACKEND_ROOT / "data" / "models" / "sentence_bilstm_v1.pt"
MODEL_V2     = BACKEND_ROOT / "data" / "models" / "sentence_bilstm_v2.pt"

N_FRAMES  = 100
HIDDEN    = 64
EPOCHS    = 100
PATIENCE  = 15
LR        = 1e-3
BATCH     = 16
DROPOUT   = 0.3
SEED      = 42

LABEL_MAP = {"statement": 0, "question": 1}
INV_LABEL = {0: "statement", 1: "question"}


# ---------------------------------------------------------------------------
# Data loading
# ---------------------------------------------------------------------------

def _load_split(samples: list) -> tuple[torch.Tensor, torch.Tensor]:
    X_list, y_list = [], []
    for s in samples:
        f0 = np.array(s["f0_sequence"], dtype=np.float32)
        if len(f0) != N_FRAMES:
            continue
        tokens = s.get("tokens", [])
        n_particle = sum(1 for t in tokens if t.get("is_particle"))
        particle_ratio = n_particle / max(1, len(tokens))
        pr = np.full(N_FRAMES, particle_ratio, dtype=np.float32)
        x = np.stack([f0, pr], axis=1)  # (100, 2)
        label = LABEL_MAP.get(s.get("intonation_type", "statement"), 0)
        X_list.append(x)
        y_list.append(label)

    if not X_list:
        return torch.zeros((0, N_FRAMES, 2)), torch.zeros(0, dtype=torch.long)

    X = torch.tensor(np.array(X_list), dtype=torch.float32)
    y = torch.tensor(y_list,           dtype=torch.long)
    return X, y


def _accuracy(logits: torch.Tensor, labels: torch.Tensor) -> float:
    return (logits.argmax(dim=1) == labels).float().mean().item()


# ---------------------------------------------------------------------------
# v1 accuracy (baseline)
# ---------------------------------------------------------------------------

def _eval_v1_accuracy() -> float | None:
    if not MODEL_V1.exists() or not DATA_V1.exists():
        return None
    try:
        ckpt = torch.load(MODEL_V1, map_location="cpu", weights_only=False)
        return float(ckpt.get("test_accuracy", 0.0))
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Class weights for imbalanced labels
# ---------------------------------------------------------------------------

def _class_weights(labels: torch.Tensor) -> torch.Tensor:
    counts = torch.bincount(labels, minlength=2).float()
    counts = torch.clamp(counts, min=1.0)
    weights = counts.sum() / (len(counts) * counts)
    return weights


# ---------------------------------------------------------------------------
# Train
# ---------------------------------------------------------------------------

def train() -> None:
    torch.manual_seed(SEED)
    np.random.seed(SEED)

    if not DATA_V2.exists():
        print(f"ERROR: {DATA_V2} not found.")
        print("  Run: PYTHONPATH=backend python3 backend/scripts/prepare_sentence_training_data.py --v2")
        sys.exit(1)

    data = json.loads(DATA_V2.read_text(encoding="utf-8"))
    meta = data.get("meta", {})
    print("=== train_sentence_model_v2.py ===")
    print(f"Data v2: train={meta.get('train')} val={meta.get('val')} test={meta.get('test')}")
    print(f"Labels:  statement={meta.get('statement_count')} question={meta.get('question_count')}")

    v1_acc = _eval_v1_accuracy()
    if v1_acc is not None:
        print(f"Baseline v1 accuracy: {v1_acc:.3f} ({v1_acc*100:.1f}%)")

    X_train, y_train = _load_split(data["train"])
    X_val,   y_val   = _load_split(data["val"])
    X_test,  y_test  = _load_split(data["test"])

    print(f"\nTensors: train={X_train.shape} val={X_val.shape} test={X_test.shape}")
    print(f"Label dist train: {y_train.bincount().tolist()}")

    if len(X_train) == 0:
        print("ERROR: Không có sample nào load được.")
        sys.exit(1)

    # Class weights để handle imbalance
    cw = _class_weights(y_train)
    print(f"Class weights: statement={cw[0]:.3f} question={cw[1]:.3f}")

    train_loader = DataLoader(
        TensorDataset(X_train, y_train),
        batch_size=BATCH,
        shuffle=True,
    )

    model = SentenceBiLSTM(input_size=2, hidden=HIDDEN, n_classes=2)
    # Override dropout nếu model hỗ trợ
    for module in model.modules():
        if isinstance(module, nn.Dropout):
            module.p = DROPOUT

    optimizer = torch.optim.Adam(model.parameters(), lr=LR)
    criterion = nn.CrossEntropyLoss(weight=cw)

    best_val_loss  = float("inf")
    patience_count = 0
    best_state     = None

    print("\n--- Training ---")
    for epoch in range(1, EPOCHS + 1):
        model.train()
        train_loss = 0.0
        for xb, yb in train_loader:
            optimizer.zero_grad()
            logits = model(xb)
            loss   = criterion(logits, yb)
            loss.backward()
            optimizer.step()
            train_loss += loss.item() * len(xb)
        train_loss /= max(1, len(X_train))

        model.eval()
        with torch.no_grad():
            val_logits = model(X_val)
            val_loss   = criterion(val_logits, y_val).item()
            val_acc    = _accuracy(val_logits, y_val)

        if epoch % 10 == 0 or epoch <= 5:
            print(f"Epoch {epoch:3d}: train_loss={train_loss:.4f}  val_loss={val_loss:.4f}  val_acc={val_acc:.3f}")

        if val_loss < best_val_loss:
            best_val_loss  = val_loss
            patience_count = 0
            best_state     = {k: v.clone() for k, v in model.state_dict().items()}
        else:
            patience_count += 1
            if patience_count >= PATIENCE:
                print(f"Early stopping tại epoch {epoch} (patience={PATIENCE})")
                break

    if best_state:
        model.load_state_dict(best_state)

    # --- Test evaluation ---
    model.eval()
    with torch.no_grad():
        test_logits = model(X_test)
        test_acc    = _accuracy(test_logits, y_test)
        preds       = test_logits.argmax(dim=1).tolist()
        labels      = y_test.tolist()

    correct = Counter(INV_LABEL[l] for p, l in zip(preds, labels) if p == l)
    wrong   = Counter(f"{INV_LABEL[l]}→{INV_LABEL[p]}" for p, l in zip(preds, labels) if p != l)

    print(f"\n--- Test Results ---")
    print(f"Test accuracy v2: {test_acc:.3f} ({int(test_acc*len(y_test))}/{len(y_test)})")
    if v1_acc is not None:
        delta = (test_acc - v1_acc) * 100
        sign  = "+" if delta >= 0 else ""
        print(f"vs v1 ({v1_acc*100:.1f}%): {sign}{delta:.1f}%")
    print(f"Correct: {dict(correct)}")
    print(f"Wrong:   {dict(wrong)}")

    # Confusion matrix
    print("\nConfusion matrix (rows=actual, cols=pred):")
    print(f"{'':12s}  pred_stmt  pred_ques")
    for act_lbl in ["statement", "question"]:
        act_id = LABEL_MAP[act_lbl]
        actual_mask  = [l == act_id for l in labels]
        tp_stmt = sum(1 for p, m in zip(preds, actual_mask) if m and p == 0)
        tp_ques = sum(1 for p, m in zip(preds, actual_mask) if m and p == 1)
        print(f"  {act_lbl:10s}  {tp_stmt:9d}  {tp_ques:9d}")

    # --- Save model ---
    MODEL_V2.parent.mkdir(parents=True, exist_ok=True)
    torch.save(
        {
            "model_state":   model.state_dict(),
            "config":        {"input_size": 2, "hidden": HIDDEN, "n_classes": 2},
            "label_map":     LABEL_MAP,
            "test_accuracy": test_acc,
            "n_frames":      N_FRAMES,
            "training_samples": meta.get("total", 0),
        },
        MODEL_V2,
    )
    print(f"\nSaved model: {MODEL_V2}")

    # --- Update model_registry ---
    _update_registry(test_acc, meta.get("total", 0))


def _update_registry(accuracy: float, n_samples: int) -> None:
    print("\n--- Cập nhật model_registry ---")
    with get_session() as db:
        # Deactivate v1
        old_rows = (
            db.query(ModelRegistry)
            .filter(
                ModelRegistry.model_type == "sentence_bilstm",
                ModelRegistry.is_active == True,
            )
            .all()
        )
        for row in old_rows:
            row.is_active = False
            print(f"  Deactivated: sentence_bilstm {row.version}")

        # Insert v2
        new_row = ModelRegistry(
            id               = uuid.uuid4(),
            model_type       = "sentence_bilstm",
            version          = "v2",
            accuracy         = accuracy,
            training_samples = n_samples,
            model_path       = "data/models/sentence_bilstm_v2.pt",
            is_active        = True,
            deployed_at      = datetime.now(timezone.utc),
        )
        db.add(new_row)
        db.commit()
        print(f"  Inserted: sentence_bilstm v2  accuracy={accuracy:.3f}  samples={n_samples}")
        print("  model_registry updated.")


if __name__ == "__main__":
    train()
