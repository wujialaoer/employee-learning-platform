"""单学员跨课程统计明细 DTO。"""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.statistics import LecturerRef


class LearnerDetailQuery(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    date_from: date | None = Field(default=None, alias="dateFrom")
    date_to: date | None = Field(default=None, alias="dateTo")
    course_id: str | None = Field(default=None, alias="courseId")
    category_id: str | None = Field(default=None, alias="categoryId")
    status: Literal["NOT_STARTED", "IN_PROGRESS", "COMPLETED"] | None = None
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100, alias="pageSize")

    @model_validator(mode="after")
    def validate_dates(self) -> LearnerDetailQuery:
        if (
            self.date_from is not None
            and self.date_to is not None
            and self.date_from > self.date_to
        ):
            raise ValueError("dateFrom must not be after dateTo")
        return self


class LearnerIdentity(BaseModel):
    id: str
    username: str
    displayName: str


class LearnerCourseRecord(BaseModel):
    courseId: str
    courseTitle: str
    lecturer: LecturerRef
    status: Literal["NOT_STARTED", "IN_PROGRESS", "COMPLETED"]
    completedVideoCount: int
    totalVideoCount: int
    lastLearnedAt: datetime | None
    startedAt: datetime | None
    completedAt: datetime | None


class LearnerDetailData(BaseModel):
    learner: LearnerIdentity
    scope: Literal["OWN_COURSES", "ALL_COURSES"]
    items: list[LearnerCourseRecord]
    total: int
    page: int
    pageSize: int
    totalPages: int
