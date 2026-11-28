# 数据库基线验收

日期：2026-11-28

环境：独立 `elp_p0_acceptance` MariaDB 13.0.2，UTC，utf8mb4_0900_ai_ci。

```text
migrate 第一次：0002_curriculum_freeze
migrate 第二次：0002_curriculum_freeze（幂等）
基础表（排除 alembic_version）：26
基础表字段（排除 alembic_version）：250
命名触发器：52
视图：6
01_smoke.sql：SCHEMA_SMOKE_TESTS_PASSED
02_constraints.sql：SCHEMA_CONSTRAINT_TESTS_PASSED
03_restore_integrity.sql：RESTORE_INTEGRITY_TESTS_PASSED
```

约束测试只针对本轮独立空库；未在正式恢复库运行。
