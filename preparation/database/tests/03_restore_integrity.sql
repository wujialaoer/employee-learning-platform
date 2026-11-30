-- Read-only integrity checks for a restored application database.
-- Safe for real restored data: does not assert seed category values and does not mutate rows.
SET NAMES utf8mb4 COLLATE utf8mb4_0900_ai_ci;
SET time_zone = '+00:00';

DROP PROCEDURE IF EXISTS assert_restore_integrity;

DELIMITER $$

CREATE PROCEDURE assert_restore_integrity()
BEGIN
  DECLARE table_count INT DEFAULT 0;
  DECLARE column_count INT DEFAULT 0;
  DECLARE trigger_count INT DEFAULT 0;
  DECLARE view_count INT DEFAULT 0;
  DECLARE orphan_count INT DEFAULT 0;
  DECLARE expected_charset VARCHAR(64) DEFAULT 'utf8mb4';
  DECLARE expected_collation VARCHAR(64) DEFAULT 'utf8mb4_0900_ai_ci';
  DECLARE actual_charset VARCHAR(64) DEFAULT '';
  DECLARE actual_collation VARCHAR(64) DEFAULT '';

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

  IF table_count <> 26 OR column_count <> 248 OR trigger_count <> 52 OR view_count <> 6 THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'RESTORE_SCHEMA_BASELINE_MISMATCH';
  END IF;

  SELECT DEFAULT_CHARACTER_SET_NAME, DEFAULT_COLLATION_NAME
  INTO actual_charset, actual_collation
  FROM information_schema.SCHEMATA
  WHERE SCHEMA_NAME = DATABASE();
  IF actual_charset <> expected_charset OR actual_collation <> expected_collation THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'RESTORE_DATABASE_CHARSET_MISMATCH';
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
        AND COLUMN_NAME IN (
          'citations_json','response_snapshot','predefined_qa_json',
          'question_snapshot','selected_option_ids','detail_json'
        )
      )
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'RESTORE_TABLE_OR_COLUMN_CHARSET';
  END IF;

  IF @@global.time_zone <> '+00:00' OR ABS(TIMESTAMPDIFF(SECOND, UTC_TIMESTAMP(), NOW())) > 1 THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'RESTORE_SERVER_TIMEZONE_NOT_UTC';
  END IF;
  IF EXISTS (
    SELECT 1 FROM information_schema.TABLES
    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_TYPE = 'BASE TABLE'
      AND TABLE_NAME <> 'alembic_version' AND ENGINE <> 'InnoDB'
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'RESTORE_NON_INNODB_TABLE';
  END IF;

  SELECT COUNT(*) INTO orphan_count FROM (
    SELECT c.id FROM courses c LEFT JOIN users u ON u.id = c.lecturer_id WHERE u.id IS NULL
    UNION ALL
    SELECT c.id FROM courses c LEFT JOIN course_categories cat ON cat.id = c.category_id WHERE cat.id IS NULL
    UNION ALL
    SELECT c.id FROM courses c LEFT JOIN videos v ON v.id = c.source_video_id WHERE c.source_video_id IS NOT NULL AND v.id IS NULL
    UNION ALL
    SELECT ch.id FROM course_chapters ch LEFT JOIN courses c ON c.id = ch.course_id WHERE c.id IS NULL
    UNION ALL
    SELECT v.id FROM videos v LEFT JOIN course_chapters ch ON ch.id = v.chapter_id WHERE ch.id IS NULL
    UNION ALL
    SELECT s.id FROM learning_sessions s LEFT JOIN users u ON u.id = s.user_id WHERE u.id IS NULL
    UNION ALL
    SELECT s.id FROM learning_sessions s LEFT JOIN courses c ON c.id = s.course_id WHERE c.id IS NULL
    UNION ALL
    SELECT s.id FROM learning_sessions s LEFT JOIN videos v ON v.id = s.current_video_id WHERE s.current_video_id IS NOT NULL AND v.id IS NULL
    UNION ALL
    SELECT s.id FROM learning_sessions s LEFT JOIN learning_sessions n ON n.id = s.superseded_by WHERE s.superseded_by IS NOT NULL AND n.id IS NULL
    UNION ALL
    SELECT r.id FROM course_learning_records r LEFT JOIN users u ON u.id = r.user_id WHERE u.id IS NULL
    UNION ALL
    SELECT r.id FROM course_learning_records r LEFT JOIN courses c ON c.id = r.course_id WHERE c.id IS NULL
    UNION ALL
    SELECT p.id FROM video_progress p LEFT JOIN users u ON u.id = p.user_id WHERE u.id IS NULL
    UNION ALL
    SELECT p.id FROM video_progress p LEFT JOIN courses c ON c.id = p.course_id WHERE c.id IS NULL
    UNION ALL
    SELECT p.id FROM video_progress p LEFT JOIN videos v ON v.id = p.video_id WHERE v.id IS NULL
    UNION ALL
    SELECT e.id FROM progress_events e LEFT JOIN learning_sessions s ON s.id = e.session_id WHERE s.id IS NULL
    UNION ALL
    SELECT e.id FROM progress_events e LEFT JOIN users u ON u.id = e.user_id WHERE u.id IS NULL
    UNION ALL
    SELECT e.id FROM progress_events e LEFT JOIN courses c ON c.id = e.course_id WHERE c.id IS NULL
    UNION ALL
    SELECT e.id FROM progress_events e LEFT JOIN videos v ON v.id = e.video_id WHERE v.id IS NULL
    UNION ALL
    SELECT r.id FROM course_ratings r LEFT JOIN courses c ON c.id = r.course_id WHERE c.id IS NULL
    UNION ALL
    SELECT r.id FROM course_ratings r LEFT JOIN users u ON u.id = r.user_id WHERE u.id IS NULL
    UNION ALL
    SELECT c.id FROM course_comments c LEFT JOIN courses course ON course.id = c.course_id WHERE course.id IS NULL
    UNION ALL
    SELECT c.id FROM course_comments c LEFT JOIN users u ON u.id = c.user_id WHERE u.id IS NULL
    UNION ALL
    SELECT c.id FROM course_comments c LEFT JOIN course_comments parent ON parent.id = c.parent_id
    WHERE c.parent_id IS NOT NULL AND parent.id IS NULL
    UNION ALL
    SELECT r.id FROM course_comment_moderation_records r LEFT JOIN course_comments c ON c.id = r.comment_id WHERE c.id IS NULL
    UNION ALL
    SELECT r.id FROM course_comment_moderation_records r LEFT JOIN users u ON u.id = r.operator_id WHERE u.id IS NULL
    UNION ALL
    SELECT q.id FROM quizzes q LEFT JOIN courses c ON c.id = q.course_id WHERE c.id IS NULL
    UNION ALL
    SELECT q.id FROM quiz_questions q LEFT JOIN quizzes z ON z.id = q.quiz_id WHERE z.id IS NULL
    UNION ALL
    SELECT o.id FROM quiz_options o LEFT JOIN quiz_questions q ON q.id = o.question_id WHERE q.id IS NULL
    UNION ALL
    SELECT a.id FROM quiz_attempts a LEFT JOIN quizzes q ON q.id = a.quiz_id WHERE q.id IS NULL
    UNION ALL
    SELECT a.id FROM quiz_attempts a LEFT JOIN users u ON u.id = a.user_id WHERE u.id IS NULL
    UNION ALL
    SELECT a.id FROM quiz_answers a LEFT JOIN quiz_attempts z ON z.id = a.attempt_id WHERE z.id IS NULL
    UNION ALL
    SELECT a.course_id FROM learning_assist_contents a LEFT JOIN courses c ON c.id = a.course_id WHERE c.id IS NULL
    UNION ALL
    SELECT a.id FROM ai_question_logs a LEFT JOIN courses c ON c.id = a.course_id WHERE c.id IS NULL
    UNION ALL
    SELECT a.id FROM ai_question_logs a LEFT JOIN users u ON u.id = a.user_id WHERE u.id IS NULL
    UNION ALL
    SELECT j.id FROM media_jobs j LEFT JOIN courses c ON c.id = j.course_id WHERE j.course_id IS NOT NULL AND c.id IS NULL
    UNION ALL
    SELECT j.id FROM media_jobs j LEFT JOIN videos v ON v.id = j.video_id WHERE j.video_id IS NOT NULL AND v.id IS NULL
    UNION ALL
    SELECT k.id FROM idempotency_keys k LEFT JOIN users u ON u.id = k.user_id WHERE u.id IS NULL
    UNION ALL
    SELECT o.id FROM operation_logs o LEFT JOIN users u ON u.id = o.operator_id WHERE u.id IS NULL
  ) AS orphan_rows;

  IF orphan_count <> 0 THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'RESTORE_ORPHAN_FOREIGN_KEY_ROWS';
  END IF;

  SELECT 'RESTORE_INTEGRITY_TESTS_PASSED' AS result;
END$$

DELIMITER ;

CALL assert_restore_integrity();
DROP PROCEDURE assert_restore_integrity;
