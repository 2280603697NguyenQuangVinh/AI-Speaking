"""
scripts/train_xgb_v2.py — Retrain XGBoost accent classifier (v2)

Fixes so với v1:
  - Train bằng XGBoost 3.2.0 (không pickle cross-version)
  - Stratified 5-fold CV
  - sample_weight balanced per class
  - Lưu .json (native XGBoost) thay vì .pkl
  - Cập nhật model_registry (v2 active, v1 inactive)

Usage:
    PYTHONPATH=backend python3 backend/scripts/train_xgb_v2.py
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
from sklearn.model_selection import StratifiedKFold
from sklearn.utils.class_weight import compute_sample_weight
from sklearn.metrics import accuracy_score, confusion_matrix, classification_report

BACKEND_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_ROOT))

LABEL_MAP  = {"heiban": 0, "nakadaka": 1, "atamadaka": 2, "odaka": 3}
LABEL_NAMES = ["heiban", "nakadaka", "atamadaka", "odaka"]
FEATURE_ORDER = [
    "f0_mean", "f0_std", "f0_slope", "f0_peak_position",
    "mora_count", "drop_position", "f0_range", "initial_direction",
]
SEED = 42
MODEL_OUT = BACKEND_ROOT / "data" / "models" / "accent_xgb_v2.json"


def load_data():
    from app.core.db import get_session
    from app.models.db_models import TrainingDataPool

    with get_session() as db:
        rows = db.query(TrainingDataPool).filter(
            TrainingDataPool.is_synthetic == True
        ).all()

    X, y = [], []
    for r in rows:
        feat = r.f0_features_json or {}
        label = LABEL_MAP.get(r.pseudo_label)
        if label is None:
            continue
        try:
            x = [float(feat.get(k, 0.0)) for k in FEATURE_ORDER]
            X.append(x)
            y.append(label)
        except Exception:
            continue

    return np.array(X, dtype=np.float32), np.array(y, dtype=np.int32)


def compute_confusion_metrics(y_true, y_pred):
    cm = confusion_matrix(y_true, y_pred, labels=list(range(4)))
    report = classification_report(
        y_true, y_pred,
        target_names=LABEL_NAMES,
        output_dict=True,
        zero_division=0,
    )
    return cm, report


def main():
    import xgboost as xgb
    print(f"XGBoost version: {xgb.__version__}\n")

    X, y = load_data()
    dist = Counter(y.tolist())
    print(f"Data: {len(X)} samples")
    print(f"Distribution: { {LABEL_NAMES[k]: v for k, v in dist.items()} }\n")

    # ---- Stratified 5-fold CV ----
    skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=SEED)
    fold_accs = []

    print("=== 5-Fold Stratified CV ===")
    for fold, (train_idx, val_idx) in enumerate(skf.split(X, y), 1):
        X_tr, X_val = X[train_idx], X[val_idx]
        y_tr, y_val = y[train_idx], y[val_idx]

        # Balanced sample weights
        sw = compute_sample_weight("balanced", y_tr)

        clf = xgb.XGBClassifier(
            n_estimators=300,
            max_depth=6,
            learning_rate=0.05,
            subsample=0.8,
            colsample_bytree=0.8,
            n_jobs=-1,
            random_state=SEED,
            eval_metric="mlogloss",
            verbosity=0,
        )
        clf.fit(X_tr, y_tr, sample_weight=sw,
                eval_set=[(X_val, y_val)], verbose=False)

        val_pred = clf.predict(X_val)
        acc = accuracy_score(y_val, val_pred)
        fold_accs.append(acc)
        print(f"  Fold {fold}: val_acc={acc:.4f}")

    cv_mean = float(np.mean(fold_accs))
    cv_std  = float(np.std(fold_accs))
    print(f"\nCV: {cv_mean:.4f} ± {cv_std:.4f}\n")

    # ---- Final train on 80%, test on 20% (fixed seed) ----
    rng = np.random.default_rng(SEED)
    idx = np.arange(len(X))
    rng.shuffle(idx)
    split = int(0.8 * len(idx))
    X_train, X_test = X[idx[:split]], X[idx[split:]]
    y_train, y_test = y[idx[:split]], y[idx[split:]]

    sw_train = compute_sample_weight("balanced", y_train)

    final_model = xgb.XGBClassifier(
        n_estimators=300,
        max_depth=6,
        learning_rate=0.05,
        subsample=0.8,
        colsample_bytree=0.8,
        n_jobs=-1,
        random_state=SEED,
        eval_metric="mlogloss",
        verbosity=0,
    )
    final_model.fit(
        X_train, y_train,
        sample_weight=sw_train,
        eval_set=[(X_test, y_test)],
        verbose=False,
    )

    y_pred = final_model.predict(X_test)
    test_acc = accuracy_score(y_test, y_pred)
    cm, report = compute_confusion_metrics(y_test, y_pred)

    print("=== Held-out Test Set (20%) ===")
    print(f"Accuracy: {test_acc:.4f} ({test_acc*100:.1f}%)\n")
    print("Confusion matrix (rows=Actual, cols=Predicted):")
    header = f"{'':13s}" + "".join(f"{n:13s}" for n in LABEL_NAMES)
    print(f"  {header}")
    for i, row in enumerate(cm):
        print(f"  {LABEL_NAMES[i]:13s}" + "".join(f"{v:13d}" for v in row))

    print("\nPer-class:")
    for cls in LABEL_NAMES:
        r = report[cls]
        print(f"  {cls:12s}: prec={r['precision']:.3f}  rec={r['recall']:.3f}  f1={r['f1-score']:.3f}  n={r['support']}")

    # ---- Save model ----
    MODEL_OUT.parent.mkdir(parents=True, exist_ok=True)
    final_model.save_model(str(MODEL_OUT))
    print(f"\nSaved: {MODEL_OUT}")

    # ---- Update model_registry ----
    from app.core.db import get_session
    from app.models.db_models import ModelRegistry
    from datetime import datetime, timezone
    import uuid

    cm_dict = {"matrix": cm.tolist(), "labels": LABEL_NAMES}
    eval_report = {
        k: {sk: round(sv, 4) if isinstance(sv, float) else sv for sk, sv in v.items()}
        if isinstance(v, dict) else round(v, 4)
        for k, v in report.items()
    }

    with get_session() as db:
        # Deactivate v1
        db.query(ModelRegistry).filter(
            ModelRegistry.model_type == "accent_xgb"
        ).update({"is_active": False})

        # Insert v2
        new_reg = ModelRegistry(
            id=uuid.uuid4(),
            model_type="accent_xgb",
            version="v2",
            accuracy=test_acc,
            training_samples=len(X_train),
            model_path=str(MODEL_OUT.relative_to(BACKEND_ROOT)),
            is_active=True,
            deployed_at=datetime.now(timezone.utc),
            confusion_matrix=cm_dict,
            evaluation_report=eval_report,
        )
        db.add(new_reg)
        db.commit()
        print("model_registry updated: accent_xgb v2 active, v1 inactive")

    print(f"\n{'='*50}")
    print(f"RESULT — XGBoost v2:")
    print(f"  CV accuracy  : {cv_mean:.4f} ± {cv_std:.4f}")
    print(f"  Test accuracy: {test_acc:.4f} ({test_acc*100:.1f}%)")


if __name__ == "__main__":
    main()
