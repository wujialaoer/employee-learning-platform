-- Full install: schema, triggers, views, and safe reference data.
-- Usage from repository root: mariadb --default-character-set=utf8mb4 -u <user> -p <database> < database/install.sql
-- The target MariaDB 13 database must already exist with utf8mb4_0900_ai_ci collation.
-- Safe to rerun: tables are created only when absent, triggers and views are replaced,
-- and reference data is inserted idempotently. Existing business data and administrator
-- edits are preserved (category name/sort_order/enabled/version, courses, chapters, videos,
-- learning records, reviews, accounts and audit rows are never deleted or reset).
-- Only the fixed system role constants in `roles` are realigned with the seed on every run.
-- Legacy databases (pre-0003 media_jobs slots) are repaired idempotently to the current
-- generated-column definitions; upgrading existing deployments through Alembic is still
-- the supported path (`alembic upgrade head`).

SOURCE database/schema/01_create_tables.sql;
SOURCE database/schema/02_constraints_indexes.sql;
SOURCE database/schema/03_views.sql;
SOURCE database/init/01_reference_data.sql;

SELECT 'DATABASE_INSTALL_COMPLETED' AS result;
