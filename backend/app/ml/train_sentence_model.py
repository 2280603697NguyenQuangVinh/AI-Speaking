"""
backend/app/ml/train_sentence_model.py — Bước 6D

Train Bi-LSTM model cho sentence-level intonation classification.
Input:  F0 sequence (100 frames) + POS tags per token
Output: intonation_type (statement / question) + sentence score

Architecture:
  Input:   F0 sequence (100 frames, normalized) + pos_feat scalar
  Bi-LSTM: 1 layer, hidden=64
  Linear:  64*2 → 2 (statement / question)

Note: Data ít (~141 samples) — accuracy sẽ thấp (~70%).
      Mục tiêu: pipeline chạy end-to-end không crash.

Usage:
    PYTHONPATH=backend python3 backend/app/ml/train_sentence_model.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

try:
    import torch
    import torch.nn as nn
    from torch.utils.data import DataLoader, TensorDataset
except ImportError:
    print("ERROR: torch not installed")
    sys.exit(1)

BACKEND_ROOT = Path(__file__).resolve().parent.parent.parent
DATA_PATH = BACKEND_ROOT / "data" / "sentence_training_data.json"
MODEL_PATH = BACKEND_ROOT / "data" / "models" / "sentence_bilstm_v1.pt"

N_FRAMES = 100
HIDDEN = 64
EPOCHS = 50
PATIENCE = 10
LR = 1e-3
BATCH = 16
SEED = 42

LABEL_MAP = {"statement": 0, "question": 1}


class SentenceBiLSTM(nn.Module):
    def __init__(self, input_size: int = 2, hidden: int = HIDDEN, n_classes: int = 2) -> None:
        super().__init__()
        self.lstm = nn.LSTM(
            input_size=input_size,
            hidden_size=hidden,
            num_layers=1,
            batch_first=True,
            bidirectional=True,
        )
        self.dropout = nn.Dropout(0.3)
        self.fc = nn.Linear(hidden * 2, n_classes)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        # x: (batch, seq_len, input_size)
        out, _ = self.lstm(x)
        # Use last timestep of both directions
        out = out[:, -1, :]
        out = self.dropout(out)
        return self.fc(out)


def _load_split(samples: list) -> tuple[torch.Tensor, torch.Tensor]:
    """Convert sample dicts → (X, y) tensors."""
    X_list, y_list = [], []
    for s in samples:
        f0 = np.array(s["f0_sequence"], dtype=np.float32)  # (100,)
        if len(f0) != N_FRAMES:
            continue
        # Feature 2: particle ratio from tokens
        tokens = s.get("tokens", [])
        n_particle = sum(1 for t in tokens if t.get("is_particle"))
        particle_ratio = n_particle / max(1, len(tokens))

        # Combine: (N_FRAMES, 2) — f0 + particle_ratio repeated
        pr = np.full(N_FRAMES, particle_ratio, dtype=np.float32)
        x = np.stack([f0, pr], axis=1)  # (100, 2)

        label = LABEL_MAP.get(s.get("intonation_type", "statement"), 0)
        X_list.append(x)
        y_list.append(label)

    X = torch.tensor(np.array(X_list), dtype=torch.float32)
    y = torch.tensor(y_list, dtype=torch.long)
    return X, y


def _accuracy(logits: torch.Tensor, labels: torch.Tensor) -> float:
    preds = logits.argmax(dim=1)
    return (preds == labels).float().mean().item()


def main() -> None:
    torch.manual_seed(SEED)
    np.random.seed(SEED)

    if not DATA_PATH.exists():
        print(f"ERROR: {DATA_PATH} not found. Run prepare_sentence_training_data.py first.")
        sys.exit(1)

    data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    print(f"Data: train={len(data['train'])} val={len(data['val'])} test={len(data['test'])}")

    X_train, y_train = _load_split(data["train"])
    X_val, y_val = _load_split(data["val"])
    X_test, y_test = _load_split(data["test"])

    print(f"Tensors: train={X_train.shape} val={X_val.shape} test={X_test.shape}")
    print(f"Label distribution train: {y_train.bincount().tolist()}")

    train_loader = DataLoader(
        TensorDataset(X_train, y_train), batch_size=BATCH, shuffle=True
    )

    model = SentenceBiLSTM(input_size=2, hidden=HIDDEN, n_classes=2)
    optimizer = torch.optim.Adam(model.parameters(), lr=LR)
    criterion = nn.CrossEntropyLoss()

    best_val_loss = float("inf")
    patience_count = 0
    best_state = None

    for epoch in range(1, EPOCHS + 1):
        # Train
        model.train()
        train_loss = 0.0
        for xb, yb in train_loader:
            optimizer.zero_grad()
            logits = model(xb)
            loss = criterion(logits, yb)
            loss.backward()
            optimizer.step()
            train_loss += loss.item() * len(xb)
        train_loss /= len(X_train)

        # Val
        model.eval()
        with torch.no_grad():
            val_logits = model(X_val)
            val_loss = criterion(val_logits, y_val).item()
            val_acc = _accuracy(val_logits, y_val)

        if epoch % 10 == 0:
            print(f"Epoch {epoch:3d}: train_loss={train_loss:.4f}  val_loss={val_loss:.4f}  val_acc={val_acc:.3f}")

        if val_loss < best_val_loss:
            best_val_loss = val_loss
            patience_count = 0
            best_state = {k: v.clone() for k, v in model.state_dict().items()}
        else:
            patience_count += 1
            if patience_count >= PATIENCE:
                print(f"Early stopping at epoch {epoch}")
                break

    # Restore best model
    if best_state:
        model.load_state_dict(best_state)

    # Test accuracy
    model.eval()
    with torch.no_grad():
        test_logits = model(X_test)
        test_acc = _accuracy(test_logits, y_test)
        preds = test_logits.argmax(dim=1).tolist()
        labels = y_test.tolist()

    print(f"\nTest accuracy: {test_acc:.3f} ({int(test_acc * len(y_test))}/{len(y_test)})")

    # Confusion matrix
    inv_label = {v: k for k, v in LABEL_MAP.items()}
    from collections import Counter
    correct = Counter(inv_label[l] for p, l in zip(preds, labels) if p == l)
    wrong = Counter(f"{inv_label[l]}→{inv_label[p]}" for p, l in zip(preds, labels) if p != l)
    print(f"Correct: {dict(correct)}")
    print(f"Wrong:   {dict(wrong)}")

    # Save model + metadata
    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    torch.save(
        {
            "model_state": model.state_dict(),
            "config": {"input_size": 2, "hidden": HIDDEN, "n_classes": 2},
            "label_map": LABEL_MAP,
            "test_accuracy": test_acc,
            "n_frames": N_FRAMES,
        },
        MODEL_PATH,
    )
    print(f"\nSaved: {MODEL_PATH}")


if __name__ == "__main__":
    main()
