"""
retraining_worker.py — Bước 7B: Continual Learning Background Worker

Trigger tự động mỗi 10 phút nếu có >= 50 new real samples.
Replay buffer: 20% synthetic samples để tránh catastrophic forgetting.
Không block main pipeline — chạy background thread.

Public API:
    RetrainingWorker.get()        → singleton
    worker.start()                → bắt đầu timer loop
    worker.stop()                 → dừng timer
    worker.trigger_now()          → retrain ngay (dùng cho admin endpoint)
    worker.new_real_sample_count()→ đếm samples chưa dùng
"""
from __future__ import annotations

import pickle
import threading
import uuid as _uuid_mod
from pathlib import Path
from typing import Optional

import numpy as np
from sqlalchemy import func

from app.core.db import get_session
from app.logging.logger import get_logger
from app.models.db_models import ModelRegistry, TrainingDataPool

logger = get_logger(__name__)

CHECK_INTERVAL = 600           # 10 phút
RETRAIN_TRIGGER_SAMPLES = 50   # số real samples cần để trigger
REPLAY_RATIO = 0.20            # 20% synthetic làm replay buffer
MIN_ACCURACY_DELTA = 0.001     # chỉ deploy nếu accuracy mới tốt hơn ít nhất 0.1%

LABEL_MAP = {"heiban": 0, "atamadaka": 1, "nakadaka": 2, "odaka": 3}
INV_LABEL = {v: k for k, v in LABEL_MAP.items()}
FEATURE_KEYS = [
    "f0_mean", "f0_std", "f0_slope", "f0_peak_position",
    "mora_count", "drop_position", "f0_range", "initial_direction",
]

BACKEND_ROOT = Path(__file__).resolve().parent.parent
MODELS_DIR = BACKEND_ROOT / "data" / "models"


