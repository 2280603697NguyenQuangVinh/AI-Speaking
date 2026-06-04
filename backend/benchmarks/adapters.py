"""
benchmarks/adapters.py

Thin wrappers around faster-whisper (ASR) and Ollama (LLM).

Both imports are LAZY (inside methods) so this module — and every benchmark
that imports it — can be loaded in environments without those heavy
dependencies installed. When a backend is unavailable the runner reports
`available == False` and benchmarks skip gracefully instead of crashing.
"""
from __future__ import annotations

import os
import time
from dataclasses import dataclass
from typing import Dict, List, Optional


@dataclass
class ASRResult:
    transcript: str
    latency_ms: int
    error: Optional[str] = None


class ASRRunner:
    """faster-whisper wrapper. One instance per model name."""

    INITIAL_PROMPT = (
        "道案内の会話。左折、右折、まっすぐ、交差点、北、南、東、西、角、信号、渡る。"
    )

    def __init__(self, model_name: str, device: str = "cpu", compute_type: str = "int8"):
        self.model_name = model_name
        self.device = device
        self.compute_type = compute_type
        self._model = None
        self._load_error: Optional[str] = None

    def _ensure_model(self) -> bool:
        if self._model is not None:
            return True
        if self._load_error is not None:
            return False
        try:
            from faster_whisper import WhisperModel
            self._model = WhisperModel(
                self.model_name, device=self.device, compute_type=self.compute_type
            )
            return True
        except Exception as exc:
            self._load_error = f"{type(exc).__name__}: {exc}"
            return False

    @property
    def available(self) -> bool:
        return self._ensure_model()

    @property
    def load_error(self) -> Optional[str]:
        return self._load_error

    def transcribe(self, audio_path: str) -> ASRResult:
        start = time.time()
        if not self._ensure_model():
            return ASRResult("", 0, error=self._load_error or "model unavailable")
        try:
            segments_iter, _info = self._model.transcribe(
                audio_path,
                beam_size=5,
                vad_filter=True,
                language="ja",
                initial_prompt=self.INITIAL_PROMPT,
                condition_on_previous_text=False,
                temperature=0.0,
            )
            text = " ".join((getattr(s, "text", "") or "").strip() for s in segments_iter)
            latency_ms = int((time.time() - start) * 1000)
            return ASRResult(text.strip(), latency_ms)
        except Exception as exc:
            return ASRResult("", int((time.time() - start) * 1000), error=str(exc))


@dataclass
class LLMResult:
    content: str
    latency_ms: int
    error: Optional[str] = None


class LLMRunner:
    """Ollama chat wrapper. One instance per model name."""

    def __init__(self, model_name: str, host: Optional[str] = None):
        self.model_name = model_name
        self.host = host or os.getenv("OLLAMA_HOST", "http://localhost:11434")
        self._client = None
        self._load_error: Optional[str] = None

    def _ensure_client(self) -> bool:
        if self._client is not None:
            return True
        if self._load_error is not None:
            return False
        try:
            import ollama
            client = ollama.Client(host=self.host)
            client.list()
            self._client = client
            return True
        except Exception as exc:
            self._load_error = f"{type(exc).__name__}: {exc}"
            return False

    @property
    def available(self) -> bool:
        return self._ensure_client()

    @property
    def load_error(self) -> Optional[str]:
        return self._load_error

    def chat(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.7,
        num_predict: int = 256,
        format_json: bool = False,
    ) -> LLMResult:
        start = time.time()
        if not self._ensure_client():
            return LLMResult("", 0, error=self._load_error or "ollama unavailable")
        kwargs: Dict[str, object] = {
            "model": self.model_name,
            "messages": messages,
            "options": {"temperature": temperature, "num_predict": num_predict},
        }
        if format_json:
            kwargs["format"] = "json"
        try:
            resp = self._client.chat(**kwargs)
            content = resp["message"]["content"]
            return LLMResult(content, int((time.time() - start) * 1000))
        except Exception as exc:
            return LLMResult("", int((time.time() - start) * 1000), error=str(exc))
