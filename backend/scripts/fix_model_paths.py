"""
scripts/fix_model_paths.py — Bước 5, Fix 2

Chuyển model_path trong model_registry từ absolute path sang relative path
(relative từ backend/ — e.g. data/models/accent_xgb_v1.pkl).

Usage:
    PYTHONPATH=backend python3 backend/scripts/fix_model_paths.py
"""
from __future__ import annotations

import sys
from pathlib import Path

try:
    from app.core.db import get_session
    from app.models.db_models import ModelRegistry
except ImportError:
    print("ERROR: Run with PYTHONPATH=backend")
    sys.exit(1)

# backend/ is at Path(__file__).parent.parent (scripts/ → backend/)
BACKEND_ROOT = Path(__file__).resolve().parent.parent


def _to_relative(model_path: str) -> str:
    """
    Convert an absolute path to a path relative to BACKEND_ROOT.
    If already relative or conversion fails, return as-is.
    """
    p = Path(model_path)
    if not p.is_absolute():
        return model_path  # already relative
    try:
        return str(p.relative_to(BACKEND_ROOT))
    except ValueError:
        # Path is not under BACKEND_ROOT — keep it unchanged
        return model_path


def main() -> None:
    print("=== fix_model_paths.py ===")
    print(f"BACKEND_ROOT: {BACKEND_ROOT}\n")

    with get_session() as db:
        rows = db.query(ModelRegistry).all()
        if not rows:
            print("No rows in model_registry — nothing to do.")
            return

        updated = 0
        for row in rows:
            original = row.model_path
            fixed = _to_relative(original)
            if fixed != original:
                print(f"  [{row.model_type} {row.version}]")
                print(f"    before: {original}")
                print(f"    after:  {fixed}")
                row.model_path = fixed
                updated += 1
            else:
                print(f"  [{row.model_type} {row.version}] already relative: {original}")

        if updated:
            db.commit()
            print(f"\nUpdated {updated} row(s).")
        else:
            print("\nAll paths already relative — no changes made.")


if __name__ == "__main__":
    main()
