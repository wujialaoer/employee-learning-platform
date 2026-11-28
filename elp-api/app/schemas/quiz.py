"""P1-03 测验请求与响应 DTO（API 设计 §13）。

学员 DTO 与管理端 DTO 严格分离：学员题目只暴露选项 ID/文本，结果只暴露得分、本人所选
选项和每题得分。任何学员模型均不含 correct、correctOptionIds、isCorrect 或解析字段。
"""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

QuizQuestionType = Literal["SINGLE_CHOICE", "MULTIPLE_CHOICE", "TRUE_FALSE"]
QuizAttemptStatus = Literal["STARTED", "IN_PROGRESS", "SUBMITTED"]
QuizAvailableAction = Literal["START", "VIEW_RESULT", "RETAKE"]
QuizStatisticsSort = Literal["latestSubmittedAt", "attemptCount", "latestScore", "displayName"]


class QuizOptionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1, max_length=1000)
    correct: bool

    @field_validator("text", mode="before")
    @classmethod
    def normalize_text(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class QuizQuestionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: QuizQuestionType
    stem: str = Field(min_length=1, max_length=5000)
    score: int = Field(gt=0)
    sortOrder: int
    options: list[QuizOptionInput] = Field(min_length=2)

    @field_validator("stem", mode="before")
    @classmethod
    def normalize_stem(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value

    @model_validator(mode="after")
    def validate_answer_shape(self) -> QuizQuestionInput:
        validate_question_options(self.type, self.options)
        return self


class UpdateQuizQuestionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: int = Field(ge=0)
    type: QuizQuestionType | None = None
    stem: str | None = Field(default=None, min_length=1, max_length=5000)
    score: int | None = Field(default=None, gt=0)
    sortOrder: int | None = None
    options: list[QuizOptionInput] | None = Field(default=None, min_length=2)

    @field_validator("stem", mode="before")
    @classmethod
    def normalize_stem(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value

    @model_validator(mode="after")
    def require_change(self) -> UpdateQuizQuestionRequest:
        if all(
            value is None
            for value in (self.type, self.stem, self.score, self.sortOrder, self.options)
        ):
            raise ValueError("At least one question field is required")
        return self


class UpsertQuizRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    version: int = Field(ge=0)

    @field_validator("title", mode="before")
    @classmethod
    def normalize_title(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value

    @field_validator("description", mode="before")
    @classmethod
    def normalize_description(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip() or None
        return value


def validate_question_options(
    question_type: QuizQuestionType, options: list[QuizOptionInput]
) -> None:
    """按 API §13.8 校验正确答案数量与判断题选项语义。"""
    correct_count = sum(option.correct for option in options)
    if question_type == "SINGLE_CHOICE" and correct_count != 1:
        raise ValueError("Single-choice questions require exactly one correct option")
    if question_type == "MULTIPLE_CHOICE" and correct_count < 1:
        raise ValueError("Multiple-choice questions require at least one correct option")
    if question_type == "TRUE_FALSE":
        if len(options) != 2 or {option.text for option in options} != {"正确", "错误"}:
            raise ValueError("True/false questions require the options 正确 and 错误")
        if correct_count != 1:
            raise ValueError("True/false questions require exactly one correct option")


class ManagementQuizOption(BaseModel):
    id: str
    text: str
    correct: bool
    sortOrder: int


class ManagementQuizQuestion(BaseModel):
    id: str
    type: QuizQuestionType
    stem: str
    score: int
    sortOrder: int
    version: int
    options: list[ManagementQuizOption]


class ManagementQuizData(BaseModel):
    id: str
    courseId: str
    enabled: bool
    title: str
    description: str | None
    version: int
    questionCount: int
    totalScore: int
    questions: list[ManagementQuizQuestion]


class LearnerQuizOption(BaseModel):
    id: str
    text: str


class LearnerQuizQuestion(BaseModel):
    id: str
    type: QuizQuestionType
    stem: str
    score: int
    sortOrder: int
    options: list[LearnerQuizOption]


class LearnerQuizSummary(BaseModel):
    title: str
    description: str | None
    questionCount: int
    totalScore: int


class LearnerQuizAnswer(BaseModel):
    questionId: str
    optionIds: list[str]


class QuizAttemptData(BaseModel):
    attemptId: str
    status: QuizAttemptStatus
    version: int
    startedAt: str
    quiz: LearnerQuizSummary
    questions: list[LearnerQuizQuestion]
    answers: list[LearnerQuizAnswer]
    answeredCount: int


class QuizAnswerInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    questionId: str = Field(min_length=1, max_length=36)
    optionIds: list[str] = Field(default_factory=list)


class SaveQuizAnswersRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: int = Field(ge=0)
    answers: list[QuizAnswerInput]


class SubmitQuizAttemptRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: int = Field(ge=0)


class QuizLatestAttempt(BaseModel):
    id: str
    score: int
    totalScore: int
    submittedAt: str


class AvailableQuizItem(BaseModel):
    course: dict[str, str]
    quiz: dict[str, str | int]
    answered: bool
    latestAttempt: QuizLatestAttempt | None
    action: QuizAvailableAction


class AvailableQuizData(BaseModel):
    items: list[AvailableQuizItem]
    total: int
    page: int
    pageSize: int
    totalPages: int


class QuizAvailableQuery(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    keyword: str | None = Field(default=None, max_length=100)
    courseId: str | None = Field(default=None, max_length=36)
    answered: bool | None = None
    page: int = Field(default=1, ge=1)
    pageSize: int = Field(default=20, ge=1, le=100)

    @field_validator("keyword", "courseId", mode="before")
    @classmethod
    def normalize_optional_text(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip() or None
        return value


class QuizQuestionTypeGuide(BaseModel):
    type: QuizQuestionType
    instruction: str


class QuizDescriptionData(BaseModel):
    title: str
    description: str | None
    questionCount: int
    totalScore: int
    optional: bool
    allowRetake: bool
    questionTypes: list[QuizQuestionTypeGuide]
    latestAttempt: QuizLatestAttempt | None


class QuizSelectedOption(BaseModel):
    optionId: str
    text: str


class QuizQuestionResult(BaseModel):
    questionId: str
    type: QuizQuestionType
    stem: str
    score: int
    totalScore: int
    selectedOptions: list[QuizSelectedOption]


class QuizResultData(BaseModel):
    attemptId: str
    status: Literal["SUBMITTED"]
    score: int
    totalScore: int
    submittedAt: str
    questionResults: list[QuizQuestionResult]


class QuizStatisticsQuery(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    courseId: str | None = Field(default=None, max_length=36)
    quizId: str | None = Field(default=None, max_length=36)
    userId: str | None = Field(default=None, max_length=36)
    dateFrom: date | None = None
    dateTo: date | None = None
    sort: QuizStatisticsSort = "latestSubmittedAt"
    page: int = Field(default=1, ge=1)
    pageSize: int = Field(default=20, ge=1, le=100)

    @field_validator("courseId", "quizId", "userId", mode="before")
    @classmethod
    def normalize_optional_id(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip() or None
        return value

    @model_validator(mode="after")
    def validate_date_range(self) -> QuizStatisticsQuery:
        if self.dateFrom is not None and self.dateTo is not None and self.dateFrom > self.dateTo:
            raise ValueError("dateFrom must not be after dateTo")
        return self


class QuizScoreDistributionItem(BaseModel):
    range: str
    count: int


class QuizLearnerStatisticsItem(BaseModel):
    learner: dict[str, str]
    attemptCount: int
    latestScore: int
    latestSubmittedAt: str


class QuizStatisticsData(BaseModel):
    participantCount: int
    attemptCount: int
    averageScore: float | None
    scoreDistribution: list[QuizScoreDistributionItem]
    items: list[QuizLearnerStatisticsItem]
    total: int
    page: int
    pageSize: int
    totalPages: int
