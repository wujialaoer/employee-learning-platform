"""课程审核、下架与重新上架请求 DTO。"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class StrictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SubmitCourseRequest(StrictRequest):
    version: int = Field(ge=0)


class CourseAuditDecisionRequest(StrictRequest):
    action: Literal["APPROVE", "REJECT"]
    reason: str = Field(default="", max_length=1000)
    version: int = Field(ge=0)


class CourseStatusRequest(StrictRequest):
    action: Literal["OFFLINE", "REPUBLISH"]
    reason: str = Field(default="", max_length=1000)
    version: int = Field(ge=0)
