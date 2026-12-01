import json
import logging
import re
from datetime import UTC, datetime
from typing import Any

_STANDARD_FIELDS = set(logging.makeLogRecord({}).__dict__) | {"message", "asctime"}
_SENSITIVE_KEY_PARTS = (
    "password",
    "token",
    "secret",
    "authorization",
    "cookie",
    "csrf",
    "sessionkey",
    "sessionid",
    "phone",
    "email",
    "apikey",
    "accesskey",
    "sql",
)
_URL_PATTERN = re.compile(r"https?://[^\s]+")
_SENSITIVE_TEXT_PATTERNS = (
    re.compile(r"(?i)(password|token|secret|csrf|sessionkey|apikey)(\s*[=:]\s*)[^&\s]+"),
    re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._~+/=-]+"),
    # 封面路径本身携带无有效期的 AEAD 令牌，请求日志按前缀脱敏。
    re.compile(r"(cov2_)[A-Za-z0-9_-]+"),
)


def _safe_text(value: str) -> str:
    for pattern in _SENSITIVE_TEXT_PATTERNS:
        value = pattern.sub(
            lambda match: (
                f"{match.group(1)}{match.group(2)}[REDACTED]"
                if match.lastindex and match.lastindex >= 2
                else f"{match.group(1)}[REDACTED]"
            ),
            value,
        )
    return _URL_PATTERN.sub("[URL]", value)[:1000]


def _safe_value(key: str, value: Any) -> Any:
    normalized = key.replace("_", "").lower()
    if any(part in normalized for part in _SENSITIVE_KEY_PARTS):
        return "[REDACTED]"
    if isinstance(value, dict):
        return {
            str(item_key): _safe_value(str(item_key), item_value)
            for item_key, item_value in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [_safe_value(key, item) for item in value]
    if isinstance(value, str):
        return _safe_text(value)
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)[:1000]


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": _safe_text(record.getMessage()),
        }
        for key, value in record.__dict__.items():
            if key in _STANDARD_FIELDS or key.startswith("_"):
                continue
            payload[key] = _safe_value(key, value)
        if record.exc_info:
            # 异常文本可能包含 SQL 绑定参数或 Provider 内部地址，只保留类型供排障。
            exception_type = record.exc_info[0]
            payload["exceptionType"] = exception_type.__name__ if exception_type else "UnknownError"
        return json.dumps(payload, ensure_ascii=False)


def configure_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level.upper())
    for logger_name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        uvicorn_logger = logging.getLogger(logger_name)
        uvicorn_logger.handlers.clear()
        uvicorn_logger.addHandler(handler)
        uvicorn_logger.propagate = False
