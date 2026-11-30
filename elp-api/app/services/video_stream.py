"""MinIO 私有视频的单段 Range 流式读取。"""

from __future__ import annotations

from dataclasses import dataclass
from io import RawIOBase
from typing import IO, Any, cast

import boto3
from botocore.client import ClientError
from botocore.config import Config
from botocore.response import StreamingBody

from app.core.config import Settings
from app.models.video import Video
from app.services.range_parser import ByteRange, InvalidRange, parse_range
from app.services.session import AuthError

_DISCARD_CHUNK_SIZE = 64 * 1024


class RangeNotSatisfiable(Exception):
    def __init__(self, total_size: int) -> None:
        super().__init__("Range not satisfiable")
        self.total_size = total_size


@dataclass(frozen=True)
class VideoStream:
    body: StreamingBody
    status_code: int
    headers: dict[str, str]


class _BoundedBody(RawIOBase):
    """即使上游忽略 Range，也只向客户端暴露请求的字节区间。"""

    def __init__(self, source: StreamingBody, length: int) -> None:
        self.source = source
        self.remaining = length

    def read(self, size: int = -1) -> bytes:
        if self.remaining <= 0:
            self.close()
            return b""
        amount = self.remaining if size is None or size < 0 else min(size, self.remaining)
        data = self.source.read(amount)
        self.remaining -= len(data)
        if self.remaining <= 0:
            self.close()
        return data

    def close(self) -> None:
        try:
            self.source.close()
        finally:
            super().close()


def _discard(source: StreamingBody, length: int) -> None:
    remaining = length
    try:
        while remaining:
            chunk = source.read(min(remaining, _DISCARD_CHUNK_SIZE))
            if not chunk:
                raise AuthError(500, "INTERNAL_ERROR", "Video object changed while streaming")
            remaining -= len(chunk)
    except Exception:
        source.close()
        raise


def _client(settings: Settings) -> Any:
    return boto3.client(
        "s3",
        endpoint_url=settings.minio_internal_endpoint,
        aws_access_key_id=settings.minio_access_key,
        aws_secret_access_key=settings.minio_secret_key,
        region_name=settings.minio_region,
        config=Config(signature_version="s3v4"),
    )


def _etag(video: Video) -> str:
    return f'"video-{video.id}-v{int(video.version)}"'


def open_video_stream(
    settings: Settings,
    video: Video,
    *,
    range_header: str | None,
    if_range: str | None,
) -> VideoStream:
    client = _client(settings)
    try:
        head = client.head_object(Bucket=settings.minio_bucket, Key=video.object_key)
    except ClientError as exc:
        code = str(exc.response.get("Error", {}).get("Code", ""))
        if code in {"404", "NoSuchKey", "NotFound"}:
            raise AuthError(404, "NOT_FOUND", "Video object not found") from exc
        raise
    total_size = int(head["ContentLength"])
    etag = _etag(video)
    try:
        selected: ByteRange | None = parse_range(
            range_header, total_size, if_range=if_range, etag=etag
        )
    except InvalidRange as exc:
        raise RangeNotSatisfiable(total_size) from exc

    request: dict[str, Any] = {"Bucket": settings.minio_bucket, "Key": video.object_key}
    if selected is not None:
        request["Range"] = selected.header
    try:
        response = client.get_object(**request)
    except ClientError as exc:
        code = str(exc.response.get("Error", {}).get("Code", ""))
        if code in {"InvalidRange", "416"}:
            raise RangeNotSatisfiable(total_size) from exc
        if code in {"404", "NoSuchKey", "NotFound"}:
            raise AuthError(404, "NOT_FOUND", "Video object not found") from exc
        raise

    body = response["Body"]
    try:
        content_length = int(response["ContentLength"])
        if selected is not None:
            expected = selected.end - selected.start + 1
            expected_range = f"bytes {selected.start}-{selected.end}/{total_size}"
            reported_range = response.get("ContentRange")
            if reported_range not in {None, expected_range}:
                raise AuthError(500, "INTERNAL_ERROR", "Video object changed while streaming")
            if content_length == total_size and expected < total_size:
                _discard(body, selected.start)
            elif content_length != expected:
                raise AuthError(500, "INTERNAL_ERROR", "Video object changed while streaming")
            body = StreamingBody(cast("IO[bytes]", _BoundedBody(body, expected)), expected)
            content_length = expected
    except Exception:
        body.close()
        raise

    headers = {
        "Accept-Ranges": "bytes",
        "Content-Length": str(content_length),
        "Content-Type": "video/mp4",
        "ETag": etag,
        "Cache-Control": "private, no-cache",
    }
    if selected is not None:
        headers["Content-Range"] = f"bytes {selected.start}-{selected.end}/{total_size}"
    return VideoStream(
        body=body,
        status_code=206 if selected is not None else 200,
        headers=headers,
    )
