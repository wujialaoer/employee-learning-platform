"""Worker 应用级心跳文件。"""

from __future__ import annotations

import json
import os
from datetime import UTC
from pathlib import Path

from app.core.config import Settings
from app.core.security import utc_now


def _path(settings: Settings) -> Path:
    return Path(settings.worker_temp_dir) / "heartbeat.json"


def write_heartbeat(
    settings: Settings, *, status: str = "RUNNING", active_job_id: str | None = None
) -> None:
    path = _path(settings)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "status": status,
        "pid": os.getpid(),
        "timestamp": utc_now().replace(tzinfo=UTC).isoformat().replace("+00:00", "Z"),
        "activeJobId": active_job_id,
    }
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    temporary.replace(path)


def clear_heartbeat(settings: Settings) -> None:
    _path(settings).unlink(missing_ok=True)
