"""P0-08D 音频转换、ASR 适配、清洗分段与失败降级测试。"""

from __future__ import annotations

import json
import shutil
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from threading import Event, Thread

import httpx
import pytest
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.services.media import transcription as transcription_service
from app.services.media.audio import extract_audio
from app.services.media.transcription import (
    _clamp_segments,
    clean_and_segment,
    process_transcription_job,
)
from app.services.media_queue import claim_job
from app.services.providers import asr as asr_provider
from tests.test_courses_support import (
    LECTURER_A,
    isolated_database,
    isolated_engine,
    seed_category,
    seed_course,
    seed_media_job,
    user_id_of,
)


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    with isolated_engine() as instance:
        yield instance


@pytest.fixture
def database(engine: Engine) -> Iterator[sessionmaker[Session]]:
    with isolated_database(engine) as factory:
        yield factory


@pytest.fixture
def db(database: sessionmaker[Session]) -> Iterator[Session]:
    with database() as session:
        yield session


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        app_env="test",
        worker_temp_dir=str(tmp_path / "worker"),
        asr_enabled=True,
        asr_base_url="https://asr.example.test/v1",
        asr_api_key="test-key",
        asr_model="test-model",
        asr_timeout_seconds=1,
        minio_bucket="test-bucket",
        minio_access_key="test-access",
        minio_secret_key="test-secret",
    )


def response_context(response: httpx.Response):
    @contextmanager
    def opened():
        try:
            yield response
        finally:
            response.close()

    return opened()


@pytest.fixture(scope="session")
def sample_video(tmp_path_factory: pytest.TempPathFactory) -> Path:
    if shutil.which("ffmpeg") is None:
        pytest.skip("ffmpeg not installed")
    path = tmp_path_factory.mktemp("asr-media") / "sample.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=green:s=320x240:d=1",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=1000:duration=1",
            "-shortest",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            str(path),
        ],
        check=True,
        capture_output=True,
    )
    return path


def seed_ready_course(db: Session) -> dict[str, str]:
    seeded = seed_course(
        db,
        lecturer_id=user_id_of(db, LECTURER_A),
        category_id=seed_category(db),
        with_curriculum=True,
    )
    return {"courseId": seeded["courseId"], "videoId": seeded["videoId"]}


def test_clamp_segments_to_video_duration() -> None:
    segments = [
        asr_provider.TranscriptSegment("正常", 1.0, 3.0),
        asr_provider.TranscriptSegment("越界", 280.0, 289.0),
        asr_provider.TranscriptSegment("完全越界", 290.0, 300.0),
    ]
    clamped = _clamp_segments(segments, 284.0)
    assert clamped[0].start_sec == 1.0
    assert clamped[0].end_sec == 3.0
    assert clamped[1].start_sec == 280.0
    assert clamped[1].end_sec == 284.0
    assert clamped[2].start_sec is None
    assert clamped[2].end_sec is None


def test_clean_and_segment_preserves_text_and_bounds_segments() -> None:
    segments = clean_and_segment("第一句。  第二句！\n第三句？", max_chars=8)
    assert segments == ["第一句。", "第二句！", "第三句？"]
    long = clean_and_segment("一二三四五六七八九十一二三四五", max_chars=5)
    assert long == ["一二三四五", "六七八九十", "一二三四五"]


def test_real_ffmpeg_extracts_16k_mono_wav(sample_video: Path, tmp_path: Path) -> None:
    output = tmp_path / "audio.wav"
    extract_audio(sample_video, output)
    assert output.exists() and output.stat().st_size > 0
    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "stream=sample_rate,channels",
            "-of",
            "json",
            str(output),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    stream = json.loads(result.stdout)["streams"][0]
    assert stream["sample_rate"] == "16000"
    assert stream["channels"] == 1


