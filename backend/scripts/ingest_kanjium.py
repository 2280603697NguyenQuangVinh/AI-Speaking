from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import select, tuple_
from sqlalchemy.exc import IntegrityError

from app.core.db import get_session
from app.models.db_models import PitchPattern


UNION_QUERY = """
SELECT
    kanji      AS surface_form,
    reading    AS reading_kana,
    binary_acc AS hl_pattern,
    acc_pos    AS acc_pos_raw,
    jlpt       AS jlpt_raw,
    'edict'    AS word_type
FROM edict
WHERE (jlpt LIKE 'N5%' OR jlpt LIKE 'N4%')
  AND binary_acc IS NOT NULL AND binary_acc != ''
  AND reading IS NOT NULL AND reading != ''

UNION

SELECT
    jukugo     AS surface_form,
    reading    AS reading_kana,
    binary_acc AS hl_pattern,
    acc_pos    AS acc_pos_raw,
    jlpt       AS jlpt_raw,
    'jukugo'   AS word_type
FROM jukugo
WHERE (jlpt LIKE 'N5%' OR jlpt LIKE 'N4%')
  AND binary_acc IS NOT NULL AND binary_acc != ''
  AND reading IS NOT NULL AND reading != ''

UNION

SELECT
    compverb    AS surface_form,
    reading     AS reading_kana,
    binary_acc  AS hl_pattern,
    acc_pos     AS acc_pos_raw,
    jlpt        AS jlpt_raw,
    'compverbs' AS word_type
FROM compverbs
WHERE (jlpt LIKE 'N5%' OR jlpt LIKE 'N4%')
  AND binary_acc IS NOT NULL AND binary_acc != ''
  AND reading IS NOT NULL AND reading != ''
"""


def parse_jlpt_level(jlpt_raw: str | None) -> str | None:
    if not jlpt_raw:
        return None
    match = re.search(r"(N[45])", jlpt_raw)
    return match.group(1) if match else None


def parse_drop_position(acc_pos_raw: str | None) -> tuple[int | None, bool]:
    if acc_pos_raw is None:
        return None, False
    cleaned = str(acc_pos_raw).strip().strip('"').strip("'")
    if not cleaned:
        return None, False
    parts = [p.strip().strip('"').strip("'") for p in cleaned.split(",") if p.strip()]
    if not parts:
        return None, False
    try:
        primary = int(parts[0])
    except ValueError:
        return None, False
    needs_review = len(parts) > 1
    return primary, needs_review


def classify_accent_type(drop: int, mora_count: int) -> str:
    if drop == 0:
        return "heiban"
    if drop == 1:
        return "atamadaka"
    if drop == mora_count:
        return "odaka"
    return "nakadaka"


def get_mora_count(reading_kana: str) -> tuple[int, bool]:
    try:
        from app.services.mora_service import tokenize_mora

        moras = tokenize_mora(reading_kana)
        if isinstance(moras, list) and moras:
            return len(moras), False
    except Exception:
        pass
    return len(reading_kana), True


