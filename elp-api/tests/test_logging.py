import json
import logging
import sys

from app.core.logging import JsonFormatter


def test_json_formatter_keeps_safe_structured_fields_and_redacts_secrets() -> None:
    record = logging.LogRecord(
        name="app.services.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="operation_completed",
        args=(),
        exc_info=None,
    )
    record.courseId = "course-1"
    record.detail = {"action": "APPROVE", "password": "secret", "nested": {"csrfToken": "token"}}
    record.endpoint = "https://internal.example/private"

    payload = json.loads(JsonFormatter().format(record))

    assert payload["courseId"] == "course-1"
    assert payload["detail"]["action"] == "APPROVE"
    assert payload["detail"]["password"] == "[REDACTED]"
    assert payload["detail"]["nested"]["csrfToken"] == "[REDACTED]"
    assert payload["endpoint"] == "[URL]"
    assert "secret" not in json.dumps(payload)


def test_json_formatter_redacts_sensitive_message_content() -> None:
    record = logging.LogRecord(
        name="httpx",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="request https://internal.example/path?token=secret-value password=abc",
        args=(),
        exc_info=None,
    )

    payload = json.loads(JsonFormatter().format(record))

    assert "secret-value" not in payload["message"]
    assert "password=abc" not in payload["message"]
    assert "[REDACTED]" in payload["message"]
    assert "[URL]" in payload["message"]


def test_json_formatter_omits_traceback_and_keeps_exception_type() -> None:
    try:
        raise ValueError("sensitive failure")
    except ValueError:
        record = logging.LogRecord(
            name="app.services.test",
            level=logging.ERROR,
            pathname=__file__,
            lineno=1,
            msg="operation_failed",
            args=(),
            exc_info=sys.exc_info(),
        )

    payload = json.loads(JsonFormatter().format(record))

    assert payload["exceptionType"] == "ValueError"
    assert "exceptionMessage" not in payload
    assert "Traceback" not in json.dumps(payload)
    assert "exception" not in payload
