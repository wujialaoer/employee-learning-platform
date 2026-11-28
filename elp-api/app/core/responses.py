from collections.abc import Sequence
from typing import Any

from app.schemas.common import Envelope, ErrorEnvelope, ErrorItem


def success_response[T](data: T, request_id: str) -> Envelope[T]:
    return Envelope(data=data, requestId=request_id)


def error_response(
    code: str,
    message: str,
    request_id: str,
    errors: Sequence[ErrorItem] | None = None,
    data: Any | None = None,
) -> ErrorEnvelope:
    return ErrorEnvelope(
        code=code,
        message=message,
        data=data,
        errors=list(errors) if errors is not None else None,
        requestId=request_id,
    )