def validate_record(record: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    if not record.get("surface_form"):
        errors.append("surface_form_empty")
    if not record.get("reading_kana"):
        errors.append("reading_kana_empty")
    if record.get("drop_position") is None or int(record["drop_position"]) < 0:
        errors.append("invalid_drop_position")
    if record.get("accent_type") not in {"heiban", "atamadaka", "nakadaka", "odaka"}:
        errors.append("invalid_accent_type")
    return errors


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    sqlite_path = root / "data" / "kanjium" / "kanjidb.sqlite"
    report_path = root / "data" / "data_quality_report.json"

    report: dict[str, Any] = {
        "run_at": datetime.now(timezone.utc).isoformat(),
        "source": "kanjium/kanjidb.sqlite union(edict,jukugo,compverbs)",
        "total_rows_read": 0,
        "total_inserted": 0,
        "total_skipped_no_accent": 0,
        "total_skipped_validation_fail": 0,
        "total_duplicates": 0,
        "total_needs_review": 0,
        "by_jlpt": {"N5": 0, "N4": 0},
        "by_source": {"edict": 0, "jukugo": 0, "compverbs": 0},
        "by_accent_type": {
            "heiban": 0,
            "atamadaka": 0,
            "nakadaka": 0,
            "odaka": 0,
        },
        "sample_inserted": [],
        "sample_skipped": [],
    }

    skipped_records: list[dict[str, Any]] = []
    prepared_records: list[dict[str, Any]] = []

    conn = sqlite3.connect(sqlite_path)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(UNION_QUERY).fetchall()
    conn.close()

    report["total_rows_read"] = len(rows)

    for row in rows:
        surface_form = (row["surface_form"] or "").strip()
        reading_kana = (row["reading_kana"] or "").strip()
        hl_pattern = (row["hl_pattern"] or "").strip()
        jlpt_level = parse_jlpt_level(row["jlpt_raw"])
        source = row["word_type"]

        drop_position, needs_review = parse_drop_position(row["acc_pos_raw"])
        if drop_position is None:
            report["total_skipped_no_accent"] += 1
            skipped = {
                "surface_form": surface_form,
                "reading_kana": reading_kana,
                "reason": "missing_or_invalid_acc_pos",
            }
            skipped_records.append(skipped)
            continue

        mora_count, used_estimate = get_mora_count(reading_kana)
        if used_estimate:
            needs_review = True

        accent_type = classify_accent_type(drop_position, mora_count)
        record = {
            "surface_form": surface_form,
            "reading_kana": reading_kana,
            "jlpt_level": jlpt_level,
            "accent_type": accent_type,
            "drop_position": drop_position,
            "hl_pattern": hl_pattern,
            "mora_count": mora_count,
            "source": source,
            "needs_review": needs_review,
        }

        errors = validate_record(record)
        if errors:
            report["total_skipped_validation_fail"] += 1
            skipped_records.append(
                {
                    "surface_form": surface_form,
                    "reading_kana": reading_kana,
                    "reason": ",".join(errors),
                }
            )
            continue

        prepared_records.append(record)

    unique_keys = {(r["surface_form"], r["reading_kana"]) for r in prepared_records}

    inserted_count = 0
    updated_count = 0
    with get_session() as db:
        before_count = db.query(PitchPattern).count()
        existing = db.execute(
            select(PitchPattern.surface_form, PitchPattern.reading_kana).where(
                tuple_(PitchPattern.surface_form, PitchPattern.reading_kana).in_(unique_keys)
            )
        ).all()
        existing_keys = {(r[0], r[1]) for r in existing}

        records_by_key: dict[tuple[str, str], dict[str, Any]] = {}
        for record in prepared_records:
            key = (record["surface_form"], record["reading_kana"])
            if key in records_by_key:
                report["total_duplicates"] += 1
                continue
            records_by_key[key] = record

        deduped_records: list[dict[str, Any]] = []
        for key, record in records_by_key.items():
            if key in existing_keys:
                db.query(PitchPattern).filter(
                    PitchPattern.surface_form == key[0],
                    PitchPattern.reading_kana == key[1],
                ).update(
                    {
                        "jlpt_level": record["jlpt_level"],
                        "accent_type": record["accent_type"],
                        "drop_position": record["drop_position"],
                        "hl_pattern": record["hl_pattern"],
                        "mora_count": record["mora_count"],
                        "source": record["source"],
                        "needs_review": record["needs_review"],
                    },
                    synchronize_session=False,
                )
                updated_count += 1
            else:
                deduped_records.append(record)

        if updated_count > 0:
            db.commit()

        try:
            if deduped_records:
                db.bulk_insert_mappings(PitchPattern, deduped_records)
                db.commit()
        except IntegrityError:
            # Fallback per-row for edge duplicate races; keep idempotent.
            db.rollback()
            for record in deduped_records:
                try:
                    db.bulk_insert_mappings(PitchPattern, [record])
                    db.commit()
                except IntegrityError:
                    db.rollback()
                    report["total_duplicates"] += 1
        after_count = db.query(PitchPattern).count()
        inserted_count = max(0, after_count - before_count)

    report["total_inserted"] = inserted_count
    report["total_updated_existing"] = updated_count

    with get_session() as db:
        all_rows = db.query(
            PitchPattern.jlpt_level,
            PitchPattern.source,
            PitchPattern.accent_type,
            PitchPattern.needs_review,
        ).all()

    for jlpt_level, source, accent_type, needs_review in all_rows:
        if jlpt_level in report["by_jlpt"]:
            report["by_jlpt"][jlpt_level] += 1
        if source in report["by_source"]:
            report["by_source"][source] += 1
        if accent_type in report["by_accent_type"]:
            report["by_accent_type"][accent_type] += 1
        if needs_review:
            report["total_needs_review"] += 1

    report["sample_inserted"] = deduped_records[:10]
    report["sample_skipped"] = skipped_records[:10]

    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
