import logging
import signal
import threading
import time

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.session import SessionLocal
from app.services.media.assistance import process_assistance_job
from app.services.media.covers import process_cover_job
from app.services.media.metadata import process_metadata_job
from app.services.media.transcription import process_transcription_job
from app.services.media_queue import claim_job, fail_job, is_sensitive_job
from app.services.object_cleanup import cleanup_expired_uploads, cleanup_orphan_objects
from app.services.worker_heartbeat import clear_heartbeat, write_heartbeat

logger = logging.getLogger(__name__)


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

                job = claim_job(db, settings)
                if job is None:
                    write_heartbeat(settings)
                    stop_event.wait(settings.worker_poll_interval_seconds)
                    continue
                write_heartbeat(settings, active_job_id=job.id)
                if is_sensitive_job(db, job):
                    fail_job(db, job.id, "SENSITIVE_AI_FORBIDDEN", permanent=True)
                    write_heartbeat(settings)
                    continue
                if job.type == "VIDEO_METADATA":
                    process_metadata_job(db, settings, job)
                    write_heartbeat(settings)
                    continue
                if job.type == "COVER_EXTRACT":
                    process_cover_job(db, settings, job)
                    write_heartbeat(settings)
                    continue
                if job.type == "ASR":
                    process_transcription_job(db, settings, job)
                    write_heartbeat(settings)
                    continue
                if job.type == "LEARNING_ASSIST":
                    process_assistance_job(db, settings, job)
                    write_heartbeat(settings)
                    continue
                fail_job(db, job.id, "PROCESSOR_NOT_REGISTERED", permanent=True)
                write_heartbeat(settings)
    finally:
        write_heartbeat(settings, status="STOPPED")
        clear_heartbeat(settings)
        logger.info("worker_stopped")


if __name__ == "__main__":
    main()
