"""可配置 ASR provider 适配器；Q-02 未确认前仅提供接口与失败降级。"""

from __future__ import annotations

import importlib
import platform
import sys
import time
from functools import lru_cache
from pathlib import Path
from typing import Any

import httpx

from app.core.config import Settings

MAX_AUDIO_BYTES = 100 * 1024 * 1024
MAX_TRANSCRIPT_CHARS = 1_000_000


class ASRError(RuntimeError):
    pass


class ASRUnavailable(ASRError):
    pass


class ASRRateLimited(ASRError):
    pass


class ASRTimeout(ASRError):
    pass


def _validate_audio(audio_path: Path) -> None:
    size = audio_path.stat().st_size
    if size <= 0 or size > MAX_AUDIO_BYTES:
        raise ASRError("ASR_INPUT_SIZE_INVALID")


@lru_cache(maxsize=4)
def _local_model_path(model_id: str, model_dir: str) -> str:
    if model_dir:
        path = Path(model_dir).expanduser()
        if not path.is_dir():
            raise ASRUnavailable("ASR_LOCAL_MODEL_NOT_FOUND")
        return str(path.resolve())
    try:
        modelscope = importlib.import_module("modelscope")
        downloaded = modelscope.snapshot_download(model_id)
    except (ImportError, OSError, RuntimeError) as exc:
        raise ASRUnavailable("ASR_LOCAL_MODEL_UNAVAILABLE") from exc
    if not isinstance(downloaded, str) or not downloaded:
        raise ASRUnavailable("ASR_LOCAL_MODEL_UNAVAILABLE")
    return downloaded


def _transcribe_local(audio_path: Path, settings: Settings) -> str:
    if sys.platform != "darwin" or platform.machine() != "arm64":
        raise ASRUnavailable("ASR_LOCAL_PLATFORM_UNSUPPORTED")
    try:
        whisper = importlib.import_module("mlx_whisper")
    except ImportError as exc:
        raise ASRUnavailable("ASR_LOCAL_DEPENDENCY_MISSING") from exc
    model_path = _local_model_path(settings.asr_local_model, settings.asr_local_model_dir)
    try:
        result: Any = whisper.transcribe(
            str(audio_path),
            path_or_hf_repo=model_path,
            language=settings.asr_language,
            verbose=False,
        )
    except Exception as exc:
        raise ASRError("ASR_LOCAL_FAILED") from exc
    text = result.get("text") if isinstance(result, dict) else None
    if not isinstance(text, str) or len(text) > MAX_TRANSCRIPT_CHARS:
        raise ASRError("ASR_INVALID_RESPONSE")
    return text


def transcribe_audio(audio_path: Path, settings: Settings) -> str:
    if not settings.asr_enabled:
        raise ASRUnavailable("ASR_DISABLED")
    _validate_audio(audio_path)
    if settings.asr_provider == "local":
        return _transcribe_local(audio_path, settings)
    if not settings.asr_base_url:
        raise ASRUnavailable("ASR_DISABLED")
    url = settings.asr_base_url.rstrip("/") + "/audio/transcriptions"
    headers = {"Authorization": f"Bearer {settings.asr_api_key}"} if settings.asr_api_key else {}
    last_error: ASRError = ASRError("ASR_PROVIDER_FAILED")
    for attempt in range(3):
        try:
            with audio_path.open("rb") as audio:
                response = httpx.post(
                    url,
                    headers=headers,
                    data={"model": settings.asr_model},
                    files={"file": (audio_path.name, audio, "audio/wav")},
                    timeout=settings.asr_timeout_seconds,
                )
        except httpx.TimeoutException as exc:
            last_error = ASRTimeout("ASR_TIMEOUT")
            if attempt == 2:
                raise last_error from exc
        except httpx.HTTPError as exc:
            last_error = ASRError("ASR_NETWORK_ERROR")
            if attempt == 2:
                raise last_error from exc
        else:
            if response.status_code == 429:
                last_error = ASRRateLimited("ASR_RATE_LIMITED")
            elif response.status_code >= 500:
                last_error = ASRError("ASR_PROVIDER_FAILED")
            elif response.status_code >= 400:
                raise ASRError("ASR_REQUEST_REJECTED")
            else:
                try:
                    payload = response.json()
                    text = payload.get("text") if isinstance(payload, dict) else None
                except ValueError as exc:
                    raise ASRError("ASR_INVALID_RESPONSE") from exc
                if not isinstance(text, str) or len(text) > MAX_TRANSCRIPT_CHARS:
                    raise ASRError("ASR_INVALID_RESPONSE")
                return text
        time.sleep(min(2**attempt, 4))
    raise last_error
