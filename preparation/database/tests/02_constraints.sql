-- Run inside an empty disposable MariaDB 13 database after the schema and reference-data scripts.
-- All test data is rolled back, so append-only events and audit records remain immutable.
SET NAMES utf8mb4;
SET time_zone = '+00:00';

DROP PROCEDURE IF EXISTS expect_error;
DROP PROCEDURE IF EXISTS run_schema_tests;

DELIMITER $$

CREATE PROCEDURE expect_error(
  IN test_name VARCHAR(128),
  IN expected_pattern VARCHAR(255),
  IN test_sql TEXT
)
BEGIN
  DECLARE got_message TEXT DEFAULT '';
  DECLARE failure_message TEXT DEFAULT '';
  DECLARE error_seen TINYINT(1) DEFAULT 0;
  DECLARE prepared TINYINT(1) DEFAULT 0;
  DECLARE execute_started TINYINT(1) DEFAULT 0;

  BEGIN
    DECLARE CONTINUE HANDLER FOR SQLEXCEPTION
    BEGIN
      GET DIAGNOSTICS CONDITION 1 got_message = MESSAGE_TEXT;
      SET error_seen = 1;
      SET prepared = 0;
    END;

    SET @test_sql = test_sql;
    SET prepared = 1;
    PREPARE stmt FROM @test_sql;
    IF prepared = 1 THEN
      SET execute_started = 1;
      EXECUTE stmt;
      IF error_seen = 0 THEN
        DEALLOCATE PREPARE stmt;
      END IF;
    END IF;
  END;

  IF execute_started = 0 THEN
    SET failure_message = CONCAT('ASSERT_FAILED ', test_name, ': PREPARE failed: ', got_message);
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = failure_message;
  END IF;
  IF error_seen = 0 THEN
    SET failure_message = CONCAT('ASSERT_FAILED ', test_name, ': expected an error');
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = failure_message;
  END IF;
  IF got_message NOT LIKE expected_pattern THEN
    SET failure_message = CONCAT('ASSERT_FAILED ', test_name, ': ', got_message);
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = failure_message;
  END IF;
END$$

