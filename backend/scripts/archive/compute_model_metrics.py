"""
scripts/compute_model_metrics.py — Tính confusion matrix & evaluation report
cho các model đã train, lưu vào model_registry.

Models xử lý:
  1. accent_xgb  — XGBoost classifier (4 class: heiban/nakadaka/atamadaka/odaka)
  2. accent_cnn  — 1D-CNN classifier  (4 class)
  3. sentence_bilstm — Bi-LSTM 2-class (statement/question)

Usage:
    PYTHONPATH=backend python3 backend/scripts/compute_model_metrics.py
"""
from __future__ import annotations

import json
import pickle
import sys
from pathlib import Path
from collections import Counter

import numpy as np

BACKEND_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_ROOT))

LABEL_MAP_WORD = {"heiban": 0, "nakadaka": 1, "atamadaka": 2, "odaka": 3}
INV_LABEL_WORD = {v: k for k, v in LABEL_MAP_WORD.items()}
LABEL_NAMES_WORD = ["heiban", "nakadaka", "atamadaka", "odaka"]

LABEL_MAP_SENT = {"statement": 0, "question": 1}
INV_LABEL_SENT = {v: k for k, v in LABEL_MAP_SENT.items()}
LABEL_NAMES_SENT = ["statement", "question"]

SEED = 42


# ---------------------------------------------------------------------------
# Word model data
# ---------------------------------------------------------------------------

def load_word_data():
    from app.core.db import get_session
    from app.models.db_models import TrainingDataPool
    rng = np.random.default_rng(SEED)

    with get_session() as db:
        rows = db.query(TrainingDataPool).filter(TrainingDataPool.is_synthetic == True).all()
        X, y = [], []
        for r in rows:
            feat = r.f0_features_json or {}
            label = LABEL_MAP_WORD.get(r.pseudo_label)
            if label is None:
                continue
            try:
                x = [
                    feat.get("f0_mean", 0.0),
                    feat.get("f0_std", 0.0),
                    feat.get("f0_slope", 0.0),
                    feat.get("f0_peak_position", 0.0),
                    feat.get("mora_count", 0),
                    feat.get("drop_position", 0),
                    feat.get("f0_range", 0.0),
                    feat.get("initial_direction", 0.0),
                ]
                X.append(x)
                y.append(label)
            except Exception:
                continue

    X = np.array(X, dtype=np.float32)
    y = np.array(y, dtype=np.int32)

    # Same 80/20 split as training — native persona is label 2 (persona index matters not here;
    # use fixed seed split to approximate held-out test set)
    idx = np.arange(len(X))
    rng.shuffle(idx)
    split = int(0.8 * len(idx))
    return X[idx[:split]], y[idx[:split]], X[idx[split:]], y[idx[split:]]


def load_cnn_data():
    from app.core.db import get_session
    from app.models.db_models import TrainingDataPool
    import torch
    rng = np.random.default_rng(SEED)

    with get_session() as db:
        rows = db.query(TrainingDataPool).filter(TrainingDataPool.is_synthetic == True).all()
        X, y = [], []
        for r in rows:
            seq = r.f0_sequence_json
            label = LABEL_MAP_WORD.get(r.pseudo_label)
            if label is None or not seq or len(seq) != 100:
                continue
            X.append(seq)
            y.append(label)

    X = np.array(X, dtype=np.float32)[:, np.newaxis, :]  # (N, 1, 100)
    y = np.array(y, dtype=np.int64)

    idx = np.arange(len(X))
    rng.shuffle(idx)
    split = int(0.8 * len(idx))
    X_t = torch.tensor(X[idx[split:]])
    y_t = torch.tensor(y[idx[split:]])
    return X_t, y_t


# ---------------------------------------------------------------------------
# Metrics helpers
# ---------------------------------------------------------------------------

def compute_confusion_matrix(y_true, y_pred, n_classes):
    cm = np.zeros((n_classes, n_classes), dtype=int)
    for t, p in zip(y_true, y_pred):
        cm[t][p] += 1
    return cm


def compute_per_class_metrics(cm, label_names):
    report = {}
    n = cm.shape[0]
    for i, name in enumerate(label_names):
        tp = cm[i, i]
        fp = cm[:, i].sum() - tp
        fn = cm[i, :].sum() - tp
        precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0.0
        support = int(cm[i, :].sum())
        report[name] = {
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1-score": round(f1, 4),
            "support": support,
        }
    acc = int(np.diag(cm).sum()) / int(cm.sum())
    report["accuracy"] = round(acc, 4)
    return report


def save_to_registry(model_type, confusion_matrix_dict, eval_report, accuracy, db):
    from app.models.db_models import ModelRegistry
    from sqlalchemy import text

    row = (
        db.query(ModelRegistry)
        .filter(
            ModelRegistry.model_type == model_type,
            ModelRegistry.is_active == True,
        )
        .first()
    )
    if row is None:
        row = db.query(ModelRegistry).filter(ModelRegistry.model_type == model_type).first()
    if row is None:
        print(f"  [WARN] {model_type} not found in model_registry — skip")
        return

    row.confusion_matrix = confusion_matrix_dict
    row.evaluation_report = eval_report
    row.accuracy = accuracy
    db.commit()
    print(f"  Saved confusion_matrix + evaluation_report → model_registry ({model_type})")