def test_asr_adapter_disabled_and_success(
    settings: Settings,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    audio = tmp_path / "audio.wav"
    audio.write_bytes(b"audio")
    disabled = Settings(app_env="test", asr_enabled=False)
    with pytest.raises(asr_provider.ASRUnavailable):
        asr_provider.transcribe_audio(audio, disabled)

    monkeypatch.setattr(
        asr_provider.httpx,
        "stream",
        lambda *_args, **_kwargs: response_context(
            httpx.Response(
                200,
                json={"text": "识别文本"},
                request=httpx.Request("POST", "https://asr.example.test/v1/audio/transcriptions"),
            )
        ),
    )
    assert asr_provider.transcribe_audio(audio, settings) == "识别文本"


def test_asr_adapter_retries_rate_limit_and_timeout(
    settings: Settings,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    audio = tmp_path / "audio.wav"
    audio.write_bytes(b"audio")
    monkeypatch.setattr(asr_provider.time, "sleep", lambda _seconds: None)
    calls = 0

    def rate_limited(*_args, **_kwargs):
        nonlocal calls
        calls += 1
        return httpx.Response(
            200 if calls == 3 else 429,
            json={"text": "成功"} if calls == 3 else {},
            request=httpx.Request("POST", "https://asr.example.test/v1/audio/transcriptions"),
        )

    def stream(_method, _url, **kwargs):
        return response_context(rate_limited(_url, **kwargs))

    monkeypatch.setattr(asr_provider.httpx, "stream", stream)
    assert asr_provider.transcribe_audio(audio, settings) == "成功"
    assert calls == 3

    def timeout(*_args, **_kwargs):
        raise httpx.ReadTimeout("timeout")

    monkeypatch.setattr(asr_provider.httpx, "stream", timeout)
    with pytest.raises(asr_provider.ASRTimeout):
        asr_provider.transcribe_audio(audio, settings)


def test_asr_adapter_streams_with_a_hard_response_limit(
    settings: Settings,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    audio = tmp_path / "audio.wav"
    audio.write_bytes(b"audio")

    class StreamResponse:
        status_code = 200
        headers = {}

        def __init__(self) -> None:
            self.closed = False
            self.chunk_sizes: list[int] = []

        def iter_bytes(self, *, chunk_size: int):
            self.chunk_sizes.append(chunk_size)
            yield b"12345678"
            yield b"abcdefgh"

        def close(self) -> None:
            self.closed = True

    response = StreamResponse()
    monkeypatch.setattr(asr_provider, "MAX_RESPONSE_BYTES", 10)
    monkeypatch.setattr(
        asr_provider.httpx,
        "stream",
        lambda *_args, **_kwargs: response_context(response),
    )

    with pytest.raises(asr_provider.ASRError, match="ASR_INVALID_RESPONSE"):
        asr_provider.transcribe_audio(audio, settings)
    assert response.closed is True
    assert response.chunk_sizes == [8 * 1024]


def test_transcription_writes_derived_json_and_keeps_video_ready(
    db: Session,
    settings: Settings,
    sample_video: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seeded = seed_ready_course(db)
    job_id = seed_media_job(
        db,
        course_id=seeded["courseId"],
        job_type="ASR",
        video_id=seeded["videoId"],
    )
    monkeypatch.setattr(
        transcription_service,
        "download_object",
        lambda *_args, destination, **_kwargs: shutil.copyfile(sample_video, destination),
    )
    monkeypatch.setattr(
        transcription_service,
        "transcribe_audio_segments",
        lambda *_args: [
            asr_provider.TranscriptSegment("第一句。 第二句！", 0.0, 2.5),
        ],
    )

    class FakeS3:
        def __init__(self) -> None:
            self.payload = b""

        def put_object(self, *, Bucket: str, Key: str, Body: bytes, ContentType: str) -> None:
            assert Bucket == "test-bucket"
            assert Key == f"derived/{seeded['courseId']}/{seeded['videoId']}/transcript.json"
            assert ContentType == "application/json"
            self.payload = Body

    fake = FakeS3()
    monkeypatch.setattr(transcription_service, "_client", lambda _settings: fake)
    job = claim_job(db, settings)
    assert job is not None and job.id == job_id
    process_transcription_job(db, settings, job)

    payload = json.loads(fake.payload)
    assert payload["segments"] == [
        {"text": "第一句。 第二句！", "startSec": 0.0, "endSec": 2.5}
    ]
    assert payload["videoId"] == seeded["videoId"]
    assert (
        db.execute(
            text("SELECT status FROM media_jobs WHERE id = :job_id"), {"job_id": job_id}
        ).scalar_one()
        == "SUCCEEDED"
    )
    assert (
        db.execute(
            text("SELECT status FROM videos WHERE id = :video_id"), {"video_id": seeded["videoId"]}
        ).scalar_one()
        == "READY"
    )
    assert list(Path(settings.worker_temp_dir).iterdir()) == []


def test_transcription_holds_course_lock_across_provider_call(
    db: Session,
    settings: Settings,
    sample_video: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seeded = seed_ready_course(db)
    seed_media_job(
        db,
        course_id=seeded["courseId"],
        job_type="ASR",
        video_id=seeded["videoId"],
    )
    monkeypatch.setattr(
        transcription_service,
        "download_object",
        lambda *_args, destination, **_kwargs: shutil.copyfile(sample_video, destination),
    )

    class FakeS3:
        def put_object(self, **_kwargs) -> None:
            return None

    monkeypatch.setattr(transcription_service, "_client", lambda _settings: FakeS3())
    acquired = Event()
    errors: list[BaseException] = []
    contenders: list[Thread] = []

    def provider(_audio, _settings):
        def contend_course_lock() -> None:
            try:
                with Session(db.get_bind()) as other:
                    other.execute(
                        text("SELECT sensitivity FROM courses WHERE id = :id FOR UPDATE"),
                        {"id": seeded["courseId"]},
                    ).scalar_one()
                    acquired.set()
            except BaseException as exc:  # pragma: no cover - 线程断言失败时带回主线程
                errors.append(exc)

        thread = Thread(target=contend_course_lock)
        contenders.append(thread)
        thread.start()
        assert not acquired.wait(0.2)
        return [asr_provider.TranscriptSegment("转写")]

    monkeypatch.setattr(transcription_service, "transcribe_audio_segments", provider)
    job = claim_job(db, settings)
    assert job is not None
    process_transcription_job(db, settings, job)

    assert acquired.wait(2)
    for thread in contenders:
        thread.join(timeout=2)
        assert not thread.is_alive()
    assert errors == []
    assert (
        db.execute(
            text("SELECT status FROM media_jobs WHERE id = :job_id"), {"job_id": job.id}
        ).scalar_one()
        == "SUCCEEDED"
    )


def test_sensitive_course_is_blocked_before_provider_and_object_write(
    db: Session,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seeded = seed_ready_course(db)
    job_id = seed_media_job(
        db,
        course_id=seeded["courseId"],
        job_type="ASR",
        video_id=seeded["videoId"],
    )
    monkeypatch.setattr(transcription_service, "is_sensitive_job", lambda *_args: True)
    monkeypatch.setattr(
        transcription_service,
        "transcribe_audio_segments",
        lambda *_args: (_ for _ in ()).throw(AssertionError("must not call")),
    )
    job = claim_job(db, settings)
    assert job is not None and job.id == job_id
    process_transcription_job(db, settings, job)
    assert (
        db.execute(
            text("SELECT status FROM media_jobs WHERE id = :job_id"), {"job_id": job_id}
        ).scalar_one()
        == "FAILED"
    )


def test_asr_failure_retries_without_changing_ready_video(
    db: Session,
    settings: Settings,
    sample_video: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seeded = seed_ready_course(db)
    job_id = seed_media_job(
        db,
        course_id=seeded["courseId"],
        job_type="ASR",
        video_id=seeded["videoId"],
    )
    monkeypatch.setattr(
        transcription_service,
        "download_object",
        lambda *_args, destination, **_kwargs: shutil.copyfile(sample_video, destination),
    )
    # ASR_REQUEST_REJECTED 视为远端瞬时错误，保留有界重试语义（D-045 M13）。
    monkeypatch.setattr(
        transcription_service,
        "transcribe_audio_segments",
        lambda *_args: (_ for _ in ()).throw(asr_provider.ASRError("ASR_REQUEST_REJECTED")),
    )
    job = claim_job(db, settings)
    assert job is not None and job.id == job_id
    process_transcription_job(db, settings, job)
    assert (
        db.execute(
            text("SELECT status FROM media_jobs WHERE id = :job_id"), {"job_id": job_id}
        ).scalar_one()
        == "RETRY_WAIT"
    )
    assert (
        db.execute(
            text("SELECT status FROM videos WHERE id = :video_id"), {"video_id": seeded["videoId"]}
        ).scalar_one()
        == "READY"
    )
    assert list(Path(settings.worker_temp_dir).iterdir()) == []


def test_deterministic_asr_input_error_fails_permanently(
    db: Session,
    settings: Settings,
    sample_video: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """D-045 M13：确定性 ASR 输入错误（如音频超上限）应直接终态，不再消耗重试。"""
    seeded = seed_ready_course(db)
    job_id = seed_media_job(
        db,
        course_id=seeded["courseId"],
        job_type="ASR",
        video_id=seeded["videoId"],
    )
    monkeypatch.setattr(
        transcription_service,
        "download_object",
        lambda *_args, destination, **_kwargs: shutil.copyfile(sample_video, destination),
    )
    monkeypatch.setattr(
        transcription_service,
        "transcribe_audio_segments",
        lambda *_args: (_ for _ in ()).throw(asr_provider.ASRError("ASR_INPUT_SIZE_INVALID")),
    )
    job = claim_job(db, settings)
    assert job is not None and job.id == job_id
    process_transcription_job(db, settings, job)
    assert (
        db.execute(
            text("SELECT status FROM media_jobs WHERE id = :job_id"), {"job_id": job_id}
        ).scalar_one()
        == "FAILED"
    )
    assert (
        db.execute(
            text("SELECT last_error FROM media_jobs WHERE id = :job_id"), {"job_id": job_id}
        ).scalar_one()
        == "ASR_INPUT_SIZE_INVALID"
    )
    assert (
        db.execute(
            text("SELECT status FROM videos WHERE id = :video_id"), {"video_id": seeded["videoId"]}
        ).scalar_one()
        == "READY"
    )