CREATE PROCEDURE run_schema_tests()
BEGIN
  DECLARE course_id CHAR(36) DEFAULT '20000000-0000-4000-8000-000000000001';
  DECLARE other_course_id CHAR(36) DEFAULT '20000000-0000-4000-8000-000000000002';
  DECLARE empty_course_id CHAR(36) DEFAULT '20000000-0000-4000-8000-000000000003';
  DECLARE chapter_id CHAR(36) DEFAULT '21000000-0000-4000-8000-000000000001';
  DECLARE other_chapter_id CHAR(36) DEFAULT '21000000-0000-4000-8000-000000000002';
  DECLARE video_id CHAR(36) DEFAULT '22000000-0000-4000-8000-000000000001';
  DECLARE second_video_id CHAR(36) DEFAULT '22000000-0000-4000-8000-000000000002';
  DECLARE other_video_id CHAR(36) DEFAULT '22000000-0000-4000-8000-000000000003';
  DECLARE duration_locked_video_id CHAR(36) DEFAULT '22000000-0000-4000-8000-000000000004';
  DECLARE user_id CHAR(36) DEFAULT '00000000-0000-4000-8000-000000000010';
  DECLARE other_user_id CHAR(36) DEFAULT '00000000-0000-4000-8000-000000000011';
  DECLARE session_one_id CHAR(36) DEFAULT '24000000-0000-4000-8000-000000000001';
  DECLARE session_two_id CHAR(36) DEFAULT '24000000-0000-4000-8000-000000000002';
  DECLARE session_three_id CHAR(36) DEFAULT '24000000-0000-4000-8000-000000000003';
  DECLARE session_key_one CHAR(36) DEFAULT '31000000-0000-4000-8000-000000000001';
  DECLARE session_key_two CHAR(36) DEFAULT '31000000-0000-4000-8000-000000000002';
  DECLARE learning_id CHAR(36) DEFAULT '23000000-0000-4000-8000-000000000001';
  DECLARE other_learning_id CHAR(36) DEFAULT '23000000-0000-4000-8000-000000000002';
  DECLARE progress_id CHAR(36) DEFAULT '25000000-0000-4000-8000-000000000001';
  DECLARE second_progress_id CHAR(36) DEFAULT '25000000-0000-4000-8000-000000000002';
  DECLARE not_started_course_id CHAR(36) DEFAULT '20000000-0000-4000-8000-000000000005';
  DECLARE progress_only_course_id CHAR(36) DEFAULT '20000000-0000-4000-8000-000000000006';
  DECLARE editable_course_id CHAR(36) DEFAULT '20000000-0000-4000-8000-000000000007';
  DECLARE not_started_chapter_id CHAR(36) DEFAULT '21000000-0000-4000-8000-000000000004';
  DECLARE progress_only_source_chapter_id CHAR(36) DEFAULT '21000000-0000-4000-8000-000000000005';
  DECLARE progress_only_chapter_id CHAR(36) DEFAULT '21000000-0000-4000-8000-000000000006';
  DECLARE editable_chapter_id CHAR(36) DEFAULT '21000000-0000-4000-8000-000000000007';
  DECLARE not_started_new_chapter_id CHAR(36) DEFAULT '21000000-0000-4000-8000-000000000008';
  DECLARE progress_only_new_chapter_id CHAR(36) DEFAULT '21000000-0000-4000-8000-000000000009';
  DECLARE editable_new_chapter_id CHAR(36) DEFAULT '21000000-0000-4000-8000-000000000010';
  DECLARE not_started_video_id CHAR(36) DEFAULT '22000000-0000-4000-8000-000000000006';
  DECLARE progress_only_source_video_id CHAR(36) DEFAULT '22000000-0000-4000-8000-000000000007';
  DECLARE progress_only_video_id CHAR(36) DEFAULT '22000000-0000-4000-8000-000000000008';
  DECLARE editable_video_id CHAR(36) DEFAULT '22000000-0000-4000-8000-000000000009';
  DECLARE not_started_new_video_id CHAR(36) DEFAULT '22000000-0000-4000-8000-000000000010';
  DECLARE progress_only_new_video_id CHAR(36) DEFAULT '22000000-0000-4000-8000-000000000011';
  DECLARE editable_new_video_id CHAR(36) DEFAULT '22000000-0000-4000-8000-000000000012';
  DECLARE disabled_scope_course_id CHAR(36) DEFAULT '20000000-0000-4000-8000-000000000008';
  DECLARE disabled_scope_chapter_id CHAR(36) DEFAULT '21000000-0000-4000-8000-000000000011';
  DECLARE disabled_scope_ready_chapter_id CHAR(36) DEFAULT '21000000-0000-4000-8000-000000000012';
  DECLARE disabled_scope_video_id CHAR(36) DEFAULT '22000000-0000-4000-8000-000000000013';
  DECLARE disabled_scope_ready_video_id CHAR(36) DEFAULT '22000000-0000-4000-8000-000000000014';
  DECLARE disabled_category_id CHAR(36) DEFAULT '10000000-0000-4000-8000-000000000005';
  DECLARE not_started_learning_id CHAR(36) DEFAULT '23000000-0000-4000-8000-000000000003';
  DECLARE progress_only_progress_id CHAR(36) DEFAULT '25000000-0000-4000-8000-000000000004';
  DECLARE event_id CHAR(36) DEFAULT '26000000-0000-4000-8000-000000000001';
  DECLARE second_event_id CHAR(36) DEFAULT '26000000-0000-4000-8000-000000000002';
  DECLARE quiz_id CHAR(36) DEFAULT '27000000-0000-4000-8000-000000000001';
  DECLARE question_id CHAR(36) DEFAULT '28000000-0000-4000-8000-000000000001';
  DECLARE option_one_id CHAR(36) DEFAULT '29000000-0000-4000-8000-000000000001';
  DECLARE option_two_id CHAR(36) DEFAULT '29000000-0000-4000-8000-000000000002';
  DECLARE attempt_id CHAR(36) DEFAULT '2A000000-0000-4000-8000-000000000001';
  DECLARE active_attempt_id CHAR(36) DEFAULT '2A000000-0000-4000-8000-000000000002';
  DECLARE invalid_answer_attempt_id CHAR(36) DEFAULT '2A000000-0000-4000-8000-000000000003';
  DECLARE answer_id CHAR(36) DEFAULT '2B000000-0000-4000-8000-000000000001';
  DECLARE invalid_answer_id CHAR(36) DEFAULT '2B000000-0000-4000-8000-000000000002';
  DECLARE audit_one_id CHAR(36) DEFAULT '2C000000-0000-4000-8000-000000000001';
  DECLARE audit_two_id CHAR(36) DEFAULT '2C000000-0000-4000-8000-000000000002';
  DECLARE audit_three_id CHAR(36) DEFAULT '2C000000-0000-4000-8000-000000000003';
  DECLARE audit_four_id CHAR(36) DEFAULT '2C000000-0000-4000-8000-000000000004';
  DECLARE audit_five_id CHAR(36) DEFAULT '2C000000-0000-4000-8000-000000000005';
  DECLARE audit_six_id CHAR(36) DEFAULT '2C000000-0000-4000-8000-000000000006';
  DECLARE media_job_id CHAR(36) DEFAULT '2D000000-0000-4000-8000-000000000001';
  DECLARE media_retry_id CHAR(36) DEFAULT '2D000000-0000-4000-8000-000000000002';
  DECLARE media_cancelled_id CHAR(36) DEFAULT '2D000000-0000-4000-8000-000000000004';
  DECLARE review_id CHAR(36) DEFAULT '2E000000-0000-4000-8000-000000000001';
  DECLARE reply_id CHAR(36) DEFAULT '2F000000-0000-4000-8000-000000000001';
  DECLARE self_comment_id CHAR(36) DEFAULT '2E000000-0000-4000-8000-000000000002';
  DECLARE self_reply_id CHAR(36) DEFAULT '2F000000-0000-4000-8000-000000000002';
  DECLARE invalid_rating_id CHAR(36) DEFAULT '2E000000-0000-4000-8000-000000000003';
  DECLARE moderation_id CHAR(36) DEFAULT '30000000-0000-4000-8000-000000000001';
  DECLARE test_course_version BIGINT UNSIGNED DEFAULT 0;
  DECLARE current_step VARCHAR(128) DEFAULT 'start';
  DECLARE failure_message TEXT DEFAULT '';

  DECLARE EXIT HANDLER FOR SQLEXCEPTION
  BEGIN
    GET DIAGNOSTICS CONDITION 1 @error_message = MESSAGE_TEXT;
    ROLLBACK;
    SET failure_message = CONCAT('SCHEMA_TEST_FAILED at ', current_step, ': ', @error_message);
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = failure_message;
  END;

  START TRANSACTION;

  SET current_step = 'setup_users_and_courses';
  INSERT INTO users (id, username, password_hash, display_name) VALUES
    (user_id, 'schema-test-user', '$argon2id$not-a-real-hash', 'Schema Test User'),
    (other_user_id, 'schema-test-other', '$argon2id$not-a-real-hash', 'Schema Test Other');
  INSERT INTO courses (id, lecturer_id, category_id, title, summary, cover_status) VALUES
    (course_id, user_id, '10000000-0000-4000-8000-000000000001', 'Schema Test Course', 'Database constraint tests', 'PLACEHOLDER'),
    (other_course_id, user_id, '10000000-0000-4000-8000-000000000001', 'Other Course', 'Other resource scope', 'PLACEHOLDER'),
    (empty_course_id, user_id, '10000000-0000-4000-8000-000000000001', 'Empty Course', 'No chapters yet', 'PLACEHOLDER');
  INSERT INTO course_chapters (id, course_id, title, sort_order) VALUES
    (chapter_id, course_id, 'Chapter One', 1),
    (other_chapter_id, other_course_id, 'Other Chapter', 1);
  INSERT INTO videos (id, chapter_id, title, object_key, file_name, size_bytes, content_type, status) VALUES
    (video_id, chapter_id, 'Video One', 'raw/schema-test-1.mp4', 'schema-test-1.mp4', 1024, 'video/mp4', 'UPLOADING');
  INSERT INTO videos (id, chapter_id, title, object_key, file_name, size_bytes, content_type, duration_sec, width, height, status, sort_order) VALUES
    (second_video_id, chapter_id, 'Video Two', 'raw/schema-test-2.mp4', 'schema-test-2.mp4', 1024, 'video/mp4', 100, 1280, 720, 'READY', 2),
    (other_video_id, other_chapter_id, 'Other Video', 'raw/schema-test-3.mp4', 'schema-test-3.mp4', 1024, 'video/mp4', 100, 1280, 720, 'READY', 1),
    (duration_locked_video_id, other_chapter_id, 'Duration Locked Video', 'raw/schema-test-4.mp4', 'schema-test-4.mp4', 1024, 'video/mp4', 100, NULL, NULL, 'PROCESSING', 2);
  INSERT INTO course_categories (id, name, sort_order, enabled) VALUES
    (disabled_category_id, 'Disabled Category', 50, 0);
  INSERT INTO courses (id, lecturer_id, category_id, title, summary, cover_status) VALUES
    (disabled_scope_course_id, user_id, '10000000-0000-4000-8000-000000000001', 'Disabled Chapter Scope', 'Processing video in disabled chapter', 'PLACEHOLDER');
  INSERT INTO course_chapters (id, course_id, title, sort_order, enabled) VALUES
    (disabled_scope_ready_chapter_id, disabled_scope_course_id, 'Enabled Ready Chapter', 1, 1),
    (disabled_scope_chapter_id, disabled_scope_course_id, 'Disabled Processing Chapter', 2, 0);
  INSERT INTO videos (id, chapter_id, title, object_key, file_name, size_bytes, content_type, duration_sec, width, height, status, sort_order) VALUES
    (disabled_scope_ready_video_id, disabled_scope_ready_chapter_id, 'Ready Video', 'raw/schema-test-ready.mp4', 'schema-test-ready.mp4', 1024, 'video/mp4', 100, 1280, 720, 'READY', 1),
    (disabled_scope_video_id, disabled_scope_chapter_id, 'Processing Video', 'raw/schema-test-disabled.mp4', 'schema-test-disabled.mp4', 1024, 'video/mp4', NULL, NULL, NULL, 'PROCESSING', 1);

  SET current_step = 'video_metadata';
  CALL expect_error(
    'reject_video_ready_without_metadata',
    'VIDEO_METADATA_REQUIRED',
    CONCAT('UPDATE videos SET status = ''READY'' WHERE id = ''', video_id, '''')
  );
  UPDATE videos SET duration_sec = 90 WHERE id = video_id;
  UPDATE videos SET status = 'PROCESSING', duration_sec = 100 WHERE id = video_id;
  UPDATE videos SET status = 'READY', duration_sec = 100, width = 1920, height = 1080 WHERE id = video_id;
  CALL expect_error(
    'reject_ready_video_duration_change',
    'VIDEO_DURATION_IMMUTABLE',
    CONCAT('UPDATE videos SET duration_sec = 101 WHERE id = ''', video_id, '''')
  );
  CALL expect_error(
    'reject_ready_video_width_change',
    'VIDEO_DIMENSIONS_IMMUTABLE',
    CONCAT('UPDATE videos SET width = 1280 WHERE id = ''', video_id, '''')
  );
  CALL expect_error(
    'reject_ready_video_height_change',
    'VIDEO_DIMENSIONS_IMMUTABLE',
    CONCAT('UPDATE videos SET height = 720 WHERE id = ''', video_id, '''')
  );
  CALL expect_error(
    'reject_ready_video_regress_to_failed',
    'VIDEO_READY_IMMUTABLE',
    CONCAT('UPDATE videos SET status = ''FAILED'', failure_reason = ''cover extract failed'' WHERE id = ''', video_id, '''')
  );
  CALL expect_error(
    'reject_ready_video_regress_to_processing',
    'VIDEO_READY_IMMUTABLE',
    CONCAT('UPDATE videos SET status = ''PROCESSING'' WHERE id = ''', video_id, '''')
  );
  UPDATE courses SET version = version + 1, cover_status = 'READY', cover_object_key = 'covers/schema-test.jpg', source_video_id = video_id WHERE id = course_id;
  SELECT version INTO test_course_version FROM courses WHERE id = course_id;

  SET current_step = 'course_version_and_transition_rules';
  CALL expect_error(
    'reject_content_edit_without_version_increment',
    'COURSE_VERSION_REQUIRED',
    CONCAT('UPDATE courses SET title = ''Missing version'' WHERE id = ''', other_course_id, '''')
  );
  CALL expect_error(
    'reject_invalid_course_transition',
    'INVALID_COURSE_TRANSITION',
    CONCAT('UPDATE courses SET status = ''OFFLINE'', published_at = UTC_TIMESTAMP(6), approved_version = 0 WHERE id = ''', other_course_id, '''')
  );
  CALL expect_error(
    'reject_empty_course_submit',
    'COURSE_NOT_READY',
    CONCAT('UPDATE courses SET status = ''PENDING_REVIEW'', submitted_at = UTC_TIMESTAMP(6) WHERE id = ''', empty_course_id, '''')
  );
  CALL expect_error(
    'reject_empty_course_publish',
    'COURSE_NOT_READY',
    CONCAT('UPDATE courses SET status = ''PUBLISHED'', submitted_at = UTC_TIMESTAMP(6), reviewed_at = UTC_TIMESTAMP(6),
      published_at = UTC_TIMESTAMP(6), approved_version = 0 WHERE id = ''', empty_course_id, '''')
  );
  CALL expect_error(
    'reject_empty_pending_course_insert',
    'COURSE_NOT_READY',
    CONCAT('INSERT INTO courses (id, lecturer_id, category_id, title, summary, cover_status, status, submitted_at)
      VALUES (''20000000-0000-4000-8000-000000000004'', ''', user_id, ''', ''10000000-0000-4000-8000-000000000001'',
      ''Empty Pending Course'', ''No chapters'', ''PLACEHOLDER'', ''PENDING_REVIEW'', UTC_TIMESTAMP(6))')
  );
  CALL expect_error(
    'reject_submit_with_processing_video',
    'COURSE_NOT_READY',
    CONCAT('UPDATE courses SET status = ''PENDING_REVIEW'', submitted_at = UTC_TIMESTAMP(6) WHERE id = ''', other_course_id, '''')
  );
  SET current_step = 'disabled_chapter_readiness_scope';
  UPDATE courses SET status = 'PENDING_REVIEW', submitted_at = UTC_TIMESTAMP(6)
  WHERE id = disabled_scope_course_id;
  IF (SELECT status FROM courses WHERE id = disabled_scope_course_id) <> 'PENDING_REVIEW' THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'ASSERT_FAILED disabled_chapter_processing_video_blocks_submit';
  END IF;
  CALL expect_error(
    'reject_course_category_change_to_disabled',
    'COURSE_NOT_READY',
    CONCAT('UPDATE courses SET category_id = ''', disabled_category_id, ''', version = version + 1 WHERE id = ''', empty_course_id, '''')
  );

  SET current_step = 'sensitive_ai_setup_learning_assist';
  SAVEPOINT sensitive_ai_setup;
  INSERT INTO learning_assist_contents (course_id, status, source_version, version)
  VALUES (other_course_id, 'DISABLED', 0, 0);
  SET current_step = 'sensitive_ai_setup_question_log';
  INSERT INTO ai_question_logs (id, user_id, course_id, question, status)
  VALUES ('2F000000-0000-4000-8000-000000000002', user_id, other_course_id, 'Normal course question', 'FAILED');
  SET current_step = 'sensitive_ai_reject_existing_data';
  CALL expect_error(
    'reject_sensitive_course_with_existing_ai_data',
    'SENSITIVE_AI_FORBIDDEN',
    CONCAT('UPDATE courses SET sensitivity = ''SENSITIVE'', version = version + 1 WHERE id = ''', other_course_id, '''')
  );
  SET current_step = 'sensitive_ai_prepare_cleanup';
  UPDATE learning_assist_contents SET status = 'PENDING' WHERE course_id = other_course_id;
  UPDATE ai_question_logs SET answer = 'Normal course answer', status = 'SUCCESS'
  WHERE id = '2F000000-0000-4000-8000-000000000002';
  SET current_step = 'sensitive_ai_cleanup';
  ROLLBACK TO SAVEPOINT sensitive_ai_setup;
  SET current_step = 'sensitive_ai_verify_cleanup';
  IF EXISTS (SELECT 1 FROM learning_assist_contents WHERE course_id = other_course_id) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'ASSERT_FAILED sensitive_ai_learning_assist_cleanup';
  END IF;
  IF EXISTS (SELECT 1 FROM ai_question_logs WHERE course_id = other_course_id) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'ASSERT_FAILED sensitive_ai_question_log_cleanup';
  END IF;
  IF EXISTS (
    SELECT 1 FROM media_jobs mj
    WHERE mj.status IN ('PENDING','RUNNING','RETRY_WAIT')
      AND mj.type IN ('ASR','SUMMARY','PREDEFINED_QA','LEARNING_ASSIST')
      AND (
        mj.course_id = other_course_id
        OR EXISTS (
          SELECT 1 FROM videos v
          JOIN course_chapters ch ON ch.id = v.chapter_id
          WHERE v.id = mj.video_id AND ch.course_id = other_course_id
        )
      )
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'ASSERT_FAILED sensitive_ai_media_job_cleanup';
  END IF;
  SET current_step = 'sensitive_ai_mark_course';
  UPDATE courses SET sensitivity = 'SENSITIVE', version = version + 1 WHERE id = other_course_id;
  CALL expect_error(
    'reject_learning_assist_insert_for_sensitive_course',
    'SENSITIVE_AI_FORBIDDEN',
    CONCAT('INSERT INTO learning_assist_contents (course_id, status, source_version, version)
      VALUES (''', other_course_id, ''', ''DISABLED'', 0, 0)')
  );
  INSERT INTO media_jobs (id, type, video_id, resource_id, content_version)
  VALUES ('2D000000-0000-4000-8000-000000000005', 'VIDEO_METADATA', other_video_id, other_video_id, 0);
  INSERT INTO media_jobs (id, type, course_id, video_id, resource_id, content_version)
  VALUES ('2D000000-0000-4000-8000-000000000006', 'COVER_EXTRACT', other_course_id, other_video_id, other_course_id, 0);
  DELETE FROM media_jobs
  WHERE id IN ('2D000000-0000-4000-8000-000000000005','2D000000-0000-4000-8000-000000000006');
  CALL expect_error(
    'reject_sensitive_asr_job',
    'SENSITIVE_AI_FORBIDDEN',
    CONCAT('INSERT INTO media_jobs (id, type, video_id, resource_id, content_version)
      VALUES (''2D000000-0000-4000-8000-000000000007'', ''ASR'', ''', other_video_id, ''', ''', other_video_id, ''', 0)')
  );
  CALL expect_error(
    'reject_sensitive_summary_job',
    'SENSITIVE_AI_FORBIDDEN',
    CONCAT('INSERT INTO media_jobs (id, type, course_id, resource_id, content_version)
      VALUES (''2D000000-0000-4000-8000-000000000008'', ''SUMMARY'', ''', other_course_id, ''', ''', other_course_id, ''', 0)')
  );
  CALL expect_error(
    'reject_sensitive_predefined_qa_job',
    'SENSITIVE_AI_FORBIDDEN',
    CONCAT('INSERT INTO media_jobs (id, type, course_id, resource_id, content_version)
      VALUES (''2D000000-0000-4000-8000-000000000009'', ''PREDEFINED_QA'', ''', other_course_id, ''', ''', other_course_id, ''', 0)')
  );
  CALL expect_error(
    'reject_sensitive_learning_assist_job',
    'SENSITIVE_AI_FORBIDDEN',
    CONCAT('INSERT INTO media_jobs (id, type, course_id, resource_id, content_version)
      VALUES (''2D000000-0000-4000-8000-000000000010'', ''LEARNING_ASSIST'', ''', other_course_id, ''', ''', other_course_id, ''', 0)')
  );
  CALL expect_error(
    'reject_ai_question_insert_for_sensitive_course',
    'SENSITIVE_AI_FORBIDDEN',
    CONCAT('INSERT INTO ai_question_logs (id, user_id, course_id, question)
      VALUES (''2F000000-0000-4000-8000-000000000003'', ''', user_id, ''', ''', other_course_id, ''', ''Sensitive course question'')')
  );
  CALL expect_error(
    'reject_sensitivity_edit_without_version_increment',
    'COURSE_VERSION_REQUIRED',
    CONCAT('UPDATE courses SET sensitivity = ''NORMAL'' WHERE id = ''', other_course_id, '''')
  );
  UPDATE courses SET sensitivity = 'NORMAL', version = version + 1 WHERE id = other_course_id;
  INSERT INTO media_jobs (id, type, course_id, resource_id, content_version)
  VALUES ('2D000000-0000-4000-8000-000000000011', 'LEARNING_ASSIST', other_course_id, other_course_id, 0);
  CALL expect_error(
    'reject_sensitive_course_with_active_ai_job',
    'SENSITIVE_AI_FORBIDDEN',
    CONCAT('UPDATE courses SET sensitivity = ''SENSITIVE'', version = version + 1 WHERE id = ''', other_course_id, '''')
  );
  UPDATE media_jobs SET status = 'RUNNING', attempt_count = 1, started_at = UTC_TIMESTAMP(6)
  WHERE id = '2D000000-0000-4000-8000-000000000011';
  UPDATE media_jobs SET status = 'CANCELLED', finished_at = UTC_TIMESTAMP(6)
  WHERE id = '2D000000-0000-4000-8000-000000000011';

  SET current_step = 'submit_and_lock_course';
  CALL expect_error(
    'reject_sensitivity_change_during_submit',
    'COURSE_CONTENT_LOCKED',
    CONCAT('UPDATE courses SET status = ''PENDING_REVIEW'', sensitivity = ''SENSITIVE'', submitted_at = UTC_TIMESTAMP(6) WHERE id = ''', course_id, '''')
  );
  UPDATE courses SET status = 'PENDING_REVIEW', submitted_at = UTC_TIMESTAMP(6) WHERE id = course_id;
  CALL expect_error(
    'reject_locked_chapter_edit',
    'COURSE_CONTENT_LOCKED',
    CONCAT('UPDATE course_chapters SET title = ''Locked chapter'' WHERE id = ''', chapter_id, '''')
  );
  CALL expect_error(
    'reject_locked_course_edit',
    'COURSE_CONTENT_LOCKED',
    CONCAT('UPDATE courses SET title = ''Locked course'' WHERE id = ''', course_id, '''')
  );

  SET current_step = 'pending_review_cover_derived_writeback';
  -- Worker cover refresh while locked: derived cover fields only, no version bump, no status change.
  UPDATE courses SET cover_object_key = 'covers/schema-test-pending.jpg', source_video_id = second_video_id
  WHERE id = course_id;
  IF (SELECT version FROM courses WHERE id = course_id) <> test_course_version
    OR (SELECT status FROM courses WHERE id = course_id) <> 'PENDING_REVIEW'
    OR (SELECT approved_version FROM courses WHERE id = course_id) IS NOT NULL
    OR (SELECT cover_object_key FROM courses WHERE id = course_id) <> 'covers/schema-test-pending.jpg' THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'ASSERT_FAILED pending_review_cover_writeback';
  END IF;
  CALL expect_error(
    'reject_pending_review_cover_writeback_with_version_bump',
    'COURSE_CONTENT_LOCKED',
    CONCAT('UPDATE courses SET cover_object_key = ''covers/bumped.jpg'', version = version + 1 WHERE id = ''', course_id, '''')
  );
  CALL expect_error(
    'reject_pending_review_cover_and_title_edit',
    'COURSE_CONTENT_LOCKED',
    CONCAT('UPDATE courses SET cover_object_key = ''covers/mixed.jpg'', title = ''Mixed edit'' WHERE id = ''', course_id, '''')
  );

  SET current_step = 'approve_course';
  UPDATE courses
  SET status = 'PUBLISHED', approved_version = test_course_version, reviewed_at = UTC_TIMESTAMP(6), published_at = UTC_TIMESTAMP(6)
  WHERE id = course_id;
  INSERT INTO course_audit_records (id, course_id, operator_id, action, from_status, to_status, course_version)
  VALUES (audit_one_id, course_id, user_id, 'APPROVE', 'PENDING_REVIEW', 'PUBLISHED', test_course_version);
  CALL expect_error(
    'reject_audit_mutation',
    'AUDIT_RECORD_APPEND_ONLY',
    CONCAT('UPDATE course_audit_records SET reason = ''changed'' WHERE id = ''', audit_one_id, '''')
  );

  SET current_step = 'published_cover_derived_writeback';
  -- Worker refresh on a PUBLISHED course: derived cover fields only, version/approved_version/status untouched.
  UPDATE courses SET cover_object_key = 'covers/schema-test-refresh.jpg', source_video_id = video_id
  WHERE id = course_id;
  IF (SELECT version FROM courses WHERE id = course_id) <> test_course_version
    OR (SELECT approved_version FROM courses WHERE id = course_id) <> test_course_version
    OR (SELECT status FROM courses WHERE id = course_id) <> 'PUBLISHED'
    OR (SELECT cover_status FROM courses WHERE id = course_id) <> 'READY'
    OR (SELECT cover_object_key FROM courses WHERE id = course_id) <> 'covers/schema-test-refresh.jpg' THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'ASSERT_FAILED published_cover_writeback';
  END IF;
  -- Cover failure fallback stays publishable: READY -> PLACEHOLDER clears the derived key and source.
  UPDATE courses SET cover_status = 'PLACEHOLDER', cover_object_key = NULL, source_video_id = NULL
  WHERE id = course_id;
  IF (SELECT version FROM courses WHERE id = course_id) <> test_course_version
    OR (SELECT approved_version FROM courses WHERE id = course_id) <> test_course_version
    OR (SELECT status FROM courses WHERE id = course_id) <> 'PUBLISHED' THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'ASSERT_FAILED published_cover_placeholder_fallback';
  END IF;
  UPDATE courses SET cover_status = 'READY', cover_object_key = 'covers/schema-test.jpg', source_video_id = video_id
  WHERE id = course_id;
  CALL expect_error(
    'reject_published_author_title_edit',
    'COURSE_CONTENT_LOCKED',
    CONCAT('UPDATE courses SET title = ''Published locked title'' WHERE id = ''', course_id, '''')
  );
  CALL expect_error(
    'reject_published_author_summary_edit_with_version',
    'COURSE_CONTENT_LOCKED',
    CONCAT('UPDATE courses SET summary = ''Published locked summary'', version = version + 1 WHERE id = ''', course_id, '''')
  );
  CALL expect_error(
    'reject_published_author_category_edit',
    'COURSE_CONTENT_LOCKED',
    CONCAT('UPDATE courses SET category_id = ''10000000-0000-4000-8000-000000000002'' WHERE id = ''', course_id, '''')
  );
  CALL expect_error(
    'reject_published_cover_and_title_edit',
    'COURSE_CONTENT_LOCKED',
    CONCAT('UPDATE courses SET cover_object_key = ''covers/mixed.jpg'', title = ''Mixed edit'' WHERE id = ''', course_id, '''')
  );
  CALL expect_error(
    'reject_published_cover_and_source_video_edit',
    'COURSE_CONTENT_LOCKED',
    CONCAT('UPDATE courses SET source_video_id = ''', second_video_id, ''', summary = ''Mixed source edit'' WHERE id = ''', course_id, '''')
  );
  CALL expect_error(
    'reject_published_cover_writeback_with_version_bump',
    'COURSE_CONTENT_LOCKED',
    CONCAT('UPDATE courses SET cover_object_key = ''covers/bumped.jpg'', version = version + 1 WHERE id = ''', course_id, '''')
  );
  -- The publish gate is unchanged: a locked course can never carry a PENDING cover.
  CALL expect_error(
    'reject_published_cover_regress_to_pending',
    'COURSE_NOT_READY',
    CONCAT('UPDATE courses SET cover_status = ''PENDING'', cover_object_key = NULL WHERE id = ''', course_id, '''')
  );

  SET current_step = 'offline_edit_and_review';
  UPDATE courses SET status = 'OFFLINE' WHERE id = course_id;
  INSERT INTO course_audit_records (id, course_id, operator_id, action, from_status, to_status, reason, course_version)
  VALUES (audit_two_id, course_id, user_id, 'OFFLINE', 'PUBLISHED', 'OFFLINE', 'Content update', test_course_version);
  UPDATE course_chapters SET title = 'Chapter One Revised' WHERE id = chapter_id;
  SELECT version INTO test_course_version FROM courses WHERE id = course_id;
  CALL expect_error(
    'reject_online_after_child_content_edit',
    'COURSE_NOT_APPROVED',
    CONCAT('UPDATE courses SET status = ''PUBLISHED'', published_at = UTC_TIMESTAMP(6) WHERE id = ''', course_id, '''')
  );
  UPDATE courses
  SET status = 'PENDING_REVIEW', submitted_at = UTC_TIMESTAMP(6), reviewed_at = NULL, rejection_reason = NULL
  WHERE id = course_id;
  INSERT INTO course_audit_records (id, course_id, operator_id, action, from_status, to_status, course_version)
  VALUES (audit_three_id, course_id, user_id, 'SUBMIT', 'OFFLINE', 'PENDING_REVIEW', test_course_version);
  UPDATE courses
  SET status = 'REJECTED', reviewed_at = UTC_TIMESTAMP(6), rejection_reason = 'Please revise the summary'
  WHERE id = course_id;
  INSERT INTO course_audit_records (id, course_id, operator_id, action, from_status, to_status, reason, course_version)
  VALUES (audit_four_id, course_id, user_id, 'REJECT', 'PENDING_REVIEW', 'REJECTED', 'Please revise the summary', test_course_version);
  UPDATE courses SET summary = 'Revised database constraint tests', version = version + 1 WHERE id = course_id;
  SELECT version INTO test_course_version FROM courses WHERE id = course_id;
  UPDATE courses
  SET status = 'PENDING_REVIEW', submitted_at = UTC_TIMESTAMP(6), reviewed_at = NULL, rejection_reason = NULL
  WHERE id = course_id;
  INSERT INTO course_audit_records (id, course_id, operator_id, action, from_status, to_status, course_version)
  VALUES (audit_five_id, course_id, user_id, 'SUBMIT', 'REJECTED', 'PENDING_REVIEW', test_course_version);
  UPDATE courses
  SET status = 'PUBLISHED', approved_version = test_course_version, reviewed_at = UTC_TIMESTAMP(6), published_at = UTC_TIMESTAMP(6)
  WHERE id = course_id;
  INSERT INTO course_audit_records (id, course_id, operator_id, action, from_status, to_status, course_version)
  VALUES (audit_six_id, course_id, user_id, 'APPROVE', 'PENDING_REVIEW', 'PUBLISHED', test_course_version);

  SET current_step = 'learning_session_uniqueness';
  INSERT INTO learning_sessions (id, user_id, course_id, session_key, current_video_id, expires_at)
  VALUES (session_one_id, user_id, course_id, session_key_one, video_id, DATE_ADD(UTC_TIMESTAMP(6), INTERVAL 30 MINUTE));
  CALL expect_error(
    'reject_duplicate_active_session_key',
    'LEARNING_SESSION_KEY_ACTIVE',
    CONCAT('INSERT INTO learning_sessions (id, user_id, course_id, session_key, current_video_id, expires_at)
      VALUES (''24000000-0000-4000-8000-000000000004'', ''', user_id, ''', ''', course_id, ''', ''', session_key_one, ''', ''', video_id, ''', DATE_ADD(UTC_TIMESTAMP(6), INTERVAL 30 MINUTE))')
  );
  CALL expect_error(
    'reject_duplicate_active_course_session',
    'LEARNING_SESSION_ACTIVE_CONFLICT',
    CONCAT('INSERT INTO learning_sessions (id, user_id, course_id, session_key, current_video_id, expires_at)
      VALUES (''24000000-0000-4000-8000-000000000005'', ''', user_id, ''', ''', course_id, ''', ''', session_key_two, ''', ''', video_id, ''', DATE_ADD(UTC_TIMESTAMP(6), INTERVAL 30 MINUTE))')
  );

  SET current_step = 'curriculum_structure_freeze';
  CALL expect_error(
    'reject_chapter_insert_after_learning',
    'COURSE_HAS_LEARNING_HISTORY',
    CONCAT('INSERT INTO course_chapters (id, course_id, title, sort_order)
      VALUES (''21000000-0000-4000-8000-000000000003'', ''', course_id, ''', ''New chapter'', 2)')
  );
  CALL expect_error(
    'reject_chapter_delete_after_learning',
    'COURSE_HAS_LEARNING_HISTORY',
    CONCAT('DELETE FROM course_chapters WHERE id = ''', chapter_id, '''')
  );
  CALL expect_error(
    'reject_chapter_disable_after_learning',
    'COURSE_HAS_LEARNING_HISTORY',
    CONCAT('UPDATE course_chapters SET enabled = 0 WHERE id = ''', chapter_id, '''')
  );
  CALL expect_error(
    'reject_video_insert_after_learning',
    'COURSE_HAS_LEARNING_HISTORY',
    CONCAT('INSERT INTO videos (id, chapter_id, title, object_key, file_name, size_bytes, content_type, status, sort_order)
      VALUES (''22000000-0000-4000-8000-000000000005'', ''', chapter_id, ''', ''New video'', ''raw/new-video.mp4'', ''new-video.mp4'', 1024, ''video/mp4'', ''UPLOADING'', 3)')
  );
  CALL expect_error(
    'reject_video_delete_after_learning',
    'COURSE_HAS_LEARNING_HISTORY',
    CONCAT('DELETE FROM videos WHERE id = ''', video_id, '''')
  );
  CALL expect_error(
    'reject_video_disable_after_learning',
    'COURSE_HAS_LEARNING_HISTORY',
    CONCAT('UPDATE videos SET enabled = 0 WHERE id = ''', video_id, '''')
  );

  SET current_step = 'curriculum_freeze_record_type_setup';
  INSERT INTO courses (id, lecturer_id, category_id, title, summary, cover_status) VALUES
    (not_started_course_id, user_id, '10000000-0000-4000-8000-000000000001', 'Not Started Record Course', 'Only a NOT_STARTED aggregate exists', 'PLACEHOLDER'),
    (progress_only_course_id, user_id, '10000000-0000-4000-8000-000000000001', 'Progress Only Course', 'Only video progress exists', 'PLACEHOLDER'),
    (editable_course_id, user_id, '10000000-0000-4000-8000-000000000001', 'Editable Course', 'No learning history exists', 'PLACEHOLDER');
  INSERT INTO course_chapters (id, course_id, title, sort_order) VALUES
    (not_started_chapter_id, not_started_course_id, 'Not Started Chapter', 1),
    (progress_only_source_chapter_id, progress_only_course_id, 'Progress Source Chapter', 1),
    (progress_only_chapter_id, progress_only_course_id, 'Progress Target Chapter', 2),
    (editable_chapter_id, editable_course_id, 'Editable Chapter', 1);
  INSERT INTO videos (id, chapter_id, title, object_key, file_name, size_bytes, content_type, duration_sec, width, height, status, sort_order) VALUES
    (not_started_video_id, not_started_chapter_id, 'Not Started Video', 'raw/not-started-video.mp4', 'not-started-video.mp4', 1024, 'video/mp4', 100, 1280, 720, 'READY', 1),
    (progress_only_source_video_id, progress_only_source_chapter_id, 'Progress Source Video', 'raw/progress-source-video.mp4', 'progress-source-video.mp4', 1024, 'video/mp4', 100, 1280, 720, 'READY', 1),
    (progress_only_video_id, progress_only_chapter_id, 'Progress Target Video', 'raw/progress-target-video.mp4', 'progress-target-video.mp4', 1024, 'video/mp4', 100, 1280, 720, 'READY', 1),
    (editable_video_id, editable_chapter_id, 'Editable Video', 'raw/editable-video.mp4', 'editable-video.mp4', 1024, 'video/mp4', 100, 1280, 720, 'READY', 1);
  INSERT INTO course_learning_records (id, user_id, course_id, status)
  VALUES (not_started_learning_id, user_id, not_started_course_id, 'NOT_STARTED');
  INSERT INTO video_progress (id, user_id, course_id, video_id, duration_sec, last_watched_at)
  VALUES (progress_only_progress_id, user_id, progress_only_course_id, progress_only_source_video_id, 100, UTC_TIMESTAMP(6));
  IF EXISTS (SELECT 1 FROM learning_sessions ls WHERE ls.course_id = not_started_course_id)
    OR EXISTS (SELECT 1 FROM video_progress vp WHERE vp.course_id = not_started_course_id)
    OR NOT EXISTS (
      SELECT 1 FROM course_learning_records clr
      WHERE clr.course_id = not_started_course_id AND clr.status = 'NOT_STARTED'
    ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'ASSERT_FAILED not_started_only_fixture';
  END IF;
  IF EXISTS (SELECT 1 FROM learning_sessions ls WHERE ls.course_id = progress_only_course_id)
    OR EXISTS (SELECT 1 FROM course_learning_records clr WHERE clr.course_id = progress_only_course_id)
    OR NOT EXISTS (
      SELECT 1 FROM video_progress vp WHERE vp.course_id = progress_only_course_id
    ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'ASSERT_FAILED progress_only_fixture';
  END IF;
  IF EXISTS (SELECT 1 FROM learning_sessions ls WHERE ls.course_id = editable_course_id)
    OR EXISTS (SELECT 1 FROM course_learning_records clr WHERE clr.course_id = editable_course_id)
    OR EXISTS (SELECT 1 FROM video_progress vp WHERE vp.course_id = editable_course_id) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'ASSERT_FAILED editable_fixture_has_history';
  END IF;

  SET current_step = 'curriculum_freeze_not_started_only';
  CALL expect_error(
    'reject_not_started_chapter_insert',
    'COURSE_HAS_LEARNING_HISTORY',
    CONCAT('INSERT INTO course_chapters (id, course_id, title, sort_order)
      VALUES (''', not_started_new_chapter_id, ''', ''', not_started_course_id, ''', ''New chapter'', 2)')
  );
  CALL expect_error(
    'reject_not_started_chapter_disable',
    'COURSE_HAS_LEARNING_HISTORY',
    CONCAT('UPDATE course_chapters SET enabled = 0 WHERE id = ''', not_started_chapter_id, '''')
  );
  CALL expect_error(
    'reject_not_started_chapter_delete',
    'COURSE_HAS_LEARNING_HISTORY',
    CONCAT('DELETE FROM course_chapters WHERE id = ''', not_started_chapter_id, '''')
  );
  CALL expect_error(
    'reject_not_started_video_insert',
    'COURSE_HAS_LEARNING_HISTORY',
    CONCAT('INSERT INTO videos (id, chapter_id, title, object_key, file_name, size_bytes, content_type, status, sort_order)
      VALUES (''', not_started_new_video_id, ''', ''', not_started_chapter_id, ''', ''New video'', ''raw/not-started-new-video.mp4'', ''not-started-new-video.mp4'', 1024, ''video/mp4'', ''UPLOADING'', 2)')
  );
  CALL expect_error(
    'reject_not_started_video_disable',
    'COURSE_HAS_LEARNING_HISTORY',
    CONCAT('UPDATE videos SET enabled = 0 WHERE id = ''', not_started_video_id, '''')
  );
  CALL expect_error(
    'reject_not_started_video_delete',
    'COURSE_HAS_LEARNING_HISTORY',
    CONCAT('DELETE FROM videos WHERE id = ''', not_started_video_id, '''')
  );
  UPDATE course_chapters SET title = 'Not Started Chapter Revised', sort_order = 2
  WHERE id = not_started_chapter_id;
  UPDATE videos SET title = 'Not Started Video Revised', sort_order = 2
  WHERE id = not_started_video_id;

  SET current_step = 'curriculum_freeze_progress_only';
  CALL expect_error(
    'reject_progress_only_chapter_insert',
    'COURSE_HAS_LEARNING_HISTORY',
    CONCAT('INSERT INTO course_chapters (id, course_id, title, sort_order)
      VALUES (''', progress_only_new_chapter_id, ''', ''', progress_only_course_id, ''', ''New chapter'', 3)')
  );
  CALL expect_error(
    'reject_progress_only_chapter_disable',
    'COURSE_HAS_LEARNING_HISTORY',
    CONCAT('UPDATE course_chapters SET enabled = 0 WHERE id = ''', progress_only_chapter_id, '''')
  );
  CALL expect_error(
    'reject_progress_only_chapter_delete',
    'COURSE_HAS_LEARNING_HISTORY',
    CONCAT('DELETE FROM course_chapters WHERE id = ''', progress_only_chapter_id, '''')
  );
  CALL expect_error(
    'reject_progress_only_video_insert',
    'COURSE_HAS_LEARNING_HISTORY',
    CONCAT('INSERT INTO videos (id, chapter_id, title, object_key, file_name, size_bytes, content_type, status, sort_order)
      VALUES (''', progress_only_new_video_id, ''', ''', progress_only_chapter_id, ''', ''New video'', ''raw/progress-only-new-video.mp4'', ''progress-only-new-video.mp4'', 1024, ''video/mp4'', ''UPLOADING'', 2)')
  );
  CALL expect_error(
    'reject_progress_only_video_disable',
    'COURSE_HAS_LEARNING_HISTORY',
    CONCAT('UPDATE videos SET enabled = 0 WHERE id = ''', progress_only_video_id, '''')
  );
  CALL expect_error(
    'reject_progress_only_video_delete',
    'COURSE_HAS_LEARNING_HISTORY',
    CONCAT('DELETE FROM videos WHERE id = ''', progress_only_video_id, '''')
  );
  UPDATE course_chapters SET title = 'Progress Target Chapter Revised', sort_order = 3
  WHERE id = progress_only_chapter_id;
  UPDATE videos SET title = 'Progress Target Video Revised', sort_order = 2
  WHERE id = progress_only_video_id;

  SET current_step = 'curriculum_editable_without_history';
  UPDATE course_chapters SET title = 'Editable Chapter Revised', sort_order = 2
  WHERE id = editable_chapter_id;
  UPDATE videos SET title = 'Editable Video Revised', sort_order = 2
  WHERE id = editable_video_id;
  INSERT INTO course_chapters (id, course_id, title, sort_order)
  VALUES (editable_new_chapter_id, editable_course_id, 'New Editable Chapter', 3);
  INSERT INTO videos (id, chapter_id, title, object_key, file_name, size_bytes, content_type, duration_sec, width, height, status, sort_order)
  VALUES (editable_new_video_id, editable_new_chapter_id, 'New Editable Video', 'raw/editable-new-video.mp4', 'editable-new-video.mp4', 1024, 'video/mp4', 100, 1280, 720, 'READY', 1);
  UPDATE course_chapters SET enabled = 0 WHERE id = editable_chapter_id;
  UPDATE course_chapters SET enabled = 1 WHERE id = editable_chapter_id;
  UPDATE videos SET enabled = 0 WHERE id = editable_video_id;
  UPDATE videos SET enabled = 1 WHERE id = editable_video_id;
  UPDATE course_chapters SET enabled = 0 WHERE id = editable_new_chapter_id;
  UPDATE course_chapters SET enabled = 1 WHERE id = editable_new_chapter_id;
  UPDATE videos SET enabled = 0 WHERE id = editable_new_video_id;
  UPDATE videos SET enabled = 1 WHERE id = editable_new_video_id;
  DELETE FROM videos WHERE id = editable_new_video_id;
  DELETE FROM course_chapters WHERE id = editable_new_chapter_id;
  DELETE FROM videos WHERE id = editable_video_id;
  DELETE FROM course_chapters WHERE id = editable_chapter_id;
  IF EXISTS (
    SELECT 1 FROM course_chapters
    WHERE id IN (editable_chapter_id, editable_new_chapter_id)
  ) OR EXISTS (
    SELECT 1 FROM videos
    WHERE id IN (editable_video_id, editable_new_video_id)
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'ASSERT_FAILED editable_resources_not_deleted';
  END IF;

  SET current_step = 'learning_session_replacement';
  UPDATE learning_sessions SET status = 'EXPIRED' WHERE id = session_one_id;
  INSERT INTO learning_sessions (id, user_id, course_id, session_key, current_video_id, expires_at)
  VALUES (session_two_id, user_id, course_id, session_key_two, video_id, DATE_ADD(UTC_TIMESTAMP(6), INTERVAL 30 MINUTE));
  UPDATE learning_sessions SET status = 'SUPERSEDED', superseded_by = session_two_id WHERE id = session_one_id;
  CALL expect_error(
    'reject_progress_from_superseded_session',
    'SESSION_SUPERSEDED',
    CONCAT('INSERT INTO progress_events (id, event_id, session_id, user_id, course_id, video_id, sequence, position_sec, watched_delta_sec, client_occurred_at)
      VALUES (''26000000-0000-4000-8000-000000000003'', ''', second_event_id, ''', ''', session_one_id, ''', ''', user_id, ''', ''', course_id, ''', ''', video_id, ''', 1, 10, 10, UTC_TIMESTAMP(6))')
  );
  INSERT INTO progress_events (id, event_id, session_id, user_id, course_id, video_id, sequence, position_sec, watched_delta_sec, client_occurred_at)
  VALUES (event_id, event_id, session_two_id, user_id, course_id, video_id, 1, 10, 10, UTC_TIMESTAMP(6));
  CALL expect_error(
    'reject_progress_event_update',
    'PROGRESS_EVENTS_APPEND_ONLY',
    CONCAT('UPDATE progress_events SET position_sec = 11 WHERE id = ''', event_id, '''')
  );
  CALL expect_error(
    'reject_progress_event_delete',
    'PROGRESS_EVENTS_APPEND_ONLY',
    CONCAT('DELETE FROM progress_events WHERE id = ''', event_id, '''')
  );

  SET current_step = 'learning_session_key_reuse';
  UPDATE learning_sessions SET status = 'EXPIRED' WHERE id = session_two_id;
  INSERT INTO learning_sessions (id, user_id, course_id, session_key, current_video_id, expires_at)
  VALUES (session_three_id, user_id, course_id, session_key_two, video_id, DATE_ADD(UTC_TIMESTAMP(6), INTERVAL 30 MINUTE));
  CALL expect_error(
    'reject_session_video_scope_change_from_null',
    'LEARNING_SESSION_VIDEO_MISMATCH',
    CONCAT('UPDATE learning_sessions SET current_video_id = ''', other_video_id, ''' WHERE id = ''', session_three_id, '''')
  );
  UPDATE learning_sessions SET current_video_id = second_video_id WHERE id = session_three_id;
  INSERT INTO progress_events (id, event_id, session_id, user_id, course_id, video_id, sequence, position_sec, watched_delta_sec, client_occurred_at)
  VALUES (second_event_id, second_event_id, session_three_id, user_id, course_id, second_video_id, 1, 20, 10, UTC_TIMESTAMP(6));
  INSERT INTO progress_events (id, event_id, session_id, user_id, course_id, video_id, sequence, position_sec, watched_delta_sec, client_occurred_at, processing_result)
  VALUES ('26000000-0000-4000-8000-000000000004', '26000000-0000-4000-8000-000000000005', session_three_id, user_id, course_id, second_video_id, 1, 20, 10, UTC_TIMESTAMP(6), 'STALE');

  SET current_step = 'learning_progress_rules';
  INSERT INTO course_learning_records (id, user_id, course_id, status) VALUES (learning_id, user_id, course_id, 'NOT_STARTED');
  UPDATE course_learning_records SET status = 'IN_PROGRESS', started_at = UTC_TIMESTAMP(6), last_learned_at = UTC_TIMESTAMP(6) WHERE id = learning_id;
  CALL expect_error(
    'reject_started_at_regression',
    'COURSE_STARTED_AT_IMMUTABLE',
    CONCAT('UPDATE course_learning_records SET started_at = ''2000-01-01 00:00:00'' WHERE id = ''', learning_id, '''')
  );
  CALL expect_error(
    'reject_last_learned_at_regression',
    'COURSE_LEARNING_MONOTONIC',
    CONCAT('UPDATE course_learning_records SET last_learned_at = ''2000-01-01 00:00:00'' WHERE id = ''', learning_id, '''')
  );
  UPDATE course_learning_records SET last_learned_at = UTC_TIMESTAMP(6) WHERE id = learning_id;
  INSERT INTO video_progress (id, user_id, course_id, video_id, duration_sec, last_watched_at)
  VALUES (progress_id, user_id, course_id, video_id, 100, UTC_TIMESTAMP(6));
  INSERT INTO video_progress (id, user_id, course_id, video_id, duration_sec, last_watched_at)
  VALUES ('25000000-0000-4000-8000-000000000003', other_user_id, other_course_id, other_video_id, 100, UTC_TIMESTAMP(6));
  CALL expect_error(
    'reject_video_duration_change_after_progress',
    'VIDEO_DURATION_IMMUTABLE',
    CONCAT('UPDATE videos SET duration_sec = 101 WHERE id = ''', other_video_id, '''')
  );
  CALL expect_error(
    'reject_video_dimensions_change_after_progress',
    'VIDEO_DIMENSIONS_IMMUTABLE',
    CONCAT('UPDATE videos SET height = 721 WHERE id = ''', other_video_id, '''')
  );
  CALL expect_error(
    'reject_video_regress_to_failed_after_progress',
    'VIDEO_READY_IMMUTABLE',
    CONCAT('UPDATE videos SET status = ''FAILED'', failure_reason = ''asr failed'' WHERE id = ''', other_video_id, '''')
  );
  CALL expect_error(
    'reject_progress_course_scope_change',
    'PROGRESS_RESOURCE_MISMATCH',
    CONCAT('UPDATE video_progress SET course_id = ''', other_course_id, ''' WHERE id = ''', progress_id, '''')
  );
  CALL expect_error(
    'reject_progress_position_overrun',
    '%ck_video_progress_position%',
    CONCAT('UPDATE video_progress SET position_sec = 101 WHERE id = ''', progress_id, '''')
  );
  UPDATE video_progress SET valid_watched_sec = 10 WHERE id = progress_id;
  CALL expect_error(
    'reject_watched_time_regression',
    'VIDEO_PROGRESS_MONOTONIC',
    CONCAT('UPDATE video_progress SET valid_watched_sec = 9 WHERE id = ''', progress_id, '''')
  );
  CALL expect_error(
    'reject_last_watched_at_regression',
    'VIDEO_PROGRESS_MONOTONIC',
    CONCAT('UPDATE video_progress SET last_watched_at = ''2000-01-01 00:00:00'' WHERE id = ''', progress_id, '''')
  );
  -- last_watched_at is NOT NULL, so the first value is written by INSERT (the progress rows above).
  -- The trigger's OLD IS NOT NULL guard keeps a NULL -> value first write legal; only a backwards
  -- move is rejected, while keeping or advancing the server timestamp stays allowed.
  UPDATE video_progress SET last_watched_at = DATE_ADD(last_watched_at, INTERVAL 1 SECOND) WHERE id = progress_id;
  IF (SELECT last_watched_at FROM video_progress WHERE id = progress_id) IS NULL THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'ASSERT_FAILED last_watched_at_first_write';
  END IF;
  CALL expect_error(
    'reject_premature_course_completion',
    'COURSE_COMPLETION_PRECONDITION',
    CONCAT('UPDATE course_learning_records SET status = ''COMPLETED'', completed_at = UTC_TIMESTAMP(6), last_learned_at = UTC_TIMESTAMP(6) WHERE id = ''', learning_id, '''')
  );
  UPDATE video_progress SET status = 'COMPLETED', completed_at = UTC_TIMESTAMP(6), position_sec = 100, valid_watched_sec = 90 WHERE id = progress_id;
  UPDATE video_progress SET valid_watched_sec = 150 WHERE id = progress_id;
  INSERT INTO video_progress (id, user_id, course_id, video_id, duration_sec, valid_watched_sec, status, completed_at, last_watched_at)
  VALUES (second_progress_id, user_id, course_id, second_video_id, 100, 100, 'COMPLETED', UTC_TIMESTAMP(6), UTC_TIMESTAMP(6));
  UPDATE course_learning_records
  SET status = 'COMPLETED', completed_at = UTC_TIMESTAMP(6), last_learned_at = UTC_TIMESTAMP(6)
  WHERE id = learning_id;
  CALL expect_error(
    'reject_completed_at_mutation',
    'COURSE_COMPLETION_MONOTONIC',
    CONCAT('UPDATE course_learning_records SET completed_at = ''2000-01-01 00:00:00'' WHERE id = ''', learning_id, '''')
  );
  CALL expect_error(
    'reject_last_learned_at_regression_after_completion',
    'COURSE_LEARNING_MONOTONIC',
    CONCAT('UPDATE course_learning_records SET last_learned_at = ''2000-01-01 00:00:00'' WHERE id = ''', learning_id, '''')
  );
  CALL expect_error(
    'reject_video_completion_regression',
    'VIDEO_COMPLETION_MONOTONIC',
    CONCAT('UPDATE video_progress SET status = ''IN_PROGRESS'', completed_at = NULL WHERE id = ''', progress_id, '''')
  );
  CALL expect_error(
    'reject_course_completion_regression',
    'COURSE_COMPLETION_MONOTONIC',
    CONCAT('UPDATE course_learning_records SET status = ''IN_PROGRESS'', completed_at = NULL WHERE id = ''', learning_id, '''')
  );
  CALL expect_error(
    'reject_non_initial_learning_record_insert',
    'COURSE_LEARNING_REQUIRES_UPDATE',
    CONCAT('INSERT INTO course_learning_records (id, user_id, course_id, status, started_at, last_learned_at)
      VALUES (''', other_learning_id, ''', ''', other_user_id, ''', ''', course_id, ''', ''IN_PROGRESS'', UTC_TIMESTAMP(6), UTC_TIMESTAMP(6))')
  );

  SET current_step = 'media_job_deduplication';
  INSERT INTO media_jobs (id, type, video_id, resource_id, content_version, status)
  VALUES (media_job_id, 'VIDEO_METADATA', video_id, video_id, 0, 'PENDING');
  CALL expect_error(
    'reject_duplicate_media_job',
    'MEDIA_JOB_DUPLICATE',
    CONCAT('INSERT INTO media_jobs (id, type, video_id, resource_id, content_version, status)
      VALUES (''2D000000-0000-4000-8000-000000000003'', ''VIDEO_METADATA'', ''', video_id, ''', ''', video_id, ''', 0, ''PENDING'')')
  );
  UPDATE media_jobs SET status = 'RUNNING', attempt_count = 1, started_at = UTC_TIMESTAMP(6) WHERE id = media_job_id;
  UPDATE media_jobs SET status = 'FAILED', finished_at = UTC_TIMESTAMP(6), last_error = 'test failure' WHERE id = media_job_id;
  CALL expect_error(
    'reject_failed_media_job_revival',
    'MEDIA_JOB_TERMINAL_IMMUTABLE',
    CONCAT('UPDATE media_jobs SET status = ''RUNNING'' WHERE id = ''', media_job_id, '''')
  );
  INSERT INTO media_jobs (id, type, video_id, resource_id, content_version, status)
  VALUES (media_retry_id, 'VIDEO_METADATA', video_id, video_id, 0, 'PENDING');
  CALL expect_error(
    'reject_media_attempt_count_jump',
    'MEDIA_JOB_ATTEMPT_INVALID',
    CONCAT('UPDATE media_jobs SET status = ''RUNNING'', attempt_count = 2 WHERE id = ''', media_retry_id, '''')
  );
  UPDATE media_jobs SET status = 'RUNNING', attempt_count = 1, started_at = UTC_TIMESTAMP(6) WHERE id = media_retry_id;
  UPDATE media_jobs SET status = 'RETRY_WAIT' WHERE id = media_retry_id;
  UPDATE media_jobs SET status = 'RUNNING', attempt_count = 2 WHERE id = media_retry_id;
  UPDATE media_jobs SET status = 'SUCCEEDED', finished_at = UTC_TIMESTAMP(6) WHERE id = media_retry_id;
  CALL expect_error(
    'reject_succeeded_media_job_revival',
    'MEDIA_JOB_TERMINAL_IMMUTABLE',
    CONCAT('UPDATE media_jobs SET status = ''FAILED'', finished_at = UTC_TIMESTAMP(6) WHERE id = ''', media_retry_id, '''')
  );
  INSERT INTO media_jobs (id, type, video_id, resource_id, content_version, status)
  VALUES (media_cancelled_id, 'ASR', video_id, video_id, 1, 'PENDING');
  UPDATE media_jobs SET status = 'RUNNING', attempt_count = 1, started_at = UTC_TIMESTAMP(6) WHERE id = media_cancelled_id;
  UPDATE media_jobs SET status = 'CANCELLED', finished_at = UTC_TIMESTAMP(6) WHERE id = media_cancelled_id;
  CALL expect_error(
    'reject_cancelled_media_job_revival',
    'MEDIA_JOB_TERMINAL_IMMUTABLE',
    CONCAT('UPDATE media_jobs SET status = ''PENDING'' WHERE id = ''', media_cancelled_id, '''')
  );
  INSERT INTO media_jobs (id, type, video_id, resource_id, content_version, status)
  VALUES ('2D000000-0000-4000-8000-000000000013', 'ASR', video_id, video_id, 1, 'PENDING');
  IF (SELECT active_video_slot FROM media_jobs WHERE id = media_cancelled_id) IS NOT NULL
    OR (SELECT active_video_slot FROM media_jobs
        WHERE id = '2D000000-0000-4000-8000-000000000013') <> 1 THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'ASSERT_FAILED media_terminal_slot_release';
  END IF;
  UPDATE media_jobs SET status = 'CANCELLED', started_at = UTC_TIMESTAMP(6),
    finished_at = UTC_TIMESTAMP(6)
  WHERE id = '2D000000-0000-4000-8000-000000000013';

  SET current_step = 'quiz_snapshot_and_submission_lock';
  INSERT INTO quizzes (id, course_id, enabled, title, description) VALUES (quiz_id, course_id, 1, 'Schema Quiz', 'Optional quiz');
  INSERT INTO quiz_questions (id, quiz_id, type, stem, score, sort_order)
  VALUES (question_id, quiz_id, 'SINGLE_CHOICE', 'Question stem', 10, 1);
  INSERT INTO quiz_options (id, question_id, text, is_correct, sort_order) VALUES
    (option_one_id, question_id, 'Option A', 0, 1),
    (option_two_id, question_id, 'Option B', 1, 2);
  INSERT INTO quiz_attempts (id, quiz_id, user_id, question_snapshot)
  VALUES (attempt_id, quiz_id, user_id, JSON_ARRAY(JSON_OBJECT(
    'questionId', question_id,
    'type', 'SINGLE_CHOICE',
    'stem', 'Question stem',
    'score', 10,
    'options', JSON_ARRAY(
      JSON_OBJECT('optionId', option_one_id, 'text', 'Option A', 'correct', 0),
      JSON_OBJECT('optionId', option_two_id, 'text', 'Option B', 'correct', 1)
    )
  )));
  INSERT INTO quiz_attempts (id, quiz_id, user_id, question_snapshot)
  SELECT invalid_answer_attempt_id, quiz_id, other_user_id, question_snapshot
  FROM quiz_attempts WHERE id = attempt_id;
  CALL expect_error(
    'reject_answer_score_above_snapshot_on_insert',
    'QUIZ_SCORE_INVALID',
    CONCAT('INSERT INTO quiz_answers (id, attempt_id, question_id, selected_option_ids, earned_score, question_snapshot)
      VALUES (''', invalid_answer_id, ''', ''', invalid_answer_attempt_id, ''', ''', question_id, ''', JSON_ARRAY(''', option_two_id, '''), 11,
      (SELECT JSON_EXTRACT(question_snapshot, ''$[0]'') FROM quiz_attempts WHERE id = ''', invalid_answer_attempt_id, '''))')
  );
  DELETE FROM quiz_attempts WHERE id = invalid_answer_attempt_id;
  INSERT INTO quiz_answers (id, attempt_id, question_id, selected_option_ids, question_snapshot)
  SELECT answer_id, attempt_id, question_id, JSON_ARRAY(option_two_id), JSON_EXTRACT(question_snapshot, '$[0]')
  FROM quiz_attempts WHERE id = attempt_id;
  CALL expect_error(
    'reject_answer_snapshot_mismatch',
    'QUIZ_ANSWER_SNAPSHOT_MISMATCH',
    CONCAT('UPDATE quiz_answers SET question_snapshot = JSON_OBJECT(''questionId'', ''', question_id, ''', ''stem'', ''Changed stem'', ''score'', 10)
      WHERE id = ''', answer_id, '''')
  );
  CALL expect_error(
    'reject_answer_score_above_snapshot_on_update',
    'QUIZ_SCORE_INVALID',
    CONCAT('UPDATE quiz_answers SET earned_score = 11 WHERE id = ''', answer_id, '''')
  );
  CALL expect_error(
    'reject_submit_without_scores',
    'SUBMITTED_ATTEMPT_ANSWERS_REQUIRED',
    CONCAT('UPDATE quiz_attempts SET status = ''SUBMITTED'', score = 10, total_score = 10, submitted_at = UTC_TIMESTAMP(6) WHERE id = ''', attempt_id, '''')
  );
  CALL expect_error(
    'reject_option_from_another_question',
    'QUIZ_OPTION_MISMATCH',
    CONCAT('UPDATE quiz_answers SET selected_option_ids = JSON_ARRAY(''29000000-0000-4000-8000-000000000099'') WHERE id = ''', answer_id, '''')
  );
  UPDATE quiz_answers SET earned_score = 10 WHERE id = answer_id;
  CALL expect_error(
    'reject_total_score_mismatch',
    'QUIZ_SCORE_INVALID',
    CONCAT('UPDATE quiz_attempts SET status = ''SUBMITTED'', score = 10, total_score = 11, submitted_at = UTC_TIMESTAMP(6) WHERE id = ''', attempt_id, '''')
  );
  CALL expect_error(
    'reject_answer_score_sum_mismatch',
    'QUIZ_SCORE_INVALID',
    CONCAT('UPDATE quiz_attempts SET status = ''SUBMITTED'', score = 9, total_score = 10, submitted_at = UTC_TIMESTAMP(6) WHERE id = ''', attempt_id, '''')
  );
  UPDATE quiz_attempts SET status = 'SUBMITTED', score = 10, total_score = 10, submitted_at = UTC_TIMESTAMP(6) WHERE id = attempt_id;
  CALL expect_error(
    'reject_submitted_answer_mutation',
    'SUBMITTED_ANSWER_LOCKED',
    CONCAT('UPDATE quiz_answers SET selected_option_ids = JSON_ARRAY(''', option_one_id, ''') WHERE id = ''', answer_id, '''')
  );
  CALL expect_error(
    'reject_submitted_attempt_mutation',
    'SUBMITTED_ATTEMPT_LOCKED',
    CONCAT('UPDATE quiz_attempts SET score = 9 WHERE id = ''', attempt_id, '''')
  );
  INSERT INTO quiz_attempts (id, quiz_id, user_id, status, question_snapshot)
  VALUES (active_attempt_id, quiz_id, other_user_id, 'STARTED', JSON_ARRAY());
  CALL expect_error(
    'reject_question_delete_with_active_attempt',
    'QUIZ_QUESTION_HAS_ACTIVE_ATTEMPTS',
    CONCAT('DELETE FROM quiz_questions WHERE id = ''', question_id, '''')
  );
  CALL expect_error(
    'reject_option_delete_with_active_attempt',
    'QUIZ_OPTION_HAS_ACTIVE_ATTEMPTS',
    CONCAT('DELETE FROM quiz_options WHERE id = ''', option_one_id, '''')
  );
  DELETE FROM quiz_attempts WHERE id = active_attempt_id;
  UPDATE quiz_questions SET stem = 'Edited live question' WHERE id = question_id;
  IF (SELECT JSON_UNQUOTE(JSON_EXTRACT(question_snapshot, '$[0].stem')) FROM quiz_attempts WHERE id = attempt_id) <> 'Question stem' THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'ASSERT_FAILED quiz_attempt_snapshot_changed';
  END IF;
  DELETE FROM quiz_options WHERE id IN (option_one_id, option_two_id);
  DELETE FROM quiz_questions WHERE id = question_id;
  IF NOT EXISTS (
    SELECT 1 FROM quiz_answers
    WHERE id = answer_id AND JSON_UNQUOTE(JSON_EXTRACT(question_snapshot, '$.stem')) = 'Question stem'
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'ASSERT_FAILED quiz_answer_snapshot_deleted';
  END IF;

  SET current_step = 'rating_comment_reply_and_moderation_audit';
  INSERT INTO course_ratings (id, course_id, user_id, rating)
  VALUES (review_id, course_id, user_id, 10);
  CALL expect_error(
    'reject_rating_above_ten',
    '%ck_course_ratings_rating%',
    CONCAT('INSERT INTO course_ratings (id, course_id, user_id, rating)
      VALUES (''', invalid_rating_id, ''', ''', course_id, ''', ''', other_user_id, ''', 11)')
  );
  INSERT INTO course_comments (id, course_id, user_id, content)
  VALUES (review_id, course_id, user_id, 'Very useful course');
  CALL expect_error(
    'reject_reply_from_non_owner',
    'REPLY_OWNER_MISMATCH',
    CONCAT('INSERT INTO course_comments (id, course_id, user_id, parent_id, content)
      VALUES (''', reply_id, ''', ''', course_id, ''', ''', other_user_id, ''', ''', review_id, ''', ''Wrong owner'')')
  );
  INSERT INTO course_comments (id, course_id, user_id, parent_id, content)
  VALUES (reply_id, course_id, user_id, review_id, 'Thank you');
  INSERT INTO course_comments (id, course_id, user_id, content)
  VALUES (self_comment_id, course_id, other_user_id, 'Self reply comment');
  INSERT INTO course_comments (id, course_id, user_id, parent_id, content)
  VALUES (self_reply_id, course_id, other_user_id, self_comment_id, 'Self reply');
  UPDATE course_comments SET moderation_status = 'HIDDEN', moderation_version = 1 WHERE id = review_id;
  INSERT INTO course_comment_moderation_records (id, comment_id, operator_id, action, reason)
  VALUES (moderation_id, review_id, other_user_id, 'HIDE', 'Moderation test');
  CALL expect_error(
    'reject_moderation_record_mutation',
    'AUDIT_RECORD_APPEND_ONLY',
    CONCAT('UPDATE course_comment_moderation_records SET reason = ''changed'' WHERE id = ''', moderation_id, '''')
  );

  SET current_step = 'catalog_view_aggregation';
  INSERT INTO learning_sessions (id, user_id, course_id, session_key, current_video_id, expires_at)
  VALUES ('24000000-0000-4000-8000-000000000006', other_user_id, course_id, '31000000-0000-4000-8000-000000000006', video_id, DATE_ADD(UTC_TIMESTAMP(6), INTERVAL 30 MINUTE));
  INSERT INTO course_ratings (id, course_id, user_id, rating)
  VALUES ('2E000000-0000-4000-8000-000000000002', course_id, other_user_id, 8);
  IF EXISTS (
    SELECT 1 FROM v_course_catalog
    WHERE course_id IN ('20000000-0000-4000-8000-000000000002','20000000-0000-4000-8000-000000000003')
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'ASSERT_FAILED catalog_includes_unpublished_course';
  END IF;
  IF (SELECT total_duration_sec FROM v_course_catalog WHERE course_id = '20000000-0000-4000-8000-000000000001') <> 200 THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'ASSERT_FAILED catalog_duration_fanout';
  END IF;
  IF (SELECT learner_count FROM v_course_catalog WHERE course_id = '20000000-0000-4000-8000-000000000001') <> 2
    OR (SELECT rating_count FROM v_course_catalog WHERE course_id = '20000000-0000-4000-8000-000000000001') <> 2 THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'ASSERT_FAILED catalog_counts';
  END IF;

  SET current_step = 'offline_nonstructural_edits_after_learning';
  UPDATE courses SET status = 'OFFLINE' WHERE id = course_id;
  UPDATE course_chapters SET title = 'Chapter One Revised Again', sort_order = 2 WHERE id = chapter_id;
  UPDATE videos SET title = 'Video One Revised', sort_order = 3 WHERE id = video_id;

  ROLLBACK;
END$$

DELIMITER ;

CALL run_schema_tests();
DROP PROCEDURE run_schema_tests;
DROP PROCEDURE expect_error;

SELECT 'SCHEMA_CONSTRAINT_TESTS_PASSED' AS result;
