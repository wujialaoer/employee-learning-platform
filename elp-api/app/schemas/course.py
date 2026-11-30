"""课程管理契约模型（P0-04B，API 设计 §2.4、§5.3、§5.6、§5.7、§9.2～§9.4、§9.6、§11.4）。

口径说明：

- 创建、编辑、详情、列表、工作台和预览响应都返回 `sensitivity`；敏感课程的
  `learningAssist.status` 由服务端派生为 `DISABLED`，不读取也不写入生成内容。
- 管理列表只用数量表达完成情况：`completedVideoRecordCount`（该课程产生的已完成学员
  视频记录总数）与 `validVideoCount`（当前有效视频总数），绝不输出 `progressPercent`、
  `completionRate` 或课程完成百分比（AGENTS §4.4、API §9.3）。
- `version` 是作者内容乐观锁；章节/视频子资源变更由数据库触发器递增父课程版本，
  Worker 回写的封面派生字段不递增版本。
- `lecturerId` 只对管理员生效：管理员可代建和改派讲师，讲师请求中的该字段一律被忽略。
"""

from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

CourseStatus = Literal["DRAFT", "PENDING_REVIEW", "PUBLISHED", "REJECTED", "OFFLINE"]
CourseSensitivity = Literal["NORMAL", "SENSITIVE"]
CoverStatus = Literal["PENDING", "READY", "PLACEHOLDER"]
VideoStatus = Literal["UPLOADING", "PROCESSING", "READY", "FAILED"]
LearningAssistStatus = Literal["DISABLED", "PENDING", "PROCESSING", "READY", "EMPTY", "FAILED"]
AuditAction = Literal["SUBMIT", "APPROVE", "REJECT", "OFFLINE", "REPUBLISH", "EDIT"]

TITLE_MIN_LENGTH = 1
TITLE_MAX_LENGTH = 100
SUMMARY_MIN_LENGTH = 1
SUMMARY_MAX_LENGTH = 5000
KEYWORD_MAX_LENGTH = 100
PAGE_FIRST = 1
PAGE_DEFAULT = 20
PAGE_SIZE_MAX = 100
UUID_LENGTH = 36

# 占位封面固定读取路径（API §9.11）；`READY` 的版本化 coverId 由 P0-08C 签发。
PLACEHOLDER_COVER_URL = "/api/v1/files/course-covers/placeholder"


def naive_utc(value: datetime) -> datetime:
    """把时间参数折成 UTC naive，与数据库 `DATETIME(6)` 存 UTC 的口径一致。"""
    if value.tzinfo is None:
        return value
    return value.astimezone(UTC).replace(tzinfo=None)


def cover_url_for(status: str) -> str | None:
    """按 §5.6/§9.11 返回封面站内路径。

    `PENDING`/`PLACEHOLDER` 返回统一占位图路径；`READY` 的 `coverId` 是绑定课程、
    `cover_object_key`、来源视频和内容版本的可解析不透明令牌，签发与
    `GET /files/course-covers/{coverId}` 属于 P0-08C，本卡不自造令牌口径，因此返回 `None`。
    """
    if status == "READY":
        return None
    return PLACEHOLDER_COVER_URL


class CourseLecturerRef(BaseModel):
    """课程列表与详情中的讲师引用（§9.4）。"""

    id: str
    displayName: str


class CourseCategoryRef(BaseModel):
    """课程列表中的分类引用；停用分类仍可按历史关联显示名称。"""

    id: str
    name: str
    enabled: bool


class CourseCoverData(BaseModel):
    """§5.6 自动封面结构；`url` 为站内绝对路径。"""

    status: CoverStatus
    url: str | None


class CourseCapabilities(BaseModel):
    """服务端下发的管理能力，前端只显示为真的项，不得自行推断。"""

    canEdit: bool
    canSubmit: bool
    canPreview: bool
    canViewStats: bool
    canManageQuiz: bool


class CourseLearningAssistData(BaseModel):
    """§5.7 学习辅助状态；敏感课程恒为 `DISABLED`。"""

    status: LearningAssistStatus


class CourseChapterItem(BaseModel):
    """§9.4/§9.7 章节模型；本卡只用参数化 SQL 读取，模型归 P0-06A。"""

    id: str
    title: str
    sortOrder: int
    enabled: bool
    version: int


class CourseVideoItem(BaseModel):
    """§9.4/§9.8 视频模型；`READY` 后时长与宽高冻结只读。"""

    id: str
    chapterId: str
    title: str
    fileName: str
    sizeBytes: int
    durationSec: int | None
    width: int | None
    height: int | None
    status: VideoStatus
    enabled: bool
    sortOrder: int
    version: int
    failureReason: str | None


class CourseAuditRecordItem(BaseModel):
    """§11.4 审核记录引用；本卡只读，写入属于 P0-09B。"""

    id: str
    action: AuditAction
    operator: CourseLecturerRef
    fromStatus: CourseStatus | None
    toStatus: CourseStatus
    reason: str | None
    courseVersion: int
    createdAt: datetime


class ManagementCourseItem(BaseModel):
    """§9.2 工作台 `recentCourses` 与 §9.3 管理课程列表共用的列表项。"""

    courseId: str
    courseTitle: str
    status: CourseStatus
    sensitivity: CourseSensitivity
    category: CourseCategoryRef
    lecturer: CourseLecturerRef
    cover: CourseCoverData
    validVideoCount: int
    completedVideoRecordCount: int
    learnerCount: int
    submittedAt: datetime | None
    reviewedAt: datetime | None
    rejectionReason: str | None
    version: int
    updatedAt: datetime
    capabilities: CourseCapabilities


