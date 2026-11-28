"""Worker FFprobe/FFmpeg 与对象流式下载工具。"""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import boto3
from botocore.config import Config

from app.core.config import Settings


class MediaMetadataError(RuntimeError):
    pass


@dataclass(frozen=True)
class VideoMetadata:
    durationSec: int
    width: int
    height: int
    codec: str


def download_object(settings: Settings, *, key: str, destination: Path) -> None:
    client = boto3.client(
        "s3",
        endpoint_url=settings.minio_internal_endpoint,
        aws_access_key_id=settings.minio_access_key,
        aws_secret_access_key=settings.minio_secret_key,
        region_name=settings.minio_region,
        config=Config(signature_version="s3v4"),
    )
    response = client.get_object(Bucket=settings.minio_bucket, Key=key)
    body = response["Body"]
    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        with destination.open("wb") as output:
            for chunk in body.iter_chunks(chunk_size=1024 * 1024):
                output.write(chunk)
    finally:
        body.close()


def probe_video(path: Path, *, timeout_seconds: int = 120) -> VideoMetadata:
    try:
        result = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration:stream=codec_type,width,height,codec_name",
                "-of",
                "json",
                str(path),
            ],
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise MediaMetadataError("FFPROBE_UNAVAILABLE") from exc
    if result.returncode != 0:
        raise MediaMetadataError("VIDEO_METADATA_INVALID")
    try:
        payload: dict[str, Any] = json.loads(result.stdout)
        stream = next(
            item for item in payload.get("streams", []) if item.get("codec_type") == "video"
        )
        duration = int(float(payload["format"]["duration"]))
        width = int(stream["width"])
        height = int(stream["height"])
        codec = str(stream["codec_name"])
    except (KeyError, TypeError, ValueError, StopIteration, json.JSONDecodeError) as exc:
        raise MediaMetadataError("VIDEO_METADATA_INVALID") from exc
    if duration <= 0 or width <= 0 or height <= 0:
        raise MediaMetadataError("VIDEO_METADATA_INVALID")
    return VideoMetadata(durationSec=duration, width=width, height=height, codec=codec)