# ---------------------------------------------------------------------------
# XGBoost
# ---------------------------------------------------------------------------

def evaluate_xgb():
    print("\n=== XGBoost (accent_xgb) ===")
    pkl_path = BACKEND_ROOT / "data" / "models" / "accent_xgb_v1.pkl"
    if not pkl_path.exists():
        print(f"  [SKIP] {pkl_path} not found")
        return

    try:
        import xgboost  # noqa
    except ImportError:
        print("  [SKIP] xgboost not installed")
        return

    model = pickle.load(open(pkl_path, "rb"))
    X_train, y_train, X_test, y_test = load_word_data()
    print(f"  Test set: {len(X_test)} samples")

    y_pred = model.predict(X_test)
    acc = float((y_pred == y_test).mean())
    print(f"  Accuracy: {acc:.4f}")

    cm = compute_confusion_matrix(y_test, y_pred, 4)
    print("  Confusion matrix:")
    for i, row in enumerate(cm):
        print(f"    {LABEL_NAMES_WORD[i]:12s}: {row.tolist()}")

    cm_dict = {"matrix": cm.tolist(), "labels": LABEL_NAMES_WORD}
    report = compute_per_class_metrics(cm, LABEL_NAMES_WORD)

    from app.core.db import get_session
    with get_session() as db:
        save_to_registry("accent_xgb", cm_dict, report, acc, db)

    return acc, cm_dict, report


# ---------------------------------------------------------------------------
# CNN
# ---------------------------------------------------------------------------

def evaluate_cnn():
    print("\n=== 1D-CNN (accent_cnn) ===")
    pt_path = BACKEND_ROOT / "data" / "models" / "accent_cnn_v1.pt"
    if not pt_path.exists():
        print(f"  [SKIP] {pt_path} not found")
        return

    try:
        import torch
        import torch.nn as nn
    except ImportError:
        print("  [SKIP] torch not installed")
        return

    class AccentCNN(nn.Module):
        def __init__(self):
            super().__init__()
            self.conv = nn.Sequential(
                nn.Conv1d(1, 32, kernel_size=5, padding=2), nn.ReLU(),
                nn.Conv1d(32, 64, kernel_size=3, padding=1), nn.ReLU(),
                nn.AdaptiveAvgPool1d(16),
            )
            self.fc = nn.Sequential(
                nn.Linear(64 * 16, 128), nn.ReLU(),
                nn.Dropout(0.3),
                nn.Linear(128, 4),
            )
        def forward(self, x):
            return self.fc(self.conv(x).view(x.size(0), -1))

    ckpt = torch.load(pt_path, map_location="cpu", weights_only=False)
    model = AccentCNN()
    if isinstance(ckpt, dict) and "model_state" in ckpt:
        model.load_state_dict(ckpt["model_state"])
    else:
        model.load_state_dict(ckpt)
    model.eval()

    X_test, y_test = load_cnn_data()
    print(f"  Test set: {len(X_test)} samples")

    with torch.no_grad():
        logits = model(X_test)
        y_pred = logits.argmax(dim=1).numpy()
    y_true = y_test.numpy()

    acc = float((y_pred == y_true).mean())
    print(f"  Accuracy: {acc:.4f}")

    cm = compute_confusion_matrix(y_true, y_pred, 4)
    print("  Confusion matrix:")
    for i, row in enumerate(cm):
        print(f"    {LABEL_NAMES_WORD[i]:12s}: {row.tolist()}")

    cm_dict = {"matrix": cm.tolist(), "labels": LABEL_NAMES_WORD}
    report = compute_per_class_metrics(cm, LABEL_NAMES_WORD)

    from app.core.db import get_session
    with get_session() as db:
        save_to_registry("accent_cnn", cm_dict, report, acc, db)

    return acc, cm_dict, report


# ---------------------------------------------------------------------------
# Sentence BiLSTM
# ---------------------------------------------------------------------------

