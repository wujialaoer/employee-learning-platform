-- Enterprise Employee Learning Platform / MariaDB 13.0.2
-- Run against an empty database created with utf8mb4_0900_ai_ci.

SET NAMES utf8mb4;
SET time_zone = '+00:00';

CREATE TABLE IF NOT EXISTS roles (
  id CHAR(36) NOT NULL,
  code VARCHAR(32) NOT NULL,
  name VARCHAR(64) NOT NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uk_roles_code (code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS users (
  id CHAR(36) NOT NULL,
  username VARCHAR(50) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  password_hash VARCHAR(255) NOT NULL,
  display_name VARCHAR(64) NOT NULL,
  status ENUM('ENABLED','DISABLED') NOT NULL DEFAULT 'ENABLED',
  must_change_password TINYINT(1) NOT NULL DEFAULT 0,
  version BIGINT UNSIGNED NOT NULL DEFAULT 0,
  created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  last_login_at DATETIME(6) NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uk_users_username (username),
  KEY idx_users_status_name (status, display_name),
  CONSTRAINT ck_users_username CHECK (CHAR_LENGTH(TRIM(username)) BETWEEN 3 AND 50),
  CONSTRAINT ck_users_display_name CHECK (CHAR_LENGTH(TRIM(display_name)) BETWEEN 1 AND 64),
  CONSTRAINT ck_users_password_hash CHECK (CHAR_LENGTH(password_hash) BETWEEN 1 AND 255)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS user_roles (
  user_id CHAR(36) NOT NULL,
  role_id CHAR(36) NOT NULL,
  created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  PRIMARY KEY (user_id, role_id),
  KEY idx_user_roles_role_user (role_id, user_id),
  CONSTRAINT fk_user_roles_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT fk_user_roles_role FOREIGN KEY (role_id) REFERENCES roles(id) ON DELETE RESTRICT ON UPDATE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS sessions (
  id CHAR(36) NOT NULL,
  token_hash CHAR(64) NOT NULL,
  csrf_token_hash CHAR(64) NOT NULL,
  user_id CHAR(36) NOT NULL,
  expires_at DATETIME(6) NOT NULL,
  last_seen_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  revoked_at DATETIME(6) NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uk_sessions_token_hash (token_hash),
  KEY idx_sessions_user_expiry (user_id, expires_at),
  KEY idx_sessions_expiry (expires_at),
  CONSTRAINT fk_sessions_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE ON UPDATE RESTRICT,
  CONSTRAINT ck_sessions_expiry CHECK (expires_at > created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS course_categories (
  id CHAR(36) NOT NULL,
  name VARCHAR(50) NOT NULL,
  sort_order INT NOT NULL DEFAULT 0,
  enabled TINYINT(1) NOT NULL DEFAULT 1,
  version BIGINT UNSIGNED NOT NULL DEFAULT 0,
  created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (id),
  UNIQUE KEY uk_categories_name (name),
  KEY idx_categories_enabled_sort (enabled, sort_order, name),
  CONSTRAINT ck_categories_name CHECK (CHAR_LENGTH(TRIM(name)) BETWEEN 1 AND 50),
  CONSTRAINT ck_categories_sort CHECK (sort_order >= 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS courses (
  id CHAR(36) NOT NULL,
  lecturer_id CHAR(36) NOT NULL,
  category_id CHAR(36) NOT NULL,
  title VARCHAR(100) NOT NULL,
  summary TEXT NOT NULL,
  status ENUM('DRAFT','PENDING_REVIEW','PUBLISHED','REJECTED','OFFLINE') NOT NULL DEFAULT 'DRAFT',
  sensitivity ENUM('NORMAL','SENSITIVE') NOT NULL DEFAULT 'NORMAL',
  approved_version BIGINT UNSIGNED NULL,
  version BIGINT UNSIGNED NOT NULL DEFAULT 0,
  cover_status ENUM('PENDING','READY','PLACEHOLDER') NOT NULL DEFAULT 'PENDING',
  cover_object_key VARCHAR(512) NULL,
  source_video_id CHAR(36) NULL,
  submitted_at DATETIME(6) NULL,
  reviewed_at DATETIME(6) NULL,
  rejection_reason VARCHAR(1000) NULL,
  published_at DATETIME(6) NULL,
  created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (id),
  KEY idx_courses_public (status, published_at, id),
  KEY idx_courses_category_public (category_id, status, published_at),
  KEY idx_courses_title (title),
  FULLTEXT KEY ft_courses_title_summary (title, summary),
  KEY idx_courses_lecturer_status_updated (lecturer_id, status, updated_at),
  KEY idx_courses_source_video (source_video_id),
  CONSTRAINT fk_courses_lecturer FOREIGN KEY (lecturer_id) REFERENCES users(id) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT fk_courses_category FOREIGN KEY (category_id) REFERENCES course_categories(id) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT ck_courses_title CHECK (CHAR_LENGTH(TRIM(title)) BETWEEN 1 AND 100),
  CONSTRAINT ck_courses_summary CHECK (CHAR_LENGTH(summary) BETWEEN 1 AND 5000),
  CONSTRAINT ck_courses_cover CHECK (
    (cover_status = 'READY' AND cover_object_key IS NOT NULL)
    OR (cover_status IN ('PENDING','PLACEHOLDER') AND cover_object_key IS NULL)
  ),
  CONSTRAINT ck_courses_rejection CHECK (rejection_reason IS NULL OR CHAR_LENGTH(TRIM(rejection_reason)) BETWEEN 1 AND 1000),
  CONSTRAINT ck_courses_review_times CHECK (
    (status IN ('DRAFT','PENDING_REVIEW') OR reviewed_at IS NOT NULL)
    AND (status <> 'PENDING_REVIEW' OR submitted_at IS NOT NULL)
    AND (submitted_at IS NULL OR submitted_at <= updated_at)
    AND (reviewed_at IS NULL OR submitted_at IS NOT NULL)
    AND (reviewed_at IS NULL OR reviewed_at >= submitted_at)
  ),
  CONSTRAINT ck_courses_published CHECK (
    status <> 'PUBLISHED' OR (published_at IS NOT NULL AND approved_version = version)
  ),
  CONSTRAINT ck_courses_approved_version CHECK (
    approved_version IS NULL OR approved_version <= version
  )
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS course_chapters (
  id CHAR(36) NOT NULL,
  course_id CHAR(36) NOT NULL,
  title VARCHAR(100) NOT NULL,
  sort_order INT NOT NULL DEFAULT 0,
  enabled TINYINT(1) NOT NULL DEFAULT 1,
  version BIGINT UNSIGNED NOT NULL DEFAULT 0,
  created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (id),
  UNIQUE KEY uk_chapters_course_sort (course_id, sort_order),
  KEY idx_chapters_course_enabled_sort (course_id, enabled, sort_order),
  CONSTRAINT fk_chapters_course FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT ck_chapters_title CHECK (CHAR_LENGTH(TRIM(title)) BETWEEN 1 AND 100)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS videos (
  id CHAR(36) NOT NULL,
  chapter_id CHAR(36) NOT NULL,
  title VARCHAR(100) NOT NULL,
  object_key VARCHAR(512) NOT NULL,
  file_name VARCHAR(255) NOT NULL,
  size_bytes BIGINT UNSIGNED NOT NULL,
  content_type VARCHAR(100) NOT NULL,
  duration_sec INT UNSIGNED NULL,
  width INT UNSIGNED NULL,
  height INT UNSIGNED NULL,
  status ENUM('UPLOADING','PROCESSING','READY','FAILED') NOT NULL DEFAULT 'UPLOADING',
  is_required TINYINT(1) NOT NULL DEFAULT 0,
  enabled TINYINT(1) NOT NULL DEFAULT 1,
  sort_order INT NOT NULL DEFAULT 0,
  version BIGINT UNSIGNED NOT NULL DEFAULT 0,
  failure_reason VARCHAR(1000) NULL,
  created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (id),
  UNIQUE KEY uk_videos_chapter_sort (chapter_id, sort_order),
  UNIQUE KEY uk_videos_object_key (object_key),
  KEY idx_videos_status_enabled (status, enabled),
  CONSTRAINT fk_videos_chapter FOREIGN KEY (chapter_id) REFERENCES course_chapters(id) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT ck_videos_title CHECK (CHAR_LENGTH(TRIM(title)) BETWEEN 1 AND 100),
  CONSTRAINT ck_videos_file CHECK (size_bytes > 0 AND CHAR_LENGTH(object_key) BETWEEN 1 AND 512),
  CONSTRAINT ck_videos_metadata CHECK (
    (status = 'READY' AND duration_sec > 0 AND width > 0 AND height > 0 AND failure_reason IS NULL)
    OR (status IN ('UPLOADING','PROCESSING','FAILED') AND (duration_sec IS NULL OR duration_sec > 0) AND width IS NULL AND height IS NULL)
  ),
  CONSTRAINT ck_videos_required CHECK (is_required = 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- videos is created later because courses references its automatic cover source.
-- Keep this circular foreign key idempotent when install.sql is rerun.
SET @courses_source_video_fk_sql := IF(
  EXISTS (
    SELECT 1 FROM information_schema.TABLE_CONSTRAINTS
    WHERE CONSTRAINT_SCHEMA = DATABASE()
      AND TABLE_NAME = 'courses'
      AND CONSTRAINT_NAME = 'fk_courses_source_video'
      AND CONSTRAINT_TYPE = 'FOREIGN KEY'
  ),
  'SELECT 1',
  'ALTER TABLE courses ADD CONSTRAINT fk_courses_source_video FOREIGN KEY (source_video_id) REFERENCES videos(id) ON DELETE SET NULL ON UPDATE RESTRICT'
);
PREPARE courses_source_video_fk_stmt FROM @courses_source_video_fk_sql;
EXECUTE courses_source_video_fk_stmt;
DEALLOCATE PREPARE courses_source_video_fk_stmt;

CREATE TABLE IF NOT EXISTS course_audit_records (
  id CHAR(36) NOT NULL,
  course_id CHAR(36) NOT NULL,
  operator_id CHAR(36) NOT NULL,
  action ENUM('SUBMIT','APPROVE','REJECT','OFFLINE','REPUBLISH','EDIT') NOT NULL,
  from_status ENUM('DRAFT','PENDING_REVIEW','PUBLISHED','REJECTED','OFFLINE') NULL,
  to_status ENUM('DRAFT','PENDING_REVIEW','PUBLISHED','REJECTED','OFFLINE') NOT NULL,
  reason VARCHAR(1000) NULL,
  course_version BIGINT UNSIGNED NOT NULL,
  request_id VARCHAR(64) NULL,
  created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  PRIMARY KEY (id),
  KEY idx_course_audit_course_time (course_id, created_at, id),
  KEY idx_course_audit_operator_time (operator_id, created_at),
  CONSTRAINT fk_course_audit_course FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT fk_course_audit_operator FOREIGN KEY (operator_id) REFERENCES users(id) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT ck_course_audit_reason CHECK (action <> 'REJECT' OR CHAR_LENGTH(TRIM(reason)) BETWEEN 1 AND 1000)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS learning_sessions (
  id CHAR(36) NOT NULL,
  user_id CHAR(36) NOT NULL,
  course_id CHAR(36) NOT NULL,
  session_key CHAR(36) NOT NULL,
  current_video_id CHAR(36) NULL,
  status ENUM('ACTIVE','EXPIRED','SUPERSEDED') NOT NULL DEFAULT 'ACTIVE',
  superseded_by CHAR(36) NULL,
  started_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  last_activity_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  expires_at DATETIME(6) NOT NULL,
  active_course_slot TINYINT(1) GENERATED ALWAYS AS (IF(status = 'ACTIVE', 1, NULL)) STORED,
  active_key_slot TINYINT(1) GENERATED ALWAYS AS (IF(status = 'ACTIVE', 1, NULL)) STORED,
  PRIMARY KEY (id),
  UNIQUE KEY uk_learning_sessions_active_course (user_id, course_id, active_course_slot),
  UNIQUE KEY uk_learning_sessions_active_key (user_id, course_id, session_key, active_key_slot),
  KEY idx_learning_sessions_user_course_key (user_id, course_id, session_key, status, expires_at),
  KEY idx_learning_sessions_course_start (course_id, started_at),
  KEY idx_learning_sessions_user_start (user_id, started_at),
  KEY idx_learning_sessions_expiry (expires_at, status),
  KEY idx_learning_sessions_current_video (current_video_id),
  CONSTRAINT fk_learning_sessions_superseded_by FOREIGN KEY (superseded_by) REFERENCES learning_sessions(id) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT fk_learning_sessions_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT fk_learning_sessions_course FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT fk_learning_sessions_video FOREIGN KEY (current_video_id) REFERENCES videos(id) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT ck_learning_sessions_time CHECK (
    expires_at > started_at
    AND last_activity_at >= started_at
    AND ((status = 'ACTIVE' AND superseded_by IS NULL) OR (status = 'EXPIRED' AND superseded_by IS NULL) OR (status = 'SUPERSEDED' AND superseded_by IS NOT NULL))
  )
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS course_learning_records (
  id CHAR(36) NOT NULL,
  user_id CHAR(36) NOT NULL,
  course_id CHAR(36) NOT NULL,
  status ENUM('NOT_STARTED','IN_PROGRESS','COMPLETED') NOT NULL DEFAULT 'NOT_STARTED',
  started_at DATETIME(6) NULL,
  last_learned_at DATETIME(6) NULL,
  completed_at DATETIME(6) NULL,
  version BIGINT UNSIGNED NOT NULL DEFAULT 0,
  created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (id),
  UNIQUE KEY uk_course_learning_user_course (user_id, course_id),
  KEY idx_course_learning_user_updated (user_id, last_learned_at),
  KEY idx_course_learning_course_status (course_id, status),
  CONSTRAINT fk_course_learning_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT fk_course_learning_course FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT ck_course_learning_time CHECK (
    (status = 'NOT_STARTED' AND started_at IS NULL AND last_learned_at IS NULL AND completed_at IS NULL)
    OR (status = 'IN_PROGRESS' AND started_at IS NOT NULL AND last_learned_at IS NOT NULL AND completed_at IS NULL)
    OR (status = 'COMPLETED' AND started_at IS NOT NULL AND last_learned_at IS NOT NULL AND completed_at IS NOT NULL AND completed_at <= last_learned_at)
  )
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS video_progress (
  id CHAR(36) NOT NULL,
  user_id CHAR(36) NOT NULL,
  course_id CHAR(36) NOT NULL,
  video_id CHAR(36) NOT NULL,
  position_sec DECIMAL(12,2) NOT NULL DEFAULT 0,
  duration_sec INT UNSIGNED NOT NULL,
  valid_watched_sec DECIMAL(14,2) NOT NULL DEFAULT 0,
  status ENUM('NOT_STARTED','IN_PROGRESS','COMPLETED') NOT NULL DEFAULT 'NOT_STARTED',
  completed_at DATETIME(6) NULL,
  last_sequence BIGINT UNSIGNED NOT NULL DEFAULT 0,
  last_watched_at DATETIME(6) NOT NULL,
  version BIGINT UNSIGNED NOT NULL DEFAULT 0,
  created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (id),
  UNIQUE KEY uk_video_progress_user_course_video (user_id, course_id, video_id),
  KEY idx_video_progress_user_course_status (user_id, course_id, status),
  KEY idx_video_progress_video_status (video_id, status),
  KEY idx_video_progress_user_last_watched (user_id, last_watched_at),
  CONSTRAINT fk_video_progress_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT fk_video_progress_course FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT fk_video_progress_video FOREIGN KEY (video_id) REFERENCES videos(id) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT ck_video_progress_position CHECK (position_sec >= 0 AND position_sec <= duration_sec),
  CONSTRAINT ck_video_progress_watched CHECK (valid_watched_sec >= 0),
  CONSTRAINT ck_video_progress_completed CHECK (
    (status = 'COMPLETED') = (completed_at IS NOT NULL)
  )
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS progress_events (
  id CHAR(36) NOT NULL,
  event_id CHAR(36) NOT NULL,
  session_id CHAR(36) NOT NULL,
  user_id CHAR(36) NOT NULL,
  course_id CHAR(36) NOT NULL,
  video_id CHAR(36) NOT NULL,
  sequence BIGINT UNSIGNED NOT NULL,
  position_sec DECIMAL(12,2) NOT NULL,
  watched_delta_sec DECIMAL(10,2) NOT NULL,
  client_occurred_at DATETIME(6) NOT NULL,
  received_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  processing_result ENUM('APPLIED','STALE') NOT NULL DEFAULT 'APPLIED',
  PRIMARY KEY (id),
  UNIQUE KEY uk_progress_events_event (event_id),
  KEY idx_progress_events_user_course_video_sequence (user_id, course_id, video_id, sequence),
  KEY idx_progress_events_user_course_received (user_id, course_id, received_at),
  KEY idx_progress_events_received (received_at),
  CONSTRAINT fk_progress_events_session FOREIGN KEY (session_id) REFERENCES learning_sessions(id) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT fk_progress_events_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT fk_progress_events_course FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT fk_progress_events_video FOREIGN KEY (video_id) REFERENCES videos(id) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT ck_progress_events_position CHECK (position_sec >= 0),
  CONSTRAINT ck_progress_events_delta CHECK (watched_delta_sec >= 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS course_ratings (
  id CHAR(36) NOT NULL,
  course_id CHAR(36) NOT NULL,
  user_id CHAR(36) NOT NULL,
  rating TINYINT UNSIGNED NOT NULL,
  created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  PRIMARY KEY (id),
  UNIQUE KEY uk_course_ratings_user_course (user_id, course_id),
  KEY idx_course_ratings_course_time (course_id, created_at, id),
  KEY idx_course_ratings_user_time (user_id, created_at),
  CONSTRAINT fk_course_ratings_course FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT fk_course_ratings_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT ck_course_ratings_rating CHECK (rating BETWEEN 1 AND 10)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS course_comments (
  id CHAR(36) NOT NULL,
  course_id CHAR(36) NOT NULL,
  user_id CHAR(36) NOT NULL,
  parent_id CHAR(36) NULL,
  content TEXT NOT NULL,
  moderation_status ENUM('VISIBLE','HIDDEN') NOT NULL DEFAULT 'VISIBLE',
  moderation_version BIGINT UNSIGNED NOT NULL DEFAULT 0,
  version BIGINT UNSIGNED NOT NULL DEFAULT 0,
  created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (id),
  KEY idx_course_comments_public (course_id, parent_id, moderation_status, created_at, id),
  KEY idx_course_comments_user_time (user_id, created_at),
  KEY idx_course_comments_parent_time (parent_id, created_at, id),
  CONSTRAINT fk_course_comments_course FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT fk_course_comments_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT fk_course_comments_parent FOREIGN KEY (parent_id) REFERENCES course_comments(id) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT ck_course_comments_content CHECK (CHAR_LENGTH(TRIM(content)) BETWEEN 1 AND 1000)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS course_comment_moderation_records (
  id CHAR(36) NOT NULL,
  comment_id CHAR(36) NOT NULL,
  operator_id CHAR(36) NOT NULL,
  action ENUM('HIDE','RESTORE') NOT NULL,
  reason VARCHAR(1000) NOT NULL,
  request_id VARCHAR(64) NULL,
  created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  PRIMARY KEY (id),
  KEY idx_course_comment_moderation_comment_time (comment_id, created_at, id),
  KEY idx_course_comment_moderation_operator_time (operator_id, created_at),
  CONSTRAINT fk_course_comment_moderation_comment FOREIGN KEY (comment_id) REFERENCES course_comments(id) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT fk_course_comment_moderation_operator FOREIGN KEY (operator_id) REFERENCES users(id) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT ck_course_comment_moderation_reason CHECK (CHAR_LENGTH(TRIM(reason)) BETWEEN 1 AND 1000)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS quizzes (
  id CHAR(36) NOT NULL,
  course_id CHAR(36) NOT NULL,
  enabled TINYINT(1) NOT NULL DEFAULT 0,
  title VARCHAR(200) NOT NULL,
  description TEXT NULL,
  version BIGINT UNSIGNED NOT NULL DEFAULT 0,
  created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (id),
  UNIQUE KEY uk_quizzes_course (course_id),
  CONSTRAINT fk_quizzes_course FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT ck_quizzes_title CHECK (CHAR_LENGTH(TRIM(title)) BETWEEN 1 AND 200),
  CONSTRAINT ck_quizzes_description CHECK (description IS NULL OR CHAR_LENGTH(description) <= 5000)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS quiz_questions (
  id CHAR(36) NOT NULL,
  quiz_id CHAR(36) NOT NULL,
  type ENUM('SINGLE_CHOICE','MULTIPLE_CHOICE','TRUE_FALSE') NOT NULL,
  stem TEXT NOT NULL,
  score INT UNSIGNED NOT NULL,
  sort_order INT NOT NULL,
  version BIGINT UNSIGNED NOT NULL DEFAULT 0,
  created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (id),
  UNIQUE KEY uk_quiz_questions_quiz_sort (quiz_id, sort_order),
  CONSTRAINT fk_quiz_questions_quiz FOREIGN KEY (quiz_id) REFERENCES quizzes(id) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT ck_quiz_questions_stem CHECK (CHAR_LENGTH(TRIM(stem)) BETWEEN 1 AND 5000),
  CONSTRAINT ck_quiz_questions_score CHECK (score > 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS quiz_options (
  id CHAR(36) NOT NULL,
  question_id CHAR(36) NOT NULL,
  text VARCHAR(1000) NOT NULL,
  is_correct TINYINT(1) NOT NULL DEFAULT 0,
  sort_order INT NOT NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uk_quiz_options_question_sort (question_id, sort_order),
  KEY idx_quiz_options_question_correct (question_id, is_correct),
  CONSTRAINT fk_quiz_options_question FOREIGN KEY (question_id) REFERENCES quiz_questions(id) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT ck_quiz_options_text CHECK (CHAR_LENGTH(TRIM(text)) BETWEEN 1 AND 1000)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS quiz_attempts (
  id CHAR(36) NOT NULL,
  quiz_id CHAR(36) NOT NULL,
  user_id CHAR(36) NOT NULL,
  status ENUM('STARTED','IN_PROGRESS','SUBMITTED') NOT NULL DEFAULT 'STARTED',
  score BIGINT UNSIGNED NULL,
  total_score BIGINT UNSIGNED NULL,
  question_snapshot JSON NOT NULL,
  version BIGINT UNSIGNED NOT NULL DEFAULT 0,
  started_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  submitted_at DATETIME(6) NULL,
  PRIMARY KEY (id),
  KEY idx_quiz_attempts_user_quiz_start (user_id, quiz_id, started_at),
  KEY idx_quiz_attempts_quiz_user_status (quiz_id, user_id, status),
  KEY idx_quiz_attempts_quiz_submitted (quiz_id, submitted_at),
  CONSTRAINT fk_quiz_attempts_quiz FOREIGN KEY (quiz_id) REFERENCES quizzes(id) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT fk_quiz_attempts_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT ck_quiz_attempts_result CHECK (
    (status = 'SUBMITTED' AND score IS NOT NULL AND total_score IS NOT NULL AND submitted_at IS NOT NULL AND score >= 0 AND score <= total_score)
    OR (status IN ('STARTED','IN_PROGRESS') AND score IS NULL AND total_score IS NULL AND submitted_at IS NULL)
  ),
  CONSTRAINT ck_quiz_attempts_snapshot CHECK (JSON_TYPE(question_snapshot) = 'ARRAY')
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS quiz_answers (
  id CHAR(36) NOT NULL,
  attempt_id CHAR(36) NOT NULL,
  question_id CHAR(36) NOT NULL,
  selected_option_ids JSON NOT NULL,
  earned_score INT UNSIGNED NULL,
  question_snapshot JSON NOT NULL,
  updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (id),
  UNIQUE KEY uk_quiz_answers_attempt_question (attempt_id, question_id),
  KEY idx_quiz_answers_question (question_id),
  CONSTRAINT fk_quiz_answers_attempt FOREIGN KEY (attempt_id) REFERENCES quiz_attempts(id) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT ck_quiz_answers_options CHECK (JSON_TYPE(selected_option_ids) = 'ARRAY'),
  CONSTRAINT ck_quiz_answers_snapshot CHECK (JSON_TYPE(question_snapshot) = 'OBJECT'),
  CONSTRAINT ck_quiz_answers_score CHECK (earned_score IS NULL OR earned_score >= 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS learning_assist_contents (
  course_id CHAR(36) NOT NULL,
  status ENUM('DISABLED','PENDING','PROCESSING','READY','EMPTY','FAILED') NOT NULL DEFAULT 'PENDING',
  summary MEDIUMTEXT NULL,
  predefined_qa_json JSON NULL,
  source_version BIGINT UNSIGNED NOT NULL DEFAULT 0,
  generated_at DATETIME(6) NULL,
  failure_reason VARCHAR(1000) NULL,
  version BIGINT UNSIGNED NOT NULL DEFAULT 0,
  created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (course_id),
  KEY idx_learning_assist_status_updated (status, updated_at),
  CONSTRAINT fk_learning_assist_course FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT ck_learning_assist_summary CHECK (summary IS NULL OR CHAR_LENGTH(summary) <= 100000),
  CONSTRAINT ck_learning_assist_result CHECK (
    (status = 'READY' AND summary IS NOT NULL AND generated_at IS NOT NULL AND failure_reason IS NULL)
    OR (status = 'FAILED' AND failure_reason IS NOT NULL)
    OR (status NOT IN ('READY','FAILED') AND failure_reason IS NULL)
  )
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS ai_question_logs (
  id CHAR(36) NOT NULL,
  user_id CHAR(36) NOT NULL,
  course_id CHAR(36) NOT NULL,
  question TEXT NOT NULL,
  answer MEDIUMTEXT NULL,
  citations_json JSON NULL,
  degraded TINYINT(1) NOT NULL DEFAULT 0,
  status ENUM('SUCCESS','FAILED') NOT NULL DEFAULT 'SUCCESS',
  created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  PRIMARY KEY (id),
  KEY idx_ai_question_course_time (course_id, created_at),
  KEY idx_ai_question_user_time (user_id, created_at),
  CONSTRAINT fk_ai_question_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT fk_ai_question_course FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT ck_ai_question_text CHECK (CHAR_LENGTH(TRIM(question)) BETWEEN 1 AND 4000),
  CONSTRAINT ck_ai_question_result CHECK (
    (status = 'SUCCESS' AND answer IS NOT NULL)
    OR (status = 'FAILED' AND answer IS NULL)
  )
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS media_jobs (
  id CHAR(36) NOT NULL,
  type ENUM('VIDEO_METADATA','COVER_EXTRACT','ASR','SUMMARY','PREDEFINED_QA','LEARNING_ASSIST') NOT NULL,
  course_id CHAR(36) NULL,
  video_id CHAR(36) NULL,
  resource_id CHAR(36) NOT NULL,
  content_version BIGINT UNSIGNED NOT NULL DEFAULT 0,
  stage VARCHAR(64) NULL,
  status ENUM('PENDING','RUNNING','RETRY_WAIT','SUCCEEDED','FAILED','CANCELLED') NOT NULL DEFAULT 'PENDING',
  active_video_slot TINYINT(1) GENERATED ALWAYS AS (IF(status IN ('PENDING', 'RUNNING', 'RETRY_WAIT') AND video_id IS NOT NULL, 1, NULL)) STORED,
  active_course_slot TINYINT(1) GENERATED ALWAYS AS (IF(status IN ('PENDING', 'RUNNING', 'RETRY_WAIT') AND course_id IS NOT NULL, 1, NULL)) STORED,
  attempt_count INT UNSIGNED NOT NULL DEFAULT 0,
  max_attempts INT UNSIGNED NOT NULL DEFAULT 3,
  available_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  last_error VARCHAR(2000) NULL,
  started_at DATETIME(6) NULL,
  finished_at DATETIME(6) NULL,
  created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (id),
  KEY idx_media_jobs_claim (status, available_at, created_at),
  KEY idx_media_jobs_resource_type (resource_id, type),
  UNIQUE KEY uk_media_jobs_active_video (video_id, type, content_version, active_video_slot),
  UNIQUE KEY uk_media_jobs_active_course (course_id, type, content_version, active_course_slot),
  KEY idx_media_jobs_created (created_at),
  CONSTRAINT fk_media_jobs_course FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT fk_media_jobs_video FOREIGN KEY (video_id) REFERENCES videos(id) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT ck_media_jobs_attempts CHECK (max_attempts >= 1 AND attempt_count <= max_attempts),
  CONSTRAINT ck_media_jobs_times CHECK (
    (started_at IS NULL OR started_at >= created_at)
    AND (finished_at IS NULL OR started_at IS NOT NULL)
    AND (finished_at IS NULL OR finished_at >= started_at)
  ),
  CONSTRAINT ck_media_jobs_terminal CHECK (status NOT IN ('SUCCEEDED','FAILED','CANCELLED') OR finished_at IS NOT NULL),
  CONSTRAINT ck_media_jobs_scope CHECK (
    (type = 'LEARNING_ASSIST' AND course_id IS NOT NULL AND video_id IS NULL AND resource_id = course_id)
    OR (type IN ('VIDEO_METADATA','ASR') AND video_id IS NOT NULL AND resource_id = video_id)
    OR (type = 'COVER_EXTRACT' AND course_id IS NOT NULL AND video_id IS NOT NULL AND resource_id = course_id)
    OR (type IN ('SUMMARY','PREDEFINED_QA') AND course_id IS NOT NULL AND resource_id = course_id)
  ),
  CONSTRAINT ck_media_jobs_content_scope CHECK (
    (type IN ('VIDEO_METADATA','ASR') AND course_id IS NULL)
    OR (type NOT IN ('VIDEO_METADATA','ASR') AND course_id IS NOT NULL)
  )
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS idempotency_keys (
  id CHAR(36) NOT NULL,
  user_id CHAR(36) NOT NULL,
  path VARCHAR(255) NOT NULL,
  idempotency_key VARCHAR(128) NOT NULL,
  request_hash CHAR(64) NOT NULL,
  response_snapshot JSON NOT NULL,
  created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  expires_at DATETIME(6) NOT NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uk_idempotency_scope (user_id, path, idempotency_key),
  KEY idx_idempotency_expiry (expires_at),
  CONSTRAINT fk_idempotency_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE ON UPDATE RESTRICT,
  CONSTRAINT ck_idempotency_request CHECK (CHAR_LENGTH(idempotency_key) BETWEEN 1 AND 128),
  CONSTRAINT ck_idempotency_expiry CHECK (expires_at > created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS operation_logs (
  id CHAR(36) NOT NULL,
  operator_id CHAR(36) NOT NULL,
  action VARCHAR(64) NOT NULL,
  target_type VARCHAR(64) NOT NULL,
  target_id CHAR(36) NOT NULL,
  detail_json JSON NULL,
  request_id VARCHAR(64) NULL,
  created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  PRIMARY KEY (id),
  KEY idx_operation_logs_operator_time (operator_id, created_at, id),
  KEY idx_operation_logs_target_time (target_type, target_id, created_at),
  KEY idx_operation_logs_request (request_id),
  KEY idx_operation_logs_action_time (action, created_at),
  CONSTRAINT fk_operation_logs_operator FOREIGN KEY (operator_id) REFERENCES users(id) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT ck_operation_logs_action CHECK (CHAR_LENGTH(action) BETWEEN 1 AND 64)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- ---------------------------------------------------------------------------
-- Legacy media_jobs terminal-slot repair (D-045 M18).
-- install.sql 声称可安全重跑，但 CREATE TABLE IF NOT EXISTS 不会更新已存在表的
-- 生成列；0003 之前的旧库重跑后，新触发器放行而旧生成列仍让终态任务占槽，
-- 重新入队将撞 uk_media_jobs_active_* 唯一键。此处按 information_schema 的实际
-- 生成列表达式幂等对齐 Alembic 0003 的定义；全新安装中表达式一致则跳过。
-- ---------------------------------------------------------------------------
SET @media_slot_video_expr := (
  SELECT GENERATION_EXPRESSION FROM information_schema.COLUMNS
  WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'media_jobs'
    AND COLUMN_NAME = 'active_video_slot'
);
SET @media_slot_course_expr := (
  SELECT GENERATION_EXPRESSION FROM information_schema.COLUMNS
  WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'media_jobs'
    AND COLUMN_NAME = 'active_course_slot'
);
SET @media_slot_video_expected := 'if(`status` in (''PENDING'',''RUNNING'',''RETRY_WAIT'') and (`video_id` is not null),1,NULL)';
SET @media_slot_course_expected := 'if(`status` in (''PENDING'',''RUNNING'',''RETRY_WAIT'') and (`course_id` is not null),1,NULL)';
SET @media_slot_video_normalized := LOWER(REPLACE(COALESCE(@media_slot_video_expr, ''), '`', ''));
SET @media_slot_course_normalized := LOWER(REPLACE(COALESCE(@media_slot_course_expr, ''), '`', ''));
SET @media_slot_video_expected_normalized := LOWER(REPLACE(@media_slot_video_expected, '`', ''));
SET @media_slot_course_expected_normalized := LOWER(REPLACE(@media_slot_course_expected, '`', ''));
SET @media_slot_repair_sql := IF(
  @media_slot_video_expr IS NOT NULL
  AND NOT (
    @media_slot_video_normalized = @media_slot_video_expected_normalized
    AND @media_slot_course_normalized = @media_slot_course_expected_normalized
  ),
  'ALTER TABLE media_jobs'
  ' MODIFY active_video_slot TINYINT(1) GENERATED ALWAYS AS'
  " (IF(status IN ('PENDING','RUNNING','RETRY_WAIT') AND video_id IS NOT NULL, 1, NULL)) STORED,"
  ' MODIFY active_course_slot TINYINT(1) GENERATED ALWAYS AS'
  " (IF(status IN ('PENDING','RUNNING','RETRY_WAIT') AND course_id IS NOT NULL, 1, NULL)) STORED",
  'SELECT 1'
);
PREPARE media_slot_repair_stmt FROM @media_slot_repair_sql;
EXECUTE media_slot_repair_stmt;
DEALLOCATE PREPARE media_slot_repair_stmt;
