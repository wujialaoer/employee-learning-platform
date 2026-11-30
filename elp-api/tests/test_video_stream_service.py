"""视频流服务的 botocore Stubber 测试。"""

from __future__ import annotations

from io import BytesIO

import pytest
from botocore.response import StreamingBody
from botocore.stub import Stubber

from app.core.config import Settings
from app.models.video import Video
from app.services import video_stream as service
from app.services.session import AuthError
from app.services.video_stream import RangeNotSatisfiable, open_video_stream


def settings() -> Settings:
    return Settings(
        minio_internal_endpoint="http://minio:9000",
        minio_public_endpoint="http://localhost:9000",
        minio_bucket="test-bucket",
        minio_access_key="test-access",
        minio_secret_key="test-secret",
    )


def video() -> Video:
    return Video(
        id="10000000-0000-4000-8000-000000000001",
        version=3,
        object_key="raw/test/video.mp4",
    )


def test_full_stream_uses_head_and_get_without_range(monkeypatch: pytest.MonkeyPatch) -> None:
    client = service._client(settings())
    payload = b"0123456789"
    with Stubber(client) as stubber:
        stubber.add_response(
            "head_object",
            {"ContentLength": len(payload)},
            {"Bucket": "test-bucket", "Key": "raw/test/video.mp4"},
        )
        stubber.add_response(
            "get_object",
            {"Body": StreamingBody(BytesIO(payload), len(payload)), "ContentLength": len(payload)},
            {"Bucket": "test-bucket", "Key": "raw/test/video.mp4"},
        )
        monkeypatch.setattr(service, "_client", lambda _settings: client)
        stream = open_video_stream(settings(), video(), range_header=None, if_range=None)

    assert stream.status_code == 200
    assert stream.body.read() == payload
    assert stream.headers["Content-Length"] == "10"
    assert stream.headers["Accept-Ranges"] == "bytes"
    assert stream.headers["Cache-Control"] == "private, no-cache"
    assert "Content-Range" not in stream.headers


def test_partial_stream_sends_range_and_returns_206(monkeypatch: pytest.MonkeyPatch) -> None:
    client = service._client(settings())
    with Stubber(client) as stubber:
        stubber.add_response(
            "head_object",
            {"ContentLength": 10},
            {"Bucket": "test-bucket", "Key": "raw/test/video.mp4"},
        )
        stubber.add_response(
            "get_object",
            {"Body": StreamingBody(BytesIO(b"0123456789"), 10), "ContentLength": 10},
            {"Bucket": "test-bucket", "Key": "raw/test/video.mp4", "Range": "bytes 0-2"},
        )
        monkeypatch.setattr(service, "_client", lambda _settings: client)
        stream = open_video_stream(settings(), video(), range_header="bytes=0-2", if_range=None)

    assert stream.status_code == 206
    assert stream.headers["Content-Range"] == "bytes 0-2/10"
    assert stream.headers["Content-Length"] == "3"
    assert stream.body.read() == b"012"
    assert stream.headers["ETag"] == '"video-10000000-0000-4000-8000-000000000001-v3"'


def test_nonzero_range_discards_full_object_prefix_when_upstream_ignores_range(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = service._client(settings())
    with Stubber(client) as stubber:
        stubber.add_response(
            "head_object",
            {"ContentLength": 10},
            {"Bucket": "test-bucket", "Key": "raw/test/video.mp4"},
        )
        stubber.add_response(
            "get_object",
            {"Body": StreamingBody(BytesIO(b"0123456789"), 10), "ContentLength": 10},
            {"Bucket": "test-bucket", "Key": "raw/test/video.mp4", "Range": "bytes 5-7"},
        )
        monkeypatch.setattr(service, "_client", lambda _settings: client)
        stream = open_video_stream(settings(), video(), range_header="bytes=5-7", if_range=None)

    assert stream.headers["Content-Range"] == "bytes 5-7/10"
    assert stream.headers["Content-Length"] == "3"
    assert stream.body.read() == b"567"


class TrackingBody:
    def __init__(self, payload: bytes) -> None:
        self._stream = BytesIO(payload)
        self.read_sizes: list[int] = []
        self.closed = False

    def read(self, size: int = -1) -> bytes:
        self.read_sizes.append(size)
        return self._stream.read(size)

    def close(self) -> None:
        self.closed = True
        self._stream.close()


def test_nonzero_range_discard_uses_bounded_chunks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = service._client(settings())
    payload = b"x" * 200_000
    body = TrackingBody(payload)
    with Stubber(client) as stubber:
        stubber.add_response(
            "head_object",
            {"ContentLength": len(payload)},
            {"Bucket": "test-bucket", "Key": "raw/test/video.mp4"},
        )
        stubber.add_response(
            "get_object",
            {"Body": body, "ContentLength": len(payload)},
            {"Bucket": "test-bucket", "Key": "raw/test/video.mp4", "Range": "bytes 70000-70002"},
        )
        monkeypatch.setattr(service, "_client", lambda _settings: client)
        stream = open_video_stream(
            settings(), video(), range_header="bytes=70000-70002", if_range=None
        )

    assert stream.body.read() == b"xxx"
    assert max(body.read_sizes) <= 64 * 1024
    assert body.closed is True


def test_invalid_upstream_range_closes_body(monkeypatch: pytest.MonkeyPatch) -> None:
    client = service._client(settings())
    body = TrackingBody(b"0123456789")
    with Stubber(client) as stubber:
        stubber.add_response(
            "head_object",
            {"ContentLength": 10},
            {"Bucket": "test-bucket", "Key": "raw/test/video.mp4"},
        )
        stubber.add_response(
            "get_object",
            {
                "Body": body,
                "ContentLength": 3,
                "ContentRange": "bytes 4-6/10",
            },
            {"Bucket": "test-bucket", "Key": "raw/test/video.mp4", "Range": "bytes 0-2"},
        )
        monkeypatch.setattr(service, "_client", lambda _settings: client)
        with pytest.raises(AuthError):
            open_video_stream(settings(), video(), range_header="bytes=0-2", if_range=None)

    assert body.closed is True


def test_if_range_mismatch_returns_full_stream(monkeypatch: pytest.MonkeyPatch) -> None:
    client = service._client(settings())
    payload = b"0123456789"
    with Stubber(client) as stubber:
        stubber.add_response(
            "head_object",
            {"ContentLength": 10},
            {"Bucket": "test-bucket", "Key": "raw/test/video.mp4"},
        )
        stubber.add_response(
            "get_object",
            {"Body": StreamingBody(BytesIO(payload), 10), "ContentLength": 10},
            {"Bucket": "test-bucket", "Key": "raw/test/video.mp4"},
        )
        monkeypatch.setattr(service, "_client", lambda _settings: client)
        stream = open_video_stream(
            settings(),
            video(),
            range_header="bytes=0-2",
            if_range='"old"',
        )

    assert stream.status_code == 200
    assert "Content-Range" not in stream.headers


def test_invalid_range_does_not_read_object(monkeypatch: pytest.MonkeyPatch) -> None:
    client = service._client(settings())
    with Stubber(client) as stubber:
        stubber.add_response(
            "head_object",
            {"ContentLength": 10},
            {"Bucket": "test-bucket", "Key": "raw/test/video.mp4"},
        )
        monkeypatch.setattr(service, "_client", lambda _settings: client)
        with pytest.raises(RangeNotSatisfiable) as captured:
            open_video_stream(settings(), video(), range_header="bytes=10-", if_range=None)

    assert captured.value.total_size == 10