def evaluate_bilstm():
    print("\n=== Bi-LSTM (sentence_bilstm) ===")
    # Try v2 first, fallback v1
    for ver in ["v2", "v1"]:
        pt_path = BACKEND_ROOT / "data" / "models" / f"sentence_bilstm_{ver}.pt"
        if pt_path.exists():
            break
    else:
        print("  [SKIP] no sentence_bilstm model found")
        return

    print(f"  Using: {pt_path.name}")

    try:
        import torch
        import torch.nn as nn
    except ImportError:
        print("  [SKIP] torch not installed")
        return

    data_path = BACKEND_ROOT / "data" / "sentence_training_data_v2.json"
    if not data_path.exists():
        data_path = BACKEND_ROOT / "data" / "sentence_training_data.json"
    if not data_path.exists():
        print(f"  [SKIP] training data not found")
        return

    data = json.loads(data_path.read_text(encoding="utf-8"))
    test_samples = data.get("test", [])
    if not test_samples:
        print("  [SKIP] no test samples")
        return

    # Build tensors
    N_FRAMES = 100
    X_list, y_list = [], []
    for s in test_samples:
        f0 = np.array(s["f0_sequence"], dtype=np.float32)
        if len(f0) != N_FRAMES:
            continue
        tokens = s.get("tokens", [])
        n_particle = sum(1 for t in tokens if t.get("is_particle"))
        pr = np.full(N_FRAMES, n_particle / max(1, len(tokens)), dtype=np.float32)
        x = np.stack([f0, pr], axis=1)
        label = LABEL_MAP_SENT.get(s.get("intonation_type", "statement"), 0)
        X_list.append(x)
        y_list.append(label)

    if not X_list:
        print("  [SKIP] no valid test samples after filtering")
        return

    X_test = torch.tensor(np.array(X_list), dtype=torch.float32)
    y_test = torch.tensor(y_list, dtype=torch.long)

    # Load model — try app.ml.train_sentence_model.SentenceBiLSTM
    sys.path.insert(0, str(BACKEND_ROOT))
    from app.ml.train_sentence_model import SentenceBiLSTM

    ckpt = torch.load(pt_path, map_location="cpu", weights_only=False)
    cfg = ckpt.get("config", {"input_size": 2, "hidden": 64, "n_classes": 2})
    model = SentenceBiLSTM(
        input_size=cfg["input_size"],
        hidden=cfg["hidden"],
        n_classes=cfg["n_classes"],
    )
    model.load_state_dict(ckpt["model_state"])
    model.eval()

    print(f"  Test set: {len(X_test)} samples")
    print(f"  Label distribution: {Counter(y_list)}")

    with torch.no_grad():
        logits = model(X_test)
        y_pred = logits.argmax(dim=1).numpy()
    y_true = y_test.numpy()

    acc = float((y_pred == y_true).mean())
    print(f"  Accuracy: {acc:.4f}")

    cm = compute_confusion_matrix(y_true, y_pred, 2)
    print("  Confusion matrix:")
    for i, row in enumerate(cm):
        print(f"    {LABEL_NAMES_SENT[i]:12s}: {row.tolist()}")

    cm_dict = {"matrix": cm.tolist(), "labels": LABEL_NAMES_SENT}
    report = compute_per_class_metrics(cm, LABEL_NAMES_SENT)

    from app.core.db import get_session
    with get_session() as db:
        save_to_registry("sentence_bilstm", cm_dict, report, acc, db)

    return acc, cm_dict, report


# ---------------------------------------------------------------------------
# Sentence stats from acoustic_labels.json
# ---------------------------------------------------------------------------

def print_acoustic_stats():
    labels_path = BACKEND_ROOT / "data" / "acoustic_labels.json"
    if not labels_path.exists():
        print("\n[SKIP] acoustic_labels.json not found")
        return

    data = json.loads(labels_path.read_text(encoding="utf-8"))
    dist = Counter(r["new_label"] for r in data)
    old_dist = Counter(r["old_label"] for r in data)

    print(f"\n=== Acoustic label stats (148 audio) ===")
    print(f"  correct_question  : {dist['correct_question']:3d} ({dist['correct_question']/len(data)*100:.1f}%)")
    print(f"  correct_statement : {dist['correct_statement']:3d} ({dist['correct_statement']/len(data)*100:.1f}%)")
    print(f"  flat_error        : {dist['flat_error']:3d} ({dist['flat_error']/len(data)*100:.1f}%)")
    print(f"  insufficient_f0   : {dist['insufficient_f0']:3d} ({dist['insufficient_f0']/len(data)*100:.1f}%) [skip]")
    usable = dist['correct_question'] + dist['correct_statement'] + dist['flat_error']
    print(f"  Usable: {usable}/{len(data)}")

    noise_q_flat = [r for r in data if r["old_label"] == "question" and r["new_label"] == "flat_error"]
    noise_s_flat = [r for r in data if r["old_label"] == "statement" and r["new_label"] == "flat_error"]
    print(f"  Label noise — old=question → flat_error  : {len(noise_q_flat)}")
    print(f"  Label noise — old=statement → flat_error : {len(noise_s_flat)}")


if __name__ == "__main__":
    print("=== compute_model_metrics.py ===\n")

    xgb_result = evaluate_xgb()
    cnn_result = evaluate_cnn()
    bilstm_result = evaluate_bilstm()
    print_acoustic_stats()

    print("\n" + "=" * 60)
    print("SUMMARY:")
    if xgb_result:
        print(f"  XGBoost accuracy  : {xgb_result[0]:.4f} ({xgb_result[0]*100:.1f}%)")
    if cnn_result:
        print(f"  CNN accuracy      : {cnn_result[0]:.4f} ({cnn_result[0]*100:.1f}%)")
    if bilstm_result:
        print(f"  BiLSTM accuracy   : {bilstm_result[0]:.4f} ({bilstm_result[0]*100:.1f}%)")
    print("\nDone. Confusion matrices saved to model_registry.")
