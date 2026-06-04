"""
scripts/generate_reference_audio.py — Bước 4

Sinh 677 reference WAV files từ pitch_patterns table qua VOICEVOX,
upload lên MinIO tại reference/{safe_name}.wav.

Usage:
    cd AI-Speaking-Analytics
    PYTHONPATH=backend python3 backend/scripts/generate_reference_audio.py

Prerequisites:
    - VOICEVOX running at http://localhost:50021
    - MinIO running (cấu hình từ .env)
    - DB running (cấu hình từ .env)
    - pip install requests (included in venv via httpx/anyio deps)
"""
from __future__ import annotations

import re
import sys
import time
from pathlib import Path
from typing import Optional

import requests

# ---- must run with PYTHONPATH=backend ----
try:
    from app.core.config import settings
    from app.core.db import get_session
    from app.core.minio_client import client as minio_client, ensure_bucket
    from app.models.db_models import PitchPattern
except ImportError:
    print("ERROR: Run with PYTHONPATH=backend")
    print("  PYTHONPATH=backend python3 backend/scripts/generate_reference_audio.py")
    sys.exit(1)


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

VOICEVOX_BASE = "http://localhost:50021"
DEFAULT_SPEAKER = 1
FALLBACK_SPEAKER = 0
REQUEST_TIMEOUT = 10       # seconds per VOICEVOX request
INTER_WORD_SLEEP = 0.1     # seconds between words
TMP_DIR = Path("/tmp/voicevox_reference")
MINIO_BUCKET = settings.MINIO_BUCKET
MINIO_PREFIX = "reference"
LOCAL_DIR = Path(__file__).parent.parent / "data" / "reference_audio"

_UNSAFE_CHARS = re.compile(r'[/\\:*?"<>|]')


def _safe_name(surface_form: str) -> str:
    """Convert surface_form to a safe filename (no path separators, etc.)."""
    return _UNSAFE_CHARS.sub("_", surface_form)


# ---------------------------------------------------------------------------
# VOICEVOX helpers
# ---------------------------------------------------------------------------

def _check_voicevox() -> None:
    """Exit early with instructions if VOICEVOX is unreachable."""
    try:
        resp = requests.get(f"{VOICEVOX_BASE}/version", timeout=5)
        resp.raise_for_status()
        print(f"VOICEVOX OK (version: {resp.text.strip()})")
    except Exception as exc:
        print("ERROR: VOICEVOX not reachable at", VOICEVOX_BASE)
        print("  Start VOICEVOX and re-run this script.")
        print(f"  Detail: {exc}")
        sys.exit(1)


def _synthesize(text: str, speaker: int) -> bytes:
    """
    Call VOICEVOX audio_query → synthesis and return WAV bytes.
    Raises requests.RequestException on any HTTP error.
    """
    query_resp = requests.post(
        f"{VOICEVOX_BASE}/audio_query",
        params={"text": text, "speaker": speaker},
        timeout=REQUEST_TIMEOUT,
    )
    query_resp.raise_for_status()

    synth_resp = requests.post(
        f"{VOICEVOX_BASE}/synthesis",
        params={"speaker": speaker},
        json=query_resp.json(),
        timeout=REQUEST_TIMEOUT,
    )
    synth_resp.raise_for_status()
    return synth_resp.content


def synthesize_with_fallback(text: str) -> Optional[bytes]:
    """Try DEFAULT_SPEAKER first; fall back to FALLBACK_SPEAKER on error."""
    try:
        return _synthesize(text, DEFAULT_SPEAKER)
    except Exception as exc:
        print(f"      speaker={DEFAULT_SPEAKER} failed ({exc}), trying speaker={FALLBACK_SPEAKER}")
        try:
            return _synthesize(text, FALLBACK_SPEAKER)
        except Exception as exc2:
            print(f"      speaker={FALLBACK_SPEAKER} also failed: {exc2}")
            return None


# ---------------------------------------------------------------------------
# MinIO helpers
# ---------------------------------------------------------------------------

def _check_minio() -> None:
    """Exit early with instructions if MinIO is unreachable."""
    try:
        ensure_bucket()
        print(f"MinIO OK (bucket: {MINIO_BUCKET})")
    except Exception as exc:
        print("ERROR: MinIO not reachable.")
        print("  Start MinIO and re-run this script.")
        print(f"  Detail: {exc}")
        sys.exit(1)


def _object_exists(object_name: str) -> bool:
    try:
        minio_client.stat_object(MINIO_BUCKET, object_name)
        return True
    except Exception:
        return False


def _upload(local_path: Path, object_name: str) -> None:
    with local_path.open("rb") as f:
        file_size = local_path.stat().st_size
        minio_client.put_object(
            MINIO_BUCKET,
            object_name,
            f,
            length=file_size,
            content_type="audio/wav",
        )


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    print("=== generate_reference_audio.py ===")
    _check_voicevox()
    _check_minio()

    TMP_DIR.mkdir(parents=True, exist_ok=True)
    LOCAL_DIR.mkdir(parents=True, exist_ok=True)

    # Query all pitch patterns
    with get_session() as db:
        patterns = db.query(PitchPattern).order_by(PitchPattern.id).all()
        # Detach from session — only need surface_form and reading_kana
        entries = [(p.surface_form, p.reading_kana) for p in patterns]

    total = len(entries)
    print(f"\nFound {total} pitch patterns to process.\n")

    generated = 0
    skipped = 0
    failed = 0

    for n, (surface_form, reading_kana) in enumerate(entries, start=1):
        safe = _safe_name(surface_form)
        object_name = f"{MINIO_PREFIX}/{safe}.wav"
        local_path = LOCAL_DIR / f"{safe}.wav"
        prefix = f"[{n:4d}/{total}]"

        # Skip if already exists in both MinIO and local
        minio_ok = _object_exists(object_name)
        local_ok = local_path.exists()
        if minio_ok and local_ok:
            skipped += 1
            if n % 50 == 0:
                print(f"Progress: {n}/{total} (skipped so far: {skipped})")
            continue

        # Generate audio via VOICEVOX (use reading_kana for pronunciation)
        wav_bytes = synthesize_with_fallback(reading_kana)
        if wav_bytes is None:
            print(f"{prefix} FAIL  {surface_form} (synthesis failed)")
            failed += 1
            continue

        # Save to /tmp, upload to MinIO, save local, clean up
        tmp_path = TMP_DIR / f"{safe}.wav"
        try:
            tmp_path.write_bytes(wav_bytes)

            if not minio_ok:
                _upload(tmp_path, object_name)

            if not local_ok:
                local_path.write_bytes(wav_bytes)

            print(f"{prefix} OK    {surface_form} ({len(wav_bytes):,} bytes)")
            generated += 1
        except Exception as exc:
            print(f"{prefix} FAIL  {surface_form} (upload: {exc})")
            failed += 1
        finally:
            if tmp_path.exists():
                tmp_path.unlink()

        if n % 50 == 0:
            print(f"Progress: {n}/{total} — generated={generated} skipped={skipped} failed={failed}")

        time.sleep(INTER_WORD_SLEEP)

    print(f"""
=== Summary ===
  Total:     {total}
  Generated: {generated}
  Skipped:   {skipped}
  Failed:    {failed}
""")


if __name__ == "__main__":
    main()
