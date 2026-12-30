"""课程管理服务门面：组合只读查询、创建编辑与空草稿删除子模块。

职责已拆分为：
- ``course_helpers.py``：共享 SQL 常量、分类行锁、映射写入口与类型转换辅助；
- ``course_queries.py``：教学工作台、我的课程/全部课程列表、详情与预览只读查询；
- ``course_mutations.py``：课程创建、编辑、幂等重放、乐观锁与审计/操作留痕；
- ``course_deletion.py``：空草稿物理删除依赖校验与不可变操作留痕。
"""

from __future__ import annotations

from app.services.course_deletion import CourseDeletionBase
from app.services.course_helpers import (
    CourseWriteResult,
    lock_category_row,
    run_mapped_write,
)


class CourseService(CourseDeletionBase):
    """课程管理工作台的读写服务；每个公开方法都在一个事务内完成。"""


__all__ = [
    "CourseService",
    "CourseWriteResult",
    "lock_category_row",
    "run_mapped_write",
]