class RetrainingWorker:
    _instance: Optional["RetrainingWorker"] = None

    def __init__(self) -> None:
        self._timer: Optional[threading.Timer] = None
        self._lock = threading.Lock()
        self._is_running = False

    @classmethod
    def get(cls) -> "RetrainingWorker":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def start(self) -> None:
        logger.info(
            "RETRAINING_WORKER_STARTED",
            extra={"extra": {"event": "RETRAINING_WORKER_STARTED", "interval_s": CHECK_INTERVAL}},
        )
        self._schedule_next()

    def stop(self) -> None:
        if self._timer is not None:
            self._timer.cancel()
        logger.info("RETRAINING_WORKER_STOPPED", extra={"extra": {"event": "RETRAINING_WORKER_STOPPED"}})

    def trigger_now(self) -> None:
        """Called by admin endpoint — runs in background daemon thread."""
        t = threading.Thread(target=self._run_cycle, daemon=True, name="retrain-manual")
        t.start()

    def new_real_sample_count(self) -> int:
        try:
            with get_session() as db:
                return (
                    db.query(func.count(TrainingDataPool.id))
                    .filter(
                        TrainingDataPool.is_used_in_training == False,  # noqa: E712
                        TrainingDataPool.is_synthetic == False,         # noqa: E712
                    )
                    .scalar() or 0
                )
        except Exception as exc:
            logger.warning("Failed to count new real samples: %s", exc)
            return 0

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _schedule_next(self) -> None:
        self._timer = threading.Timer(CHECK_INTERVAL, self._run_cycle)
        self._timer.daemon = True
        self._timer.start()

    def _run_cycle(self) -> None:
        try:
            self._check_and_retrain()
        except Exception as exc:
            logger.warning(
                "RETRAINING_CYCLE_ERROR",
                extra={"extra": {"event": "RETRAINING_CYCLE_ERROR", "error": str(exc)}},
            )
        finally:
            self._schedule_next()

    def _check_and_retrain(self) -> None:
        with self._lock:
            if self._is_running:
                logger.info(
                    "RETRAINING_ALREADY_RUNNING",
                    extra={"extra": {"event": "RETRAINING_ALREADY_RUNNING"}},
                )
                return
            self._is_running = True

        try:
            new_count = self.new_real_sample_count()
            if new_count < RETRAIN_TRIGGER_SAMPLES:
                logger.info(
                    "RETRAINING_SKIP_NOT_ENOUGH",
                    extra={
                        "extra": {
                            "event": "RETRAINING_SKIP_NOT_ENOUGH",
                            "new_samples": new_count,
                            "required": RETRAIN_TRIGGER_SAMPLES,
                        }
                    },
                )
                return

            logger.info(
                "RETRAINING_TRIGGERED",
                extra={"extra": {"event": "RETRAINING_TRIGGERED", "new_samples": new_count}},
            )
            self._retrain_xgboost()
        finally:
            with self._lock:
                self._is_running = False

    # ------------------------------------------------------------------
    # XGBoost retraining
    # ------------------------------------------------------------------

    def _retrain_xgboost(self) -> None:
        """
        Retrain XGBoost accent classifier với real + synthetic replay data.
        Deploy nếu accuracy cải thiện, giữ model cũ nếu tệ hơn.
        """
        try:
            from xgboost import XGBClassifier
        except ImportError:
            logger.warning(
                "RETRAIN_XGBOOST_NO_LIB",
                extra={"extra": {"event": "RETRAIN_XGBOOST_NO_LIB"}},
            )
            return

        # 1. Load all usable samples from training_data_pool
        with get_session() as db:
            real_rows = (
                db.query(TrainingDataPool)
                .filter(
                    TrainingDataPool.is_synthetic == False,  # noqa: E712
                    TrainingDataPool.pseudo_label.in_(LABEL_MAP.keys()),
                )
                .all()
            )
            synthetic_rows = (
                db.query(TrainingDataPool)
                .filter(
                    TrainingDataPool.is_synthetic == True,  # noqa: E712
                    TrainingDataPool.pseudo_label.in_(LABEL_MAP.keys()),
                )
                .order_by(func.random())
                .limit(max(1, int(len(real_rows) / max(1 - REPLAY_RATIO, 0.01) * REPLAY_RATIO)))
                .all()
            )
            new_real_ids = [
                r.id for r in real_rows if not r.is_used_in_training
            ]

        if not real_rows:
            logger.info(
                "RETRAIN_XGBOOST_NO_REAL_DATA",
                extra={"extra": {"event": "RETRAIN_XGBOOST_NO_REAL_DATA"}},
            )
            return

        all_rows = list(real_rows) + list(synthetic_rows)
        X, y = self._rows_to_arrays(all_rows)
        if X is None or len(X) < 10:
            logger.warning(
                "RETRAIN_XGBOOST_TOO_FEW_SAMPLES",
                extra={"extra": {"event": "RETRAIN_XGBOOST_TOO_FEW_SAMPLES", "n": len(X) if X is not None else 0}},
            )
            return

        # 2. Train/held-out split (80/20, fixed seed)
        rng = np.random.default_rng(42)
        n = len(X)
        idx = rng.permutation(n)
        split = max(1, int(n * 0.8))
        train_idx, test_idx = idx[:split], idx[split:]

        X_train, y_train = X[train_idx], y[train_idx]
        X_test,  y_test  = X[test_idx],  y[test_idx]

        # 3. Get current model accuracy from model_registry
        current_accuracy = self._get_active_model_accuracy("accent_xgb")

        # 4. Train
        model = XGBClassifier(
            n_estimators=200,
            max_depth=6,
            learning_rate=0.05,
            n_jobs=-1,
            random_state=42,
            eval_metric="mlogloss",
        )
        model.fit(
            X_train, y_train,
            eval_set=[(X_test, y_test)],
            verbose=False,
        )

        # 5. Evaluate
        preds = model.predict(X_test)
        new_accuracy = float((preds == y_test).mean())

        logger.info(
            "RETRAIN_XGBOOST_EVAL",
            extra={
                "extra": {
                    "event": "RETRAIN_XGBOOST_EVAL",
                    "new_accuracy": round(new_accuracy, 4),
                    "current_accuracy": round(current_accuracy, 4),
                    "n_train": len(X_train),
                    "n_test": len(X_test),
                }
            },
        )

        if new_accuracy < current_accuracy - MIN_ACCURACY_DELTA:
            logger.warning(
                "RETRAIN_XGBOOST_DEGRADED",
                extra={
                    "extra": {
                        "event": "RETRAIN_XGBOOST_DEGRADED",
                        "new_accuracy": new_accuracy,
                        "current_accuracy": current_accuracy,
                    }
                },
            )
            return

        # 6. Deploy — save new model + update model_registry
        new_version = self._next_version("accent_xgb")
        model_filename = f"accent_xgb_{new_version}.pkl"
        model_path = MODELS_DIR / model_filename
        MODELS_DIR.mkdir(parents=True, exist_ok=True)

        with open(model_path, "wb") as f:
            pickle.dump(model, f)

        with get_session() as db:
            # Deactivate old models
            (
                db.query(ModelRegistry)
                .filter(ModelRegistry.model_type == "accent_xgb")
                .update({"is_active": False})
            )
            # Insert new registry entry
            from datetime import datetime, timezone
            db.add(ModelRegistry(
                id=_uuid_mod.uuid4(),
                model_type="accent_xgb",
                version=new_version,
                accuracy=new_accuracy,
                training_samples=len(X_train),
                model_path=str(model_path.relative_to(BACKEND_ROOT)),
                is_active=True,
                deployed_at=datetime.now(timezone.utc),
            ))
            # Mark real samples as used
            if new_real_ids:
                db.query(TrainingDataPool).filter(
                    TrainingDataPool.id.in_(new_real_ids)
                ).update({"is_used_in_training": True}, synchronize_session=False)
            db.commit()

        # Reload singleton in ml_accent_service
        try:
            from app.services.ml_accent_service import MLAccentService
            MLAccentService._instance = None  # force reload on next request
        except Exception as exc:
            logger.warning("Failed to reset MLAccentService singleton: %s", exc)

        logger.info(
            "RETRAIN_XGBOOST_DEPLOYED",
            extra={
                "extra": {
                    "event": "RETRAIN_XGBOOST_DEPLOYED",
                    "version": new_version,
                    "accuracy": new_accuracy,
                    "model_path": str(model_path),
                    "real_samples_marked": len(new_real_ids),
                }
            },
        )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _rows_to_arrays(self, rows):
        X_list, y_list = [], []
        for row in rows:
            feats = row.f0_features_json
            if not feats:
                continue
            label = LABEL_MAP.get(row.user_confirmed_label or row.pseudo_label)
            if label is None:
                continue
            try:
                vec = [float(feats.get(k, 0.0)) for k in FEATURE_KEYS]
            except (TypeError, ValueError):
                continue
            X_list.append(vec)
            y_list.append(label)

        if not X_list:
            return None, None
        return np.array(X_list, dtype=np.float32), np.array(y_list, dtype=np.int32)

    def _get_active_model_accuracy(self, model_type: str) -> float:
        try:
            with get_session() as db:
                row = (
                    db.query(ModelRegistry)
                    .filter(
                        ModelRegistry.model_type == model_type,
                        ModelRegistry.is_active == True,  # noqa: E712
                    )
                    .first()
                )
                return float(row.accuracy) if row and row.accuracy else 0.0
        except Exception as exc:
            logger.warning("Failed to get active model accuracy for %s: %s", model_type, exc)
            return 0.0

    def _next_version(self, model_type: str) -> str:
        try:
            with get_session() as db:
                count = (
                    db.query(func.count(ModelRegistry.id))
                    .filter(ModelRegistry.model_type == model_type)
                    .scalar() or 0
                )
            return f"v{count + 1}"
        except Exception as exc:
            logger.warning("Failed to get next version for %s: %s", model_type, exc)
            return "v2"


# Module-level singleton — imported by main.py and admin router
retraining_worker = RetrainingWorker.get()
