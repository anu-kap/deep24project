"""
Minimal Ollama HTTP client. No LangChain/LangGraph — just httpx + Ollama API.
"""
import os

import httpx


def _base_url() -> str:
    return os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")


def _model() -> str:
    return os.environ.get("OLLAMA_MODEL", "llama3.2")


def complete(prompt: str, system: str | None = None, temperature: float = 0.2) -> str:
    """
    Send a single prompt to Ollama and return the reply text.
    Uses /api/chat with stream=false.
    """
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})
    payload = {
        "model": _model(),
        "messages": messages,
        "stream": False,
        "options": {"temperature": temperature},
    }
    url = f"{_base_url()}/api/chat"
    with httpx.Client(timeout=120.0) as client:
        r = client.post(url, json=payload)
        r.raise_for_status()
        data = r.json()
    return (data.get("message") or {}).get("content") or ""
