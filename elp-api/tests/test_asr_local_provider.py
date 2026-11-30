"""本地 MLX Whisper ASR provider 测试；不下载模型、不执行真实推理。"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from app.core.config import Settings
from app.services.providers import asr


@pytest.fixture(autouse=True)
def clear_model_cache() -> None:
    asr._local_model_path.cache_clear()
    yield
    asr._local_model_path.cache_clear()


def local_settings(tmp_path: Path, **overrides: Any) -> Settings:
    values: dict[str, Any] = {
        "_env_file": None,
        "asr_enabled": True,
        "asr_provider": "local",
        "asr_local_model_dir": str(tmp_path),
        "asr_language": "zh",
    }
    values.update(overrides)
    return Settings(**values)


def test_local_provider_uses_ffmpeg_wav_and_returns_text(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    audio = tmp_path / "audio.wav"
    audio.write_bytes(b"audio")
    calls: list[dict[str, Any]] = []

    def transcribe(file_path: str, **kwargs: Any) -> dict[str, str]:
        calls.append({"file": file_path, **kwargs})
        return {"text": "本地识别文本", "segments": []}

    monkeypatch.setattr(asr.sys, "platform", "darwin")
    monkeypatch.setattr(asr.platform, "machine", lambda: "arm64")
    monkeypatch.setattr(
        asr.importlib,
        "import_module",
        lambda name: SimpleNamespace(transcribe=transcribe) if name == "mlx_whisper" else None,
    )

    assert asr.transcribe_audio(audio, local_settings(tmp_path)) == "本地识别文本"
    assert calls == [
        {
            "file": str(audio),
            "path_or_hf_repo": str(tmp_path.resolve()),
            "language": "zh",
            "verbose": False,
        }
    ]


def test_local_provider_returns_timestamped_segments(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    audio = tmp_path / "audio.wav"
    audio.write_bytes(b"audio")

    def transcribe(_file: str, **_kwargs: Any) -> dict[str, Any]:
        return {
            "text": "第一句。第二句。",
            "segments": [
                {"text": "第一句。", "start": 0.125, "end": 1.5},
                {"text": "第二句。", "start": 1.5, "end": 3},
            ],
        }

    monkeypatch.setattr(asr.sys, "platform", "darwin")
    monkeypatch.setattr(asr.platform, "machine", lambda: "arm64")
    monkeypatch.setattr(
        asr.importlib,
        "import_module",
        lambda name: SimpleNamespace(transcribe=transcribe) if name == "mlx_whisper" else None,
    )

    assert asr.transcribe_audio_segments(audio, local_settings(tmp_path)) == [
        asr.TranscriptSegment("第一句。", 0.125, 1.5),
        asr.TranscriptSegment("第二句。", 1.5, 3.0),
    ]


def test_local_provider_downloads_model_once_and_supports_auto_language(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    audio = tmp_path / "audio.wav"
    audio.write_bytes(b"audio")
    downloads: list[str] = []
    languages: list[str | None] = []

    def download(model_id: str) -> str:
        downloads.append(model_id)
        return str(tmp_path)

    def transcribe(_file: str, **kwargs: Any) -> dict[str, str]:
        languages.append(kwargs["language"])
        return {"text": "文本"}

    modules = {
        "modelscope": SimpleNamespace(snapshot_download=download),
        "mlx_whisper": SimpleNamespace(transcribe=transcribe),
    }
    monkeypatch.setattr(asr.sys, "platform", "darwin")
    monkeypatch.setattr(asr.platform, "machine", lambda: "arm64")
    monkeypatch.setattr(asr.importlib, "import_module", lambda name: modules[name])
    settings = local_settings(tmp_path, asr_local_model_dir="", asr_language=None)

    assert asr.transcribe_audio(audio, settings) == "文本"
    assert asr.transcribe_audio(audio, settings) == "文本"
    assert downloads == ["mlx-community/whisper-large-v3-turbo"]
    assert languages == [None, None]


def test_local_provider_rejects_unsupported_platform_before_import(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    audio = tmp_path / "audio.wav"
    audio.write_bytes(b"audio")
    monkeypatch.setattr(asr.sys, "platform", "linux")
    monkeypatch.setattr(
        asr.importlib,
        "import_module",
        lambda _name: (_ for _ in ()).throw(AssertionError("must not import")),
    )

    with pytest.raises(asr.ASRUnavailable, match="ASR_LOCAL_PLATFORM_UNSUPPORTED"):
        asr.transcribe_audio(audio, local_settings(tmp_path))


def test_local_provider_missing_dependency_and_invalid_result_are_safe(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    audio = tmp_path / "audio.wav"
    audio.write_bytes(b"audio")
    monkeypatch.setattr(asr.sys, "platform", "darwin")
    monkeypatch.setattr(asr.platform, "machine", lambda: "arm64")

    def missing(_name: str) -> None:
        raise ImportError("missing")

    monkeypatch.setattr(asr.importlib, "import_module", missing)
    with pytest.raises(asr.ASRUnavailable, match="ASR_LOCAL_DEPENDENCY_MISSING"):
        asr.transcribe_audio(audio, local_settings(tmp_path))

    monkeypatch.setattr(
        asr.importlib,
        "import_module",
        lambda _name: SimpleNamespace(transcribe=lambda *_args, **_kwargs: {"text": 123}),
    )
    with pytest.raises(asr.ASRError, match="ASR_INVALID_RESPONSE"):
        asr.transcribe_audio(audio, local_settings(tmp_path))


def test_asr_language_and_provider_configuration() -> None:
    settings = Settings(
        _env_file=None,
        asr_provider="local",
        asr_local_model="  custom-model  ",
        asr_local_model_dir="  /tmp/models  ",
        asr_language="   ",
    )
    assert settings.asr_local_model == "custom-model"
    assert settings.asr_local_model_dir == "/tmp/models"
    assert settings.asr_language is None
    assert Settings(_env_file=None, asr_language="auto").asr_language is None