class CourseListData(BaseModel):
    """§2.4 分页响应 + §9.3 管理课程列表项。"""

    items: list[ManagementCourseItem]
    total: int
    page: int
    pageSize: int
    totalPages: int


class CourseDeleteData(BaseModel):
    courseId: str
    deleted: bool


class DashboardSummaryData(BaseModel):
    """§9.2 教学工作台统计，只聚合当前讲师本人课程。"""

    courseCount: int
    draftCount: int
    pendingReviewCount: int
    publishedCount: int
    rejectedCount: int
    pendingReplyCount: int


class LecturerDashboardData(BaseModel):
    """`GET /management/dashboard` 的 `data`。"""

    summary: DashboardSummaryData
    recentCourses: list[ManagementCourseItem]


class CourseDetailData(BaseModel):
    """§9.4 课程编辑详情。"""

    id: str
    title: str
    categoryId: str
    category: CourseCategoryRef
    summary: str
    sensitivity: CourseSensitivity
    lecturer: CourseLecturerRef
    status: CourseStatus
    version: int
    rejectionReason: str | None
    cover: CourseCoverData
    chapters: list[CourseChapterItem]
    videos: list[CourseVideoItem]
    learningAssist: CourseLearningAssistData
    quiz: None
    capabilities: CourseCapabilities
    submittedAt: datetime | None
    reviewedAt: datetime | None
    createdAt: datetime
    updatedAt: datetime


class CoursePreviewData(BaseModel):
    """§9.6 课程预览：只读展示，不创建学习会话、不写进度、不计入任何统计口径。

    `visibleToLearner` 表示课程当前是否对员工可见（仅 `PUBLISHED`），与 §5.3 一致。
    """

    id: str
    title: str
    categoryId: str
    category: CourseCategoryRef
    summary: str
    sensitivity: CourseSensitivity
    status: CourseStatus
    version: int
    lecturer: CourseLecturerRef
    cover: CourseCoverData
    chapters: list[CourseChapterItem]
    videos: list[CourseVideoItem]
    learningAssist: CourseLearningAssistData
    auditRecords: list[CourseAuditRecordItem]
    rejectionReason: str | None
    capabilities: CourseCapabilities
    validVideoCount: int
    completedVideoRecordCount: int
    visibleToLearner: bool
    submittedAt: datetime | None
    reviewedAt: datetime | None
    publishedAt: datetime | None


class CreateCourseRequest(BaseModel):
    """`POST /management/courses` 请求体；新建资源不传 `version`，服务端从 0 开始。"""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=TITLE_MIN_LENGTH, max_length=TITLE_MAX_LENGTH)
    categoryId: str = Field(min_length=UUID_LENGTH, max_length=UUID_LENGTH)
    summary: str = Field(min_length=SUMMARY_MIN_LENGTH, max_length=SUMMARY_MAX_LENGTH)
    sensitivity: CourseSensitivity = "NORMAL"
    lecturerId: str | None = Field(default=None, min_length=UUID_LENGTH, max_length=UUID_LENGTH)

    @field_validator("title", "summary", mode="before")
    @classmethod
    def normalize_text(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("categoryId", "lecturerId", mode="before")
    @classmethod
    def normalize_id(cls, value: object) -> object:
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value


class UpdateCourseRequest(BaseModel):
    """`PATCH /management/courses/{courseId}` 请求体：必须携带当前 `version`。"""

    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(
        default=None, min_length=TITLE_MIN_LENGTH, max_length=TITLE_MAX_LENGTH
    )
    categoryId: str | None = Field(default=None, min_length=UUID_LENGTH, max_length=UUID_LENGTH)
    summary: str | None = Field(
        default=None, min_length=SUMMARY_MIN_LENGTH, max_length=SUMMARY_MAX_LENGTH
    )
    sensitivity: CourseSensitivity | None = None
    lecturerId: str | None = Field(default=None, min_length=UUID_LENGTH, max_length=UUID_LENGTH)
    version: int = Field(ge=0)

    @field_validator("title", "summary", mode="before")
    @classmethod
    def normalize_text(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("categoryId", "lecturerId", mode="before")
    @classmethod
    def normalize_id(cls, value: object) -> object:
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value


class CourseListQuery(BaseModel):
    """§9.3 管理列表筛选参数；字段名即白名单，未列出的参数不会进入 SQL。"""

    model_config = ConfigDict(extra="forbid")

    keyword: str | None = Field(default=None, max_length=KEYWORD_MAX_LENGTH)
    categoryId: str | None = None
    lecturerId: str | None = None
    status: CourseStatus | None = None
    submittedFrom: datetime | None = None
    submittedTo: datetime | None = None
    page: int = Field(default=PAGE_FIRST, ge=PAGE_FIRST)
    pageSize: int = Field(default=PAGE_DEFAULT, ge=1, le=PAGE_SIZE_MAX)

    @field_validator("keyword", "categoryId", "lecturerId", mode="before")
    @classmethod
    def normalize_optional_text(cls, value: object) -> object:
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value

    @model_validator(mode="after")
    def validate_submit_range(self) -> CourseListQuery:
        if (
            self.submittedFrom is not None
            and self.submittedTo is not None
            and naive_utc(self.submittedFrom) > naive_utc(self.submittedTo)
        ):
            raise ValueError("submittedFrom must not be later than submittedTo")
        return self
