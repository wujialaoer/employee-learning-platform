"""Worker 音频提取工具。"""

from __future__ import annotations

import subprocess
from pathlib import Path


class AudioExtractionError(RuntimeError):
    pass


def extract_audio(video_path: Path, audio_path: Path, *, timeout_seconds: int = 300) -> None:
    try:
        result = subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(video_path),
                "-vn",
                "-ac",
                "1",
                "-ar",
                "16000",
                "-c:a",
                "pcm_s16le",
                str(audio_path),
            ],
            capture_output=True,
            timeout=timeout_seconds,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise AudioExtractionError("AUDIO_EXTRACTION_FAILED") from exc
    if result.returncode != 0 or not audio_path.exists():
        raise AudioExtractionError("AUDIO_EXTRACTION_FAILED")
