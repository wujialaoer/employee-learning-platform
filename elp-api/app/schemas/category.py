"""课程分类契约模型（P0-04A，API 设计 §5.2、§7）。

`CategoryData` 与 §5.2 分类模型逐字段对应：`courseCount` 为服务端聚合的关联课程数（只读），
`version` 为乐观锁版本。创建请求不接受 `version`（服务端从 0 开始）；更新请求必须携带当前
`version`，名称、排序和启停字段均可选。所有模型都不暴露数据库内部列或时间戳之外的管理信息。
"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

CATEGORY_NAME_MIN_LENGTH = 1
CATEGORY_NAME_MAX_LENGTH = 50


class CategoryData(BaseModel):
    """§5.2 分类模型。"""

    id: str
    name: str
    sortOrder: int
    enabled: bool
    courseCount: int
    version: int
    createdAt: datetime


class CreateCategoryRequest(BaseModel):
    """`POST /admin/categories` 请求体：不传 `version`，服务端从 0 开始。"""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(
        min_length=CATEGORY_NAME_MIN_LENGTH,
        max_length=CATEGORY_NAME_MAX_LENGTH,
    )
    sortOrder: int = Field(ge=0)
    enabled: bool = True

    @field_validator("name", mode="before")
    @classmethod
    def normalize_name(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value


class UpdateCategoryRequest(BaseModel):
    """`PATCH /admin/categories/{categoryId}` 请求体：必须携带当前 `version`。"""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(
        default=None,
        min_length=CATEGORY_NAME_MIN_LENGTH,
        max_length=CATEGORY_NAME_MAX_LENGTH,
    )
    sortOrder: int | None = Field(default=None, ge=0)
    enabled: bool | None = None
    version: int = Field(ge=0)

    @field_validator("name", mode="before")
    @classmethod
    def normalize_name(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value
