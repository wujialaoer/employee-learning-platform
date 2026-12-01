import logging
import signal
import threading
import time

from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.logging import configure_logging
from app.db.session import SessionLocal, is_transient_db_error
from app.models.media_job import MediaJob
from app.services.idempotency import cleanup_expired_keys
from app.services.media.assistance import process_assistance_job
from app.services.media.covers import process_cover_job
from app.services.media.metadata import process_metadata_job
from app.services.media.transcription import process_transcription_job
from app.services.media_queue import claim_job, fail_job, is_sensitive_job
from app.services.object_cleanup import cleanup_expired_uploads, cleanup_orphan_objects
from app.services.worker_heartbeat import clear_heartbeat, write_heartbeat

logger = logging.getLogger(__name__)


def run_job(db: Session, settings: Settings, job: MediaJob) -> None:
    """分发单个已领取任务；处理器内任何未捕获异常都不得穿透主循环杀死进程。

    回滚后尝试把任务收敛为可重试失败（``PROCESSOR_CRASHED``），保证其余任务
    继续消费；失败收敛自身出错时再次回滚并记录，不向外抛出。
    """
    try:
        if is_sensitive_job(db, job):
            fail_job(db, job.id, "SENSITIVE_AI_FORBIDDEN", permanent=True)
            return
        if job.type == "VIDEO_METADATA":
            process_metadata_job(db, settings, job)
        elif job.type == "COVER_EXTRACT":
            process_cover_job(db, settings, job)
        elif job.type == "ASR":
            process_transcription_job(db, settings, job)
        elif job.type == "LEARNING_ASSIST":
            process_assistance_job(db, settings, job)
        else:
            fail_job(db, job.id, "PROCESSOR_NOT_REGISTERED", permanent=True)
    except Exception:
        logger.exception("job_processor_crashed", extra={"jobId": job.id})
        db.rollback()
        try:
            fail_job(db, job.id, "PROCESSOR_CRASHED")
        except Exception:
            db.rollback()
            logger.exception("job_fail_after_crash_failed", extra={"jobId": job.id})


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    stop_event = threading.Event()

    def request_stop(_signum: int, _frame: object) -> None:
        stop_event.set()

    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)

    write_heartbeat(settings)
    logger.info(
        "worker_started",
        extra={"pollIntervalSeconds": settings.worker_poll_interval_seconds},
    )
    next_upload_cleanup = 0.0
    next_object_cleanup = 0.0
    next_idempotency_cleanup = 0.0
    try:
        while not stop_event.is_set():
            now = time.monotonic()
            with SessionLocal() as db:
                if now >= next_upload_cleanup:
                    try:
                        expired = cleanup_expired_uploads(db, settings)
                        if expired:
                            logger.warning("upload_cleanup_completed", extra={"count": expired})
                    except Exception:
                        db.rollback()
                        logger.exception("upload_cleanup_failed")
                    next_upload_cleanup = now + 3600
                if now >= next_object_cleanup:
                    try:
                        result = cleanup_orphan_objects(db, settings)
                        logger.info("object_cleanup_completed", extra=result)
                    except Exception:
                        db.rollback()
                        logger.exception("object_cleanup_failed")
                    next_object_cleanup = now + 86400
                if now >= next_idempotency_cleanup:
                    try:
                        removed = cleanup_expired_keys(db)
                        if removed:
                            logger.info("idempotency_cleanup_completed", extra={"count": removed})
                    except Exception:
                        db.rollback()
                        logger.exception("idempotency_cleanup_failed")
                    next_idempotency_cleanup = now + 86400

                try:
                    job = claim_job(db, settings)
                except DBAPIError as exc:
                    db.rollback()
                    if not is_transient_db_error(exc):
                        raise
                    original_args = getattr(exc.orig, "args", ())
                    logger.warning(
                        "job_claim_retry",
                        extra={"exceptionCode": original_args[0] if original_args else None},
                    )
                    stop_event.wait(settings.worker_poll_interval_seconds)
                    continue
                if job is None:
                    write_heartbeat(settings)
                    stop_event.wait(settings.worker_poll_interval_seconds)
                    continue
                write_heartbeat(settings, active_job_id=job.id)
                run_job(db, settings, job)
                write_heartbeat(settings)
    finally:
        write_heartbeat(settings, status="STOPPED")
        clear_heartbeat(settings)
        logger.info("worker_stopped")


if __name__ == "__main__":
    main()
