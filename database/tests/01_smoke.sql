-- Assert the installed schema, reference data, and review-driven invariants.
-- Any failed assertion raises SQLSTATE 45000 and stops a default mariadb client run.
-- Run against a freshly installed EMPTY test database only: the reference-data
-- assertions expect the seed category names/sort_order/enabled, so a database whose
-- categories an administrator has edited will legitimately fail them.
SET NAMES utf8mb4 COLLATE utf8mb4_0900_ai_ci;
SET time_zone = '+00:00';

DROP PROCEDURE IF EXISTS assert_schema_smoke;

DELIMITER $$

CREATE PROCEDURE assert_schema_smoke()
BEGIN
  DECLARE expected_charset VARCHAR(64) DEFAULT 'utf8mb4';
  DECLARE expected_collation VARCHAR(64) DEFAULT 'utf8mb4_0900_ai_ci';
  DECLARE actual_charset VARCHAR(64) DEFAULT '';
  DECLARE actual_collation VARCHAR(64) DEFAULT '';
  DECLARE table_count INT DEFAULT 0;
  DECLARE column_count INT DEFAULT 0;
  DECLARE trigger_count INT DEFAULT 0;
  DECLARE view_count INT DEFAULT 0;
  DECLARE media_unique_count INT DEFAULT 0;
  DECLARE progress_sequence_index_count INT DEFAULT 0;
  DECLARE missing_reference_count INT DEFAULT 0;
  DECLARE media_job_type_col VARCHAR(255) DEFAULT '';
  DECLARE processing_result_type VARCHAR(255) DEFAULT '';
  DECLARE failure_message TEXT DEFAULT '';

  SELECT DEFAULT_CHARACTER_SET_NAME, DEFAULT_COLLATION_NAME
  INTO actual_charset, actual_collation
  FROM information_schema.SCHEMATA
  WHERE SCHEMA_NAME = DATABASE();

  IF actual_charset <> expected_charset OR actual_collation <> expected_collation THEN
    SET failure_message = CONCAT(
      'ASSERT_FAILED database_charset: expected ', expected_charset, '/', expected_collation,
      ', got ', COALESCE(actual_charset, 'NULL'), '/', COALESCE(actual_collation, 'NULL')
    );
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = failure_message;
  END IF;
  IF @@character_set_client <> expected_charset OR @@character_set_connection <> expected_charset
    OR @@character_set_results <> expected_charset OR @@collation_connection <> expected_collation THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'ASSERT_FAILED connection_charset';
  END IF;
  IF EXISTS (
    SELECT 1 FROM information_schema.TABLES
    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_TYPE = 'BASE TABLE'
      AND TABLE_NAME <> 'alembic_version'
      AND (TABLE_COLLATION IS NULL OR TABLE_COLLATION <> expected_collation)
  ) OR EXISTS (
    SELECT 1 FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME <> 'alembic_version'
      AND CHARACTER_SET_NAME IS NOT NULL
      AND (CHARACTER_SET_NAME <> expected_charset OR COLLATION_NAME <> expected_collation)
      AND NOT (
        COLLATION_NAME = 'utf8mb4_bin'
        AND COLUMN_NAME IN ('response_snapshot','detail_json')
      )
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'ASSERT_FAILED table_or_column_charset';
  END IF;

  SELECT COUNT(*) INTO table_count
  FROM information_schema.TABLES
  WHERE TABLE_SCHEMA = DATABASE() AND TABLE_TYPE = 'BASE TABLE'
    AND TABLE_NAME <> 'alembic_version';
  SELECT COUNT(*) INTO column_count
  FROM information_schema.COLUMNS c
  JOIN information_schema.TABLES t
    ON t.TABLE_SCHEMA = c.TABLE_SCHEMA AND t.TABLE_NAME = c.TABLE_NAME
  WHERE c.TABLE_SCHEMA = DATABASE() AND t.TABLE_TYPE = 'BASE TABLE'
    AND c.TABLE_NAME <> 'alembic_version';
  SELECT COUNT(*) INTO trigger_count
  FROM information_schema.TRIGGERS
  WHERE TRIGGER_SCHEMA = DATABASE();
  SELECT COUNT(*) INTO view_count
  FROM information_schema.VIEWS
  WHERE TABLE_SCHEMA = DATABASE();

  IF table_count <> 19 THEN
    SET failure_message = CONCAT('ASSERT_FAILED table_count: expected 19, got ', table_count);
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = failure_message;
  END IF;
  IF column_count <> 188 THEN
    SET failure_message = CONCAT('ASSERT_FAILED column_count: expected 188, got ', column_count);
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = failure_message;
  END IF;
  IF trigger_count <> 38 THEN
    SET failure_message = CONCAT('ASSERT_FAILED trigger_count: expected 38, got ', trigger_count);
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = failure_message;
  END IF;
  IF view_count <> 5 THEN
    SET failure_message = CONCAT('ASSERT_FAILED view_count: expected 5, got ', view_count);
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = failure_message;
  END IF;

  IF EXISTS (
    SELECT 1 FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'courses' AND COLUMN_NAME = 'sensitivity'
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'ASSERT_FAILED courses_sensitivity_removed';
  END IF;

  SELECT COLUMN_TYPE INTO media_job_type_col
  FROM information_schema.COLUMNS
  WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'media_jobs' AND COLUMN_NAME = 'type';
  IF media_job_type_col IS NULL OR media_job_type_col <> 'enum(''VIDEO_METADATA'',''COVER_EXTRACT'')' THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'ASSERT_FAILED media_jobs_type_contracted';
  END IF;

  IF (
    SELECT COUNT(*) FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'media_jobs'
      AND COLUMN_NAME IN ('active_video_slot','active_course_slot')
      AND DATA_TYPE = 'tinyint' AND EXTRA = 'STORED GENERATED' AND IS_NULLABLE = 'YES'
  ) <> 2 THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'ASSERT_FAILED media_job_generated_slots';
  END IF;
  SELECT COUNT(DISTINCT INDEX_NAME) INTO media_unique_count
  FROM information_schema.STATISTICS
  WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'media_jobs' AND NON_UNIQUE = 0
    AND INDEX_NAME IN ('uk_media_jobs_active_video','uk_media_jobs_active_course');
  IF media_unique_count <> 2 THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'ASSERT_FAILED media_job_unique_slots';
  END IF;
  SELECT COUNT(DISTINCT INDEX_NAME) INTO progress_sequence_index_count
  FROM information_schema.STATISTICS
  WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'progress_events'
    AND INDEX_NAME = 'idx_progress_events_user_course_video_sequence' AND NON_UNIQUE = 1;
  IF progress_sequence_index_count <> 1 THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'ASSERT_FAILED progress_sequence_nonunique_index';
  END IF;

  SELECT COLUMN_TYPE INTO processing_result_type
  FROM information_schema.COLUMNS
  WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'progress_events' AND COLUMN_NAME = 'processing_result';
  IF processing_result_type IS NULL OR processing_result_type <> 'enum(''APPLIED'',''STALE'')' THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'ASSERT_FAILED progress_processing_result';
  END IF;
  IF NOT EXISTS (
    SELECT 1 FROM information_schema.VIEWS
    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'v_course_catalog'
      AND VIEW_DEFINITION LIKE '%PUBLISHED%'
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'ASSERT_FAILED published_catalog_filter';
  END IF;

  SELECT COUNT(*) INTO missing_reference_count
  FROM (
    SELECT 'admin' AS code, '管理员' AS name, NULL AS sort_order, NULL AS enabled
    UNION ALL SELECT 'lecturer', '讲师', NULL, NULL
    UNION ALL SELECT 'employee', '员工', NULL, NULL
  ) expected
  LEFT JOIN roles actual ON actual.code = expected.code
  WHERE actual.id IS NULL OR actual.name <> expected.name;
  IF missing_reference_count <> 0 THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'ASSERT_FAILED required_roles';
  END IF;

  SELECT COUNT(*) INTO missing_reference_count
  FROM (
    SELECT '通用素养' AS name, 10 AS sort_order, 1 AS enabled
    UNION ALL SELECT '专业技能', 20, 1
    UNION ALL SELECT '安全合规', 30, 1
    UNION ALL SELECT '管理能力', 40, 1
  ) expected
  LEFT JOIN course_categories actual ON actual.name = expected.name
  WHERE actual.id IS NULL OR actual.sort_order <> expected.sort_order OR actual.enabled <> expected.enabled;
  IF missing_reference_count <> 0 THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'ASSERT_FAILED required_course_categories';
  END IF;
END$$

DELIMITER ;

SELECT @@version AS mariadb_version, @@character_set_server AS character_set, @@collation_server AS collation;
CALL assert_schema_smoke();
DROP PROCEDURE assert_schema_smoke;

SELECT 'SCHEMA_SMOKE_TESTS_PASSED' AS result;
