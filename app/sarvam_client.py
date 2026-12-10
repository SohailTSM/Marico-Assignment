"""Thin HTTP client for Sarvam AI (chat, speech-to-text, text-to-speech).

Plain httpx instead of the SDK: fewer compatibility surprises
and a single place to swap vendors.
"""
from __future__ import annotations

import base64
import os
import random
import time
from typing import Any

import httpx
from dotenv import load_dotenv

load_dotenv()

BASE_URL = "https://api.sarvam.ai"


class SarvamError(RuntimeError):
    pass


def _key() -> str:
    key = os.getenv("SARVAM_API_KEY", "").strip()
    if not key:
        raise SarvamError("SARVAM_API_KEY is not set in .env")
    return key


RETRY_STATUS = {429, 500, 502, 503, 504}


def _post(url: str, retries: int = 5, **kw) -> httpx.Response:
    """POST with exponential backoff on rate limits / transient errors (honours Retry-After)."""
    delay = 1.0
    for attempt in range(retries + 1):
        try:
            resp = httpx.post(url, **kw)
        except (httpx.TimeoutException, httpx.TransportError):
            if attempt == retries:
                raise
        else:
            if resp.status_code not in RETRY_STATUS or attempt == retries:
                return resp
            ra = resp.headers.get("retry-after")
            if ra and ra.replace(".", "", 1).isdigit():
                delay = max(delay, float(ra))
        time.sleep(delay + random.uniform(0, 0.5))
        delay = min(delay * 2, 16)
    raise SarvamError("unreachable")


def _raise_for(resp: httpx.Response) -> None:
    if resp.status_code >= 400:
        raise SarvamError(f"Sarvam {resp.request.url.path} -> {resp.status_code}: {resp.text[:500]}")


def chat(
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None = None,
    model: str | None = None,
    temperature: float = 0.3,
    max_tokens: int = 1024,
    tool_choice: str | dict | None = None,
    timeout: float = 60.0,
    **extra: Any,
) -> dict[str, Any]:
    """Call /v1/chat/completions and return the first choice's message dict."""
    payload: dict[str, Any] = {
        "model": model or os.getenv("SARVAM_LLM_MODEL", "sarvam-105b-conversations"),
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        **extra,
    }
    if tools:
        payload["tools"] = tools
        payload["tool_choice"] = tool_choice or "auto"
    resp = _post(
        f"{BASE_URL}/v1/chat/completions",
        json=payload,
        headers={"Authorization": f"Bearer {_key()}", "api-subscription-key": _key()},
        timeout=timeout,
    )
    _raise_for(resp)
    data = resp.json()
    return data["choices"][0]["message"]


def speech_to_text(
    audio: bytes,
    filename: str = "audio.webm",
    content_type: str = "audio/webm",
    language_code: str = "unknown",
    mode: str = "codemix",
    timeout: float = 60.0,
) -> dict[str, Any]:
    """Transcribe a short (<30 s) clip. Returns {'transcript', 'language_code', 'language_probability', ...}."""
    resp = _post(
        f"{BASE_URL}/speech-to-text",
        files={"file": (filename, audio, content_type)},
        data={
            "model": os.getenv("SARVAM_STT_MODEL", "saaras:v4"),
            "language_code": language_code,
            "mode": mode,
        },
        headers={"api-subscription-key": _key()},
        timeout=timeout,
    )
    _raise_for(resp)
    return resp.json()


def text_to_speech(
    text: str,
    language_code: str = "hi-IN",
    speaker: str | None = None,
    pace: float = 1.05,
    timeout: float = 60.0,
) -> bytes:
    """Synthesize speech; returns WAV bytes (first chunk, text is truncated at 2,500 chars)."""
    resp = _post(
        f"{BASE_URL}/text-to-speech",
        json={
            "text": text[:2500],
            "target_language_code": language_code,
            "language_code": language_code,
            "model": os.getenv("SARVAM_TTS_MODEL", "bulbul:v3"),
            "speaker": speaker or os.getenv("SARVAM_TTS_SPEAKER", "shubh"),
            "pace": pace,
        },
        headers={"api-subscription-key": _key()},
        timeout=timeout,
    )
    _raise_for(resp)
    audios = resp.json().get("audios") or []
    if not audios:
        raise SarvamError("TTS returned no audio")
    return base64.b64decode(audios[0])
