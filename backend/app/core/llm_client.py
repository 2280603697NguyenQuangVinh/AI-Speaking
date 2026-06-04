"""
llm_client.py — Workstream 4C

Returns an Ollama client if the local Ollama service is available,
otherwise returns None → triggers fallback template in feedback_service.
"""
from __future__ import annotations

import os
from typing import Optional


def get_llm_client() -> Optional[object]:
    """
    Return an ollama.Client if the local service is reachable.
    Returns None when Ollama is unavailable — callers must handle None
    gracefully by using the fallback template path.
    """
    try:
        import ollama  # optional dependency

        host = os.getenv("OLLAMA_HOST", "http://localhost:11434")
        client = ollama.Client(host=host)
        client.list()
        return client
    except ImportError:
        return None
    except Exception as exc:
        import logging
        logging.getLogger(__name__).warning(
            "Ollama client unavailable (%s): %s",
            type(exc).__name__, exc,
        )
        return None


def get_ollama_model() -> str:
    """Return the local Ollama model name used for feedback generation."""
    return os.getenv("OLLAMA_MODEL", "qwen2.5:3b")
