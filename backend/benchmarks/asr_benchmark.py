"""
benchmarks/asr_benchmark.py

Benchmark 1 — ASR.

For each (audio, expected) case in cases/asr_manifest.json, transcribe with
each configured Whisper model and compute CER/WER. Aggregates a per-model
average so you can decide whether the ASR model is good enough.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from .adapters import ASRRunner
from .datasets import existing_audio_cases, load_cases, resolve_audio_path
from .metrics import cer, mean, wer

DEFAULT_MODELS = ["base", "large-v3"]
PRODUCTION_MODEL = "large-v3"


def run(
    models: Optional[List[str]] = None,
    production_model: str = PRODUCTION_MODEL,
    manifest_name: str = "asr_manifest.json",
    verbose: bool = True,
) -> Dict[str, Any]:
    models = models or DEFAULT_MODELS
    manifest: List[Dict[str, Any]] = load_cases(manifest_name)
    cases = existing_audio_cases(manifest)

    if not cases:
        return {
            "suite": "asr",
            "available": False,
            "reason": "no audio files from manifest found on disk",
            "per_model": {},
            "per_file": [],
            "production_model": production_model,
        }

    per_file: List[Dict[str, Any]] = []
    per_model: Dict[str, Dict[str, Any]] = {}
    any_available = False

    for model_name in models:
        runner = ASRRunner(model_name)
        cers: List[float] = []
        wers: List[float] = []
        if verbose:
            print(f"\n=== ASR model: {model_name} ===")
        for case in cases:
            audio = case["audio"]
            expected = case["expected"]
            res = runner.transcribe(str(resolve_audio_path(audio)))
            if res.error:
                if verbose:
                    print(f"  {audio}: ERROR {res.error}")
                continue
            any_available = True
            c = cer(expected, res.transcript)
            w = wer(expected, res.transcript)
            cers.append(c)
            wers.append(w)
            per_file.append({
                "model": model_name,
                "audio": audio,
                "expected": expected,
                "predicted": res.transcript,
                "cer": round(c, 4),
                "wer": round(w, 4),
                "latency_ms": res.latency_ms,
            })
            if verbose:
                print(f"  {audio}: CER={c:.3f} WER={w:.3f}  '{res.transcript[:60]}'")
        if cers:
            per_model[model_name] = {
                "cer_avg": round(mean(cers), 4),
                "wer_avg": round(mean(wers), 4),
                "n": len(cers),
            }
            if verbose:
                print(f"  -> CER avg: {mean(cers)*100:.1f}%  WER avg: {mean(wers)*100:.1f}%")

    if not any_available:
        return {
            "suite": "asr",
            "available": False,
            "reason": "faster-whisper unavailable or all transcriptions failed",
            "per_model": {},
            "per_file": [],
            "production_model": production_model,
        }

    return {
        "suite": "asr",
        "available": True,
        "per_model": per_model,
        "per_file": per_file,
        "production_model": production_model,
        "n_cases": len(cases),
    }
