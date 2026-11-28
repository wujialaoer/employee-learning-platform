from typing import Any, Literal

from pydantic import BaseModel


class Envelope[T](BaseModel):
    code: Literal["OK"] = "OK"
    message: str = "success"
    data: T
    requestId: str


class ErrorItem(BaseModel):
    field: str | None = None
    message: str


class ErrorEnvelope(BaseModel):
    code: str
    message: str
    data: Any | None = None
    errors: list[ErrorItem] | None = None
    requestId: str


class HealthData(BaseModel):
    status: Literal["UP", "DOWN"]
    database: Literal["UP", "DOWN"]
    objectStorage: Literal["UP", "DOWN"]


class HealthErrorEnvelope(BaseModel):
    code: Literal["SERVICE_UNAVAILABLE"] = "SERVICE_UNAVAILABLE"
    message: str
    data: HealthData
    requestId: str
