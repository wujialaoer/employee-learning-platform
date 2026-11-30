-- Named row-level triggers for cross-row / cross-table business rules (52 triggers).
-- This file contains only DROP TRIGGER / CREATE TRIGGER statements: every table, index
-- (including the courses title/summary FULLTEXT key) and InnoDB CHECK constraint is defined
-- in 01_create_tables.sql, and the read models are defined in 03_views.sql.
-- Each trigger raises SQLSTATE '45000' with a fixed literal error code (for example
-- 'COURSE_CONTENT_LOCKED') so the API layer can map it to an HTTP status without parsing text.
-- Curriculum freeze is course-scoped: every course_learning_records status counts, and any
-- video_progress row for the course counts even when it belongs to another chapter/video.

DELIMITER $$

DROP TRIGGER IF EXISTS trg_courses_ready_bi$$

CREATE TRIGGER trg_courses_ready_bi
BEFORE INSERT ON courses
FOR EACH ROW
BEGIN
  IF NEW.status IN ('PENDING_REVIEW','PUBLISHED') AND (
    NEW.cover_status NOT IN ('READY','PLACEHOLDER')
    OR NOT EXISTS (
      SELECT 1 FROM course_categories WHERE id = NEW.category_id AND enabled = 1
    )
    OR NOT EXISTS (
      SELECT 1 FROM course_chapters WHERE course_id = NEW.id AND enabled = 1
    )
    OR EXISTS (
      SELECT 1 FROM course_chapters ch
      WHERE ch.course_id = NEW.id AND ch.enabled = 1
        AND NOT EXISTS (
          SELECT 1 FROM videos v
          WHERE v.chapter_id = ch.id AND v.enabled = 1 AND v.status = 'READY'
        )
    )
    OR EXISTS (
      SELECT 1 FROM videos v
      JOIN course_chapters ch ON ch.id = v.chapter_id
      WHERE ch.course_id = NEW.id AND ch.enabled = 1 AND v.enabled = 1
        AND v.status IN ('UPLOADING','PROCESSING','FAILED')
    )
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'COURSE_NOT_READY';
  END IF;
END$$

DROP TRIGGER IF EXISTS trg_chapters_delete_guard_bd$$

CREATE TRIGGER trg_chapters_delete_guard_bd
BEFORE DELETE ON course_chapters
FOR EACH ROW
BEGIN
  IF EXISTS (SELECT 1 FROM learning_sessions WHERE course_id = OLD.course_id)
    OR EXISTS (SELECT 1 FROM course_learning_records WHERE course_id = OLD.course_id)
    OR EXISTS (SELECT 1 FROM video_progress WHERE course_id = OLD.course_id) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'COURSE_HAS_LEARNING_HISTORY';
  END IF;
  IF EXISTS (
    SELECT 1 FROM video_progress vp JOIN videos v ON v.id = vp.video_id
    WHERE v.chapter_id = OLD.id
  ) OR EXISTS (
    SELECT 1 FROM progress_events pe JOIN videos v ON v.id = pe.video_id
    WHERE v.chapter_id = OLD.id
  ) OR EXISTS (
    SELECT 1 FROM learning_sessions WHERE current_video_id IN (
      SELECT id FROM videos WHERE chapter_id = OLD.id
    )
  ) OR EXISTS (SELECT 1 FROM courses WHERE source_video_id IN (SELECT id FROM videos WHERE chapter_id = OLD.id)) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'CHAPTER_HAS_LEARNING_HISTORY';
  END IF;
END$$

DROP TRIGGER IF EXISTS trg_videos_delete_guard_bd$$

CREATE TRIGGER trg_videos_delete_guard_bd
BEFORE DELETE ON videos
FOR EACH ROW
BEGIN
  IF EXISTS (
    SELECT 1 FROM learning_sessions ls
    JOIN course_chapters ch ON ch.id = OLD.chapter_id
    WHERE ls.course_id = ch.course_id
  ) OR EXISTS (
    SELECT 1 FROM course_learning_records clr
    JOIN course_chapters ch ON ch.id = OLD.chapter_id
    WHERE clr.course_id = ch.course_id
  ) OR EXISTS (
    SELECT 1 FROM video_progress
    WHERE course_id = (SELECT course_id FROM course_chapters WHERE id = OLD.chapter_id)
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'COURSE_HAS_LEARNING_HISTORY';
  END IF;
  IF EXISTS (SELECT 1 FROM video_progress WHERE video_id = OLD.id)
    OR EXISTS (SELECT 1 FROM progress_events WHERE video_id = OLD.id)
    OR EXISTS (SELECT 1 FROM learning_sessions WHERE current_video_id = OLD.id)
    OR EXISTS (SELECT 1 FROM courses WHERE source_video_id = OLD.id) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'VIDEO_HAS_LEARNING_HISTORY';
  END IF;
END$$

DROP TRIGGER IF EXISTS trg_chapters_course_status_bi$$

CREATE TRIGGER trg_chapters_course_status_bi
BEFORE INSERT ON course_chapters
FOR EACH ROW
BEGIN
  IF EXISTS (SELECT 1 FROM learning_sessions WHERE course_id = NEW.course_id)
    OR EXISTS (SELECT 1 FROM course_learning_records WHERE course_id = NEW.course_id)
    OR EXISTS (SELECT 1 FROM video_progress WHERE course_id = NEW.course_id) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'COURSE_HAS_LEARNING_HISTORY';
  END IF;
  IF (SELECT status FROM courses WHERE id = NEW.course_id) NOT IN ('DRAFT','REJECTED','OFFLINE') THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'COURSE_CONTENT_LOCKED';
  END IF;
  UPDATE courses SET version = version + 1 WHERE id = NEW.course_id;
END$$

DROP TRIGGER IF EXISTS trg_chapters_course_status_bu$$

CREATE TRIGGER trg_chapters_course_status_bu
BEFORE UPDATE ON course_chapters
FOR EACH ROW
BEGIN
  IF OLD.course_id <> NEW.course_id THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'RESOURCE_SCOPE_IMMUTABLE';
  END IF;
  IF OLD.enabled <> NEW.enabled AND (
    EXISTS (SELECT 1 FROM learning_sessions WHERE course_id = NEW.course_id)
    OR EXISTS (SELECT 1 FROM course_learning_records WHERE course_id = NEW.course_id)
    OR EXISTS (SELECT 1 FROM video_progress WHERE course_id = NEW.course_id)
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'COURSE_HAS_LEARNING_HISTORY';
  END IF;
  IF (SELECT status FROM courses WHERE id = NEW.course_id) NOT IN ('DRAFT','REJECTED','OFFLINE') THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'COURSE_CONTENT_LOCKED';
  END IF;
  IF OLD.title <> NEW.title OR OLD.sort_order <> NEW.sort_order OR OLD.enabled <> NEW.enabled THEN
    UPDATE courses SET version = version + 1 WHERE id = NEW.course_id;
  END IF;
END$$

DROP TRIGGER IF EXISTS trg_chapters_course_status_bd$$

CREATE TRIGGER trg_chapters_course_status_bd
BEFORE DELETE ON course_chapters
FOR EACH ROW
BEGIN
  IF EXISTS (SELECT 1 FROM learning_sessions WHERE course_id = OLD.course_id)
    OR EXISTS (SELECT 1 FROM course_learning_records WHERE course_id = OLD.course_id)
    OR EXISTS (SELECT 1 FROM video_progress WHERE course_id = OLD.course_id) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'COURSE_HAS_LEARNING_HISTORY';
  END IF;
  IF (SELECT status FROM courses WHERE id = OLD.course_id) NOT IN ('DRAFT','REJECTED','OFFLINE') THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'COURSE_CONTENT_LOCKED';
  END IF;
  UPDATE courses SET version = version + 1 WHERE id = OLD.course_id;
END$$

DROP TRIGGER IF EXISTS trg_videos_chapter_status_bi$$

CREATE TRIGGER trg_videos_chapter_status_bi
BEFORE INSERT ON videos
FOR EACH ROW
BEGIN
  IF EXISTS (
    SELECT 1 FROM learning_sessions ls
    JOIN course_chapters ch ON ch.id = NEW.chapter_id AND ch.course_id = ls.course_id
  ) OR EXISTS (
    SELECT 1 FROM course_learning_records clr
    JOIN course_chapters ch ON ch.id = NEW.chapter_id AND ch.course_id = clr.course_id
  ) OR EXISTS (
    SELECT 1 FROM video_progress
    WHERE course_id = (SELECT course_id FROM course_chapters WHERE id = NEW.chapter_id)
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'COURSE_HAS_LEARNING_HISTORY';
  END IF;
  IF (SELECT c.status FROM course_chapters ch JOIN courses c ON c.id = ch.course_id WHERE ch.id = NEW.chapter_id) NOT IN ('DRAFT','REJECTED','OFFLINE') THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'COURSE_CONTENT_LOCKED';
  END IF;
  UPDATE courses SET version = version + 1
  WHERE id = (SELECT course_id FROM course_chapters WHERE id = NEW.chapter_id);
END$$

DROP TRIGGER IF EXISTS trg_videos_chapter_status_bu$$

CREATE TRIGGER trg_videos_chapter_status_bu
BEFORE UPDATE ON videos
FOR EACH ROW
BEGIN
  IF OLD.chapter_id <> NEW.chapter_id THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'RESOURCE_SCOPE_IMMUTABLE';
  END IF;
  IF OLD.enabled <> NEW.enabled AND (
    EXISTS (
      SELECT 1 FROM learning_sessions ls
      JOIN course_chapters ch ON ch.id = NEW.chapter_id AND ch.course_id = ls.course_id
    ) OR EXISTS (
      SELECT 1 FROM course_learning_records clr
      JOIN course_chapters ch ON ch.id = NEW.chapter_id AND ch.course_id = clr.course_id
    ) OR EXISTS (
      SELECT 1 FROM video_progress
      WHERE course_id = (SELECT course_id FROM course_chapters WHERE id = NEW.chapter_id)
    )
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'COURSE_HAS_LEARNING_HISTORY';
  END IF;
  IF (SELECT c.status FROM course_chapters ch JOIN courses c ON c.id = ch.course_id WHERE ch.id = NEW.chapter_id) NOT IN ('DRAFT','REJECTED','OFFLINE') THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'COURSE_CONTENT_LOCKED';
  END IF;
  IF OLD.title <> NEW.title OR NOT (OLD.object_key <=> NEW.object_key)
    OR OLD.file_name <> NEW.file_name OR OLD.size_bytes <> NEW.size_bytes
    OR OLD.content_type <> NEW.content_type OR NOT (OLD.duration_sec <=> NEW.duration_sec)
    OR NOT (OLD.width <=> NEW.width) OR NOT (OLD.height <=> NEW.height)
    OR OLD.status <> NEW.status OR OLD.is_required <> NEW.is_required
    OR OLD.enabled <> NEW.enabled OR OLD.sort_order <> NEW.sort_order
    OR NOT (OLD.failure_reason <=> NEW.failure_reason) THEN
    UPDATE courses SET version = version + 1
    WHERE id = (SELECT course_id FROM course_chapters WHERE id = NEW.chapter_id);
  END IF;
END$$

DROP TRIGGER IF EXISTS trg_videos_chapter_status_bd$$

CREATE TRIGGER trg_videos_chapter_status_bd
BEFORE DELETE ON videos
FOR EACH ROW
BEGIN
  IF EXISTS (
    SELECT 1 FROM learning_sessions ls
    JOIN course_chapters ch ON ch.id = OLD.chapter_id AND ch.course_id = ls.course_id
  ) OR EXISTS (
    SELECT 1 FROM course_learning_records clr
    JOIN course_chapters ch ON ch.id = OLD.chapter_id AND ch.course_id = clr.course_id
  ) OR EXISTS (
    SELECT 1 FROM video_progress
    WHERE course_id = (SELECT course_id FROM course_chapters WHERE id = OLD.chapter_id)
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'COURSE_HAS_LEARNING_HISTORY';
  END IF;
  IF (SELECT c.status FROM course_chapters ch JOIN courses c ON c.id = ch.course_id WHERE ch.id = OLD.chapter_id) NOT IN ('DRAFT','REJECTED','OFFLINE') THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'COURSE_CONTENT_LOCKED';
  END IF;
  UPDATE courses SET version = version + 1
  WHERE id = (SELECT course_id FROM course_chapters WHERE id = OLD.chapter_id);
END$$

DROP TRIGGER IF EXISTS trg_learning_sessions_scope_bi$$

CREATE TRIGGER trg_learning_sessions_scope_bi
BEFORE INSERT ON learning_sessions
FOR EACH ROW
BEGIN
  IF (SELECT status FROM courses WHERE id = NEW.course_id) <> 'PUBLISHED' THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'COURSE_NOT_PUBLISHED';
  END IF;
  IF NEW.current_video_id IS NOT NULL AND NOT EXISTS (
    SELECT 1 FROM videos v JOIN course_chapters ch ON ch.id = v.chapter_id
    WHERE v.id = NEW.current_video_id AND ch.course_id = NEW.course_id AND ch.enabled = 1 AND v.enabled = 1 AND v.status = 'READY'
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'LEARNING_SESSION_VIDEO_MISMATCH';
  END IF;
  IF NEW.status = 'ACTIVE' AND NEW.expires_at <= UTC_TIMESTAMP(6) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'LEARNING_SESSION_EXPIRED';
  END IF;
  IF EXISTS (
    SELECT 1 FROM learning_sessions
    WHERE user_id = NEW.user_id AND course_id = NEW.course_id AND session_key = NEW.session_key
      AND status = 'ACTIVE'
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'LEARNING_SESSION_KEY_ACTIVE';
  END IF;
  IF NEW.status = 'ACTIVE' AND EXISTS (
    SELECT 1 FROM learning_sessions
    WHERE user_id = NEW.user_id AND course_id = NEW.course_id
      AND status = 'ACTIVE'
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'LEARNING_SESSION_ACTIVE_CONFLICT';
  END IF;
  IF NEW.status = 'SUPERSEDED' AND (
    NEW.superseded_by IS NULL
    OR NEW.superseded_by = NEW.id
    OR NOT EXISTS (
      SELECT 1 FROM learning_sessions
      WHERE id = NEW.superseded_by AND user_id = NEW.user_id AND course_id = NEW.course_id
        AND status = 'ACTIVE' AND expires_at > UTC_TIMESTAMP(6)
    )
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'LEARNING_SESSION_SUPERSESSION_MISMATCH';
  END IF;
END$$

DROP TRIGGER IF EXISTS trg_learning_sessions_scope_bu$$

CREATE TRIGGER trg_learning_sessions_scope_bu
BEFORE UPDATE ON learning_sessions
FOR EACH ROW
BEGIN
  IF NEW.user_id <> OLD.user_id OR NEW.course_id <> OLD.course_id
    OR NEW.session_key <> OLD.session_key OR NEW.started_at <> OLD.started_at THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'LEARNING_SESSION_SCOPE_IMMUTABLE';
  END IF;
  IF NOT (OLD.current_video_id <=> NEW.current_video_id) AND NEW.current_video_id IS NOT NULL AND NOT EXISTS (
    SELECT 1 FROM videos v JOIN course_chapters ch ON ch.id = v.chapter_id
    WHERE v.id = NEW.current_video_id AND ch.course_id = NEW.course_id AND ch.enabled = 1 AND v.enabled = 1 AND v.status = 'READY'
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'LEARNING_SESSION_VIDEO_MISMATCH';
  END IF;
  IF NEW.status = 'ACTIVE' AND (SELECT status FROM courses WHERE id = NEW.course_id) <> 'PUBLISHED' THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'COURSE_NOT_PUBLISHED';
  END IF;
  IF NEW.status = 'ACTIVE' AND NEW.expires_at <= UTC_TIMESTAMP(6) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'LEARNING_SESSION_EXPIRED';
  END IF;
  IF OLD.status = 'ACTIVE' AND NEW.status = 'ACTIVE' AND NEW.expires_at < OLD.expires_at THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'LEARNING_SESSION_EXPIRY_REGRESSION';
  END IF;
  IF OLD.status <> NEW.status AND NOT (
    (OLD.status = 'ACTIVE' AND NEW.status IN ('EXPIRED','SUPERSEDED'))
    OR (OLD.status = 'EXPIRED' AND NEW.status = 'SUPERSEDED')
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'INVALID_LEARNING_SESSION_TRANSITION';
  END IF;
  IF OLD.status = 'EXPIRED' AND NEW.status = 'EXPIRED' AND (
    NEW.expires_at <> OLD.expires_at OR NEW.last_activity_at <> OLD.last_activity_at
    OR NOT (NEW.current_video_id <=> OLD.current_video_id) OR NEW.superseded_by IS NOT NULL
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'LEARNING_SESSION_IMMUTABLE';
  END IF;
  IF OLD.status = 'SUPERSEDED' AND (
    NEW.status <> 'SUPERSEDED' OR NOT (NEW.superseded_by <=> OLD.superseded_by)
    OR NEW.expires_at <> OLD.expires_at OR NEW.last_activity_at <> OLD.last_activity_at
    OR NOT (NEW.current_video_id <=> OLD.current_video_id)
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'LEARNING_SESSION_IMMUTABLE';
  END IF;
  IF NEW.status = 'ACTIVE' AND EXISTS (
    SELECT 1 FROM learning_sessions
    WHERE user_id = NEW.user_id AND course_id = NEW.course_id AND id <> NEW.id
      AND status = 'ACTIVE'
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'LEARNING_SESSION_ACTIVE_CONFLICT';
  END IF;
  IF NEW.status = 'ACTIVE' AND EXISTS (
    SELECT 1 FROM learning_sessions
    WHERE user_id = NEW.user_id AND course_id = NEW.course_id AND session_key = NEW.session_key AND id <> NEW.id
      AND status = 'ACTIVE'
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'LEARNING_SESSION_KEY_ACTIVE';
  END IF;
  IF NEW.status = 'SUPERSEDED' AND (
    NEW.superseded_by IS NULL
    OR NEW.superseded_by = NEW.id
    OR NOT EXISTS (
      SELECT 1 FROM learning_sessions
      WHERE id = NEW.superseded_by AND user_id = NEW.user_id AND course_id = NEW.course_id
        AND status = 'ACTIVE' AND expires_at > UTC_TIMESTAMP(6)
    )
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'LEARNING_SESSION_SUPERSESSION_MISMATCH';
  END IF;
END$$

DROP TRIGGER IF EXISTS trg_progress_events_session_bi$$

CREATE TRIGGER trg_progress_events_session_bi
BEFORE INSERT ON progress_events
FOR EACH ROW
BEGIN
  DECLARE expected_course CHAR(36);
  DECLARE expected_video CHAR(36);
  SELECT course_id INTO expected_course FROM learning_sessions WHERE id = NEW.session_id;
  SELECT ch.course_id INTO expected_video FROM videos v JOIN course_chapters ch ON ch.id = v.chapter_id WHERE v.id = NEW.video_id;
  IF expected_course IS NULL OR expected_video IS NULL OR expected_course <> NEW.course_id OR expected_video <> NEW.course_id THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'PROGRESS_RESOURCE_MISMATCH';
  END IF;
  IF (SELECT status FROM courses WHERE id = NEW.course_id) <> 'PUBLISHED' THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'COURSE_NOT_PUBLISHED';
  END IF;
  IF EXISTS (SELECT 1 FROM learning_sessions WHERE id = NEW.session_id AND user_id <> NEW.user_id) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'PROGRESS_RESOURCE_MISMATCH';
  END IF;
  IF EXISTS (
    SELECT 1 FROM learning_sessions
    WHERE id = NEW.session_id AND (status <> 'ACTIVE' OR expires_at <= UTC_TIMESTAMP(6))
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'SESSION_SUPERSEDED';
  END IF;
  IF EXISTS (
    SELECT 1 FROM learning_sessions
    WHERE user_id = NEW.user_id AND course_id = NEW.course_id AND status = 'ACTIVE'
      AND id <> NEW.session_id AND expires_at > UTC_TIMESTAMP(6)
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'SESSION_SUPERSEDED';
  END IF;
END$$

DROP TRIGGER IF EXISTS trg_progress_events_session_bu$$

CREATE TRIGGER trg_progress_events_session_bu
BEFORE UPDATE ON progress_events
FOR EACH ROW
BEGIN
  SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'PROGRESS_EVENTS_APPEND_ONLY';
END$$

DROP TRIGGER IF EXISTS trg_progress_events_session_bd$$

CREATE TRIGGER trg_progress_events_session_bd
BEFORE DELETE ON progress_events
FOR EACH ROW
BEGIN
  SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'PROGRESS_EVENTS_APPEND_ONLY';
END$$

DROP TRIGGER IF EXISTS trg_video_progress_scope_bi$$

CREATE TRIGGER trg_video_progress_scope_bi
BEFORE INSERT ON video_progress
FOR EACH ROW
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM videos v JOIN course_chapters ch ON ch.id = v.chapter_id
    WHERE v.id = NEW.video_id AND ch.course_id = NEW.course_id
      AND ch.enabled = 1 AND v.enabled = 1 AND v.status = 'READY' AND v.duration_sec = NEW.duration_sec
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'PROGRESS_RESOURCE_MISMATCH';
  END IF;
END$$

DROP TRIGGER IF EXISTS trg_video_progress_scope_bu$$

CREATE TRIGGER trg_video_progress_scope_bu
BEFORE UPDATE ON video_progress
FOR EACH ROW
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM videos v JOIN course_chapters ch ON ch.id = v.chapter_id
    WHERE v.id = NEW.video_id AND ch.course_id = NEW.course_id
      AND ch.enabled = 1 AND v.enabled = 1 AND v.status = 'READY' AND v.duration_sec = NEW.duration_sec
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'PROGRESS_RESOURCE_MISMATCH';
  END IF;
  IF NEW.user_id <> OLD.user_id OR NEW.course_id <> OLD.course_id OR NEW.video_id <> OLD.video_id
    OR NEW.duration_sec <> OLD.duration_sec THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'VIDEO_PROGRESS_SCOPE_IMMUTABLE';
  END IF;
  IF NEW.valid_watched_sec < OLD.valid_watched_sec THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'VIDEO_PROGRESS_MONOTONIC';
  END IF;
  -- Server-side watch time is monotonic as well. The column is NOT NULL, so the first value is
  -- written by INSERT; the OLD IS NOT NULL guard keeps a NULL -> value first write legal.
  IF OLD.last_watched_at IS NOT NULL
    AND (NEW.last_watched_at IS NULL OR NEW.last_watched_at < OLD.last_watched_at) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'VIDEO_PROGRESS_MONOTONIC';
  END IF;
  IF OLD.status = 'COMPLETED' AND (NEW.status <> 'COMPLETED' OR NEW.completed_at <> OLD.completed_at) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'VIDEO_COMPLETION_MONOTONIC';
  END IF;
END$$

DROP TRIGGER IF EXISTS trg_courses_approval_bi$$

CREATE TRIGGER trg_courses_approval_bi
BEFORE INSERT ON courses
FOR EACH ROW
BEGIN
  IF NEW.approved_version IS NOT NULL THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'COURSE_APPROVAL_VERSION_MISMATCH';
  END IF;
END$$

DROP TRIGGER IF EXISTS trg_courses_status_bi$$

CREATE TRIGGER trg_courses_status_bi
BEFORE INSERT ON courses
FOR EACH ROW
BEGIN
  IF NEW.status = 'DRAFT' AND (
    NEW.submitted_at IS NOT NULL OR NEW.reviewed_at IS NOT NULL OR NEW.published_at IS NOT NULL
    OR NEW.approved_version IS NOT NULL OR NEW.rejection_reason IS NOT NULL
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'INVALID_COURSE_STATUS';
  END IF;
  IF NEW.status = 'PENDING_REVIEW' AND (
    NEW.submitted_at IS NULL OR NEW.reviewed_at IS NOT NULL OR NEW.rejection_reason IS NOT NULL
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'INVALID_COURSE_STATUS';
  END IF;
  IF NEW.status = 'REJECTED' AND (
    NEW.submitted_at IS NULL OR NEW.reviewed_at IS NULL
    OR CHAR_LENGTH(TRIM(NEW.rejection_reason)) NOT BETWEEN 1 AND 1000
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'INVALID_COURSE_STATUS';
  END IF;
  IF NEW.status = 'PUBLISHED' AND (
    NEW.submitted_at IS NULL OR NEW.reviewed_at IS NULL OR NEW.published_at IS NULL
    OR NOT (NEW.approved_version <=> NEW.version) OR NEW.rejection_reason IS NOT NULL
    OR NEW.reviewed_at < NEW.submitted_at OR NEW.published_at < NEW.reviewed_at
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'INVALID_COURSE_STATUS';
  END IF;
  IF NEW.status = 'OFFLINE' AND (
    NEW.submitted_at IS NULL OR NEW.reviewed_at IS NULL OR NEW.published_at IS NULL
    OR NEW.approved_version IS NULL OR NOT (NEW.approved_version <=> NEW.version)
    OR NEW.rejection_reason IS NOT NULL OR NEW.published_at < NEW.reviewed_at
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'INVALID_COURSE_STATUS';
  END IF;
END$$

DROP TRIGGER IF EXISTS trg_courses_status_bu$$

CREATE TRIGGER trg_courses_status_bu
BEFORE UPDATE ON courses
FOR EACH ROW
BEGIN
  DECLARE content_changed TINYINT(1) DEFAULT 0;

  IF NEW.category_id <> OLD.category_id AND NOT EXISTS (
    SELECT 1 FROM course_categories WHERE id = NEW.category_id AND enabled = 1
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'COURSE_NOT_READY';
  END IF;

  IF NEW.status IN ('PENDING_REVIEW','PUBLISHED') AND (
    NEW.cover_status NOT IN ('READY','PLACEHOLDER')
    OR NOT EXISTS (
      SELECT 1 FROM course_chapters WHERE course_id = NEW.id AND enabled = 1
    )
    OR EXISTS (
      SELECT 1 FROM course_chapters ch
      WHERE ch.course_id = NEW.id AND ch.enabled = 1
        AND NOT EXISTS (
          SELECT 1 FROM videos v
          WHERE v.chapter_id = ch.id AND v.enabled = 1 AND v.status = 'READY'
        )
    )
    OR EXISTS (
      SELECT 1 FROM videos v
      JOIN course_chapters ch ON ch.id = v.chapter_id
      WHERE ch.course_id = NEW.id AND ch.enabled = 1 AND v.enabled = 1
        AND v.status IN ('UPLOADING','PROCESSING','FAILED')
    )
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'COURSE_NOT_READY';
  END IF;

  -- content_changed covers author-owned fields only. The Worker-derived cover fields
  -- (cover_status / cover_object_key / source_video_id) are exempt from the content lock:
  -- asynchronous cover extraction must be able to write them while the course is
  -- PENDING_REVIEW / PUBLISHED, without a version bump and without changing status or
  -- approved_version. The readiness gate above still requires cover_status READY / PLACEHOLDER,
  -- and a cover write combined with an author content change is still rejected.
  IF NEW.lecturer_id <> OLD.lecturer_id OR NEW.category_id <> OLD.category_id
    OR NEW.title <> OLD.title OR NEW.summary <> OLD.summary
    OR NEW.sensitivity <> OLD.sensitivity THEN
    SET content_changed = 1;
  END IF;

  IF NEW.sensitivity = 'SENSITIVE' AND (
    EXISTS (SELECT 1 FROM learning_assist_contents WHERE course_id = NEW.id)
    OR EXISTS (SELECT 1 FROM ai_question_logs WHERE course_id = NEW.id)
    OR EXISTS (
      SELECT 1 FROM media_jobs mj
      WHERE mj.status IN ('PENDING','RUNNING','RETRY_WAIT')
        AND mj.type IN ('ASR','SUMMARY','PREDEFINED_QA','LEARNING_ASSIST')
        AND (
          mj.course_id = NEW.id
          OR EXISTS (
            SELECT 1 FROM videos v
            JOIN course_chapters ch ON ch.id = v.chapter_id
            WHERE v.id = mj.video_id AND ch.course_id = NEW.id
          )
        )
    )
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'SENSITIVE_AI_FORBIDDEN';
  END IF;

  IF OLD.status <> NEW.status THEN
    IF NOT (
      (OLD.status IN ('DRAFT','REJECTED','OFFLINE') AND NEW.status = 'PENDING_REVIEW')
      OR (OLD.status = 'PENDING_REVIEW' AND NEW.status IN ('PUBLISHED','REJECTED'))
      OR (OLD.status = 'PUBLISHED' AND NEW.status = 'OFFLINE')
      OR (OLD.status = 'OFFLINE' AND NEW.status = 'PUBLISHED')
    ) THEN
      SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'INVALID_COURSE_TRANSITION';
    END IF;
    IF content_changed OR NEW.version <> OLD.version THEN
      SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'COURSE_CONTENT_LOCKED';
    END IF;
    IF NOT (OLD.status = 'PENDING_REVIEW' AND NEW.status = 'PUBLISHED')
      AND NOT (OLD.approved_version <=> NEW.approved_version) THEN
      SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'COURSE_APPROVAL_VERSION_MISMATCH';
    END IF;
    IF NEW.status = 'PENDING_REVIEW' AND (
      NEW.submitted_at IS NULL
      OR (OLD.submitted_at IS NOT NULL AND NEW.submitted_at < OLD.submitted_at)
      OR NEW.reviewed_at IS NOT NULL OR NEW.rejection_reason IS NOT NULL
      OR NOT (OLD.published_at <=> NEW.published_at)
    ) THEN
      SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'INVALID_COURSE_STATUS';
    END IF;
    IF OLD.status = 'OFFLINE' AND NEW.status = 'PUBLISHED'
      AND NOT (NEW.approved_version <=> NEW.version) THEN
      SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'COURSE_NOT_APPROVED';
    END IF;
    IF NEW.status = 'PUBLISHED' AND (
      NEW.submitted_at IS NULL OR NEW.reviewed_at IS NULL OR NEW.published_at IS NULL
      OR NOT (NEW.approved_version <=> NEW.version) OR NEW.rejection_reason IS NOT NULL
      OR NEW.reviewed_at < NEW.submitted_at OR NEW.published_at < NEW.reviewed_at
      OR (OLD.status = 'OFFLINE' AND (
        NOT (OLD.submitted_at <=> NEW.submitted_at) OR NOT (OLD.reviewed_at <=> NEW.reviewed_at)
      ))
    ) THEN
      SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'INVALID_COURSE_STATUS';
    END IF;
    IF NEW.status = 'REJECTED' AND (
      NEW.submitted_at IS NULL OR NEW.reviewed_at IS NULL OR NEW.reviewed_at < NEW.submitted_at
      OR CHAR_LENGTH(TRIM(NEW.rejection_reason)) NOT BETWEEN 1 AND 1000
      OR NOT (OLD.published_at <=> NEW.published_at)
      OR NOT (OLD.submitted_at <=> NEW.submitted_at)
    ) THEN
      SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'INVALID_COURSE_STATUS';
    END IF;
    IF NEW.status = 'OFFLINE' AND (
      NEW.submitted_at IS NULL OR NEW.reviewed_at IS NULL OR NEW.published_at IS NULL
      OR NOT (NEW.approved_version <=> NEW.version) OR NEW.rejection_reason IS NOT NULL
      OR NOT (OLD.submitted_at <=> NEW.submitted_at)
      OR NOT (OLD.reviewed_at <=> NEW.reviewed_at)
      OR NOT (OLD.published_at <=> NEW.published_at)
    ) THEN
      SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'INVALID_COURSE_STATUS';
    END IF;
  ELSE
    IF NEW.status IN ('PENDING_REVIEW','PUBLISHED') AND (
      content_changed OR NEW.version <> OLD.version
      OR NOT (OLD.submitted_at <=> NEW.submitted_at)
      OR NOT (OLD.reviewed_at <=> NEW.reviewed_at)
      OR NOT (OLD.published_at <=> NEW.published_at)
      OR NOT (OLD.rejection_reason <=> NEW.rejection_reason)
      OR NOT (OLD.approved_version <=> NEW.approved_version)
    ) THEN
      SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'COURSE_CONTENT_LOCKED';
    END IF;
    IF NEW.status IN ('DRAFT','REJECTED','OFFLINE') THEN
      IF NEW.version <> OLD.version AND NEW.version <> OLD.version + 1 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'INVALID_COURSE_VERSION';
      END IF;
      IF content_changed AND NEW.version = OLD.version THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'COURSE_VERSION_REQUIRED';
      END IF;
      IF NOT (OLD.approved_version <=> NEW.approved_version) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'COURSE_APPROVAL_VERSION_MISMATCH';
      END IF;
    END IF;
    IF NEW.status = 'DRAFT' AND (
      NEW.submitted_at IS NOT NULL OR NEW.reviewed_at IS NOT NULL OR NEW.published_at IS NOT NULL
      OR NEW.approved_version IS NOT NULL OR NEW.rejection_reason IS NOT NULL
    ) THEN
      SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'INVALID_COURSE_STATUS';
    END IF;
    IF NEW.status = 'REJECTED' AND (
      NEW.submitted_at IS NULL OR NEW.reviewed_at IS NULL
      OR CHAR_LENGTH(TRIM(NEW.rejection_reason)) NOT BETWEEN 1 AND 1000
      OR NOT (OLD.submitted_at <=> NEW.submitted_at)
      OR NOT (OLD.reviewed_at <=> NEW.reviewed_at)
      OR NOT (OLD.rejection_reason <=> NEW.rejection_reason)
      OR NOT (OLD.published_at <=> NEW.published_at)
    ) THEN
      SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'INVALID_COURSE_STATUS';
    END IF;
    IF NEW.status = 'OFFLINE' AND (
      NEW.submitted_at IS NULL OR NEW.reviewed_at IS NULL OR NEW.published_at IS NULL
      OR NEW.approved_version IS NULL OR NEW.rejection_reason IS NOT NULL
      OR NOT (OLD.submitted_at <=> NEW.submitted_at)
      OR NOT (OLD.reviewed_at <=> NEW.reviewed_at)
      OR NOT (OLD.published_at <=> NEW.published_at)
    ) THEN
      SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'INVALID_COURSE_STATUS';
    END IF;
    IF NEW.status = 'PUBLISHED' AND NOT (NEW.approved_version <=> NEW.version) THEN
      SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'COURSE_CONTENT_LOCKED';
    END IF;
  END IF;
END$$

DROP TRIGGER IF EXISTS trg_learning_assist_sensitive_bi$$

CREATE TRIGGER trg_learning_assist_sensitive_bi
BEFORE INSERT ON learning_assist_contents
FOR EACH ROW
BEGIN
  IF (SELECT sensitivity FROM courses WHERE id = NEW.course_id) = 'SENSITIVE' THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'SENSITIVE_AI_FORBIDDEN';
  END IF;
END$$

DROP TRIGGER IF EXISTS trg_learning_assist_sensitive_bu$$

CREATE TRIGGER trg_learning_assist_sensitive_bu
BEFORE UPDATE ON learning_assist_contents
FOR EACH ROW
BEGIN
  IF (SELECT sensitivity FROM courses WHERE id = NEW.course_id) = 'SENSITIVE' THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'SENSITIVE_AI_FORBIDDEN';
  END IF;
END$$

DROP TRIGGER IF EXISTS trg_ai_question_logs_sensitive_bi$$

CREATE TRIGGER trg_ai_question_logs_sensitive_bi
BEFORE INSERT ON ai_question_logs
FOR EACH ROW
BEGIN
  IF (SELECT sensitivity FROM courses WHERE id = NEW.course_id) = 'SENSITIVE' THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'SENSITIVE_AI_FORBIDDEN';
  END IF;
END$$

DROP TRIGGER IF EXISTS trg_ai_question_logs_sensitive_bu$$

CREATE TRIGGER trg_ai_question_logs_sensitive_bu
BEFORE UPDATE ON ai_question_logs
FOR EACH ROW
BEGIN
  IF (SELECT sensitivity FROM courses WHERE id = NEW.course_id) = 'SENSITIVE' THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'SENSITIVE_AI_FORBIDDEN';
  END IF;
END$$

DROP TRIGGER IF EXISTS trg_courses_source_video_scope_bi$$

CREATE TRIGGER trg_courses_source_video_scope_bi
BEFORE INSERT ON courses
FOR EACH ROW
BEGIN
  IF NEW.source_video_id IS NOT NULL AND (SELECT ch.course_id FROM videos v JOIN course_chapters ch ON ch.id = v.chapter_id WHERE v.id = NEW.source_video_id) <> NEW.id THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'COVER_SOURCE_MISMATCH';
  END IF;
END$$

DROP TRIGGER IF EXISTS trg_courses_source_video_scope_bu$$

CREATE TRIGGER trg_courses_source_video_scope_bu
BEFORE UPDATE ON courses
FOR EACH ROW
BEGIN
  IF NEW.source_video_id IS NOT NULL AND (SELECT ch.course_id FROM videos v JOIN course_chapters ch ON ch.id = v.chapter_id WHERE v.id = NEW.source_video_id) <> NEW.id THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'COVER_SOURCE_MISMATCH';
  END IF;
  IF NEW.source_video_id IS NOT NULL AND NOT EXISTS (
    SELECT 1 FROM videos v JOIN course_chapters ch ON ch.id = v.chapter_id
    WHERE v.id = NEW.source_video_id AND ch.enabled = 1 AND v.enabled = 1 AND v.status = 'READY'
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'COVER_SOURCE_NOT_READY';
  END IF;
END$$

DROP TRIGGER IF EXISTS trg_course_comments_reply_owner_bi$$

CREATE TRIGGER trg_course_comments_reply_owner_bi
BEFORE INSERT ON course_comments
FOR EACH ROW
BEGIN
  IF NEW.parent_id IS NOT NULL THEN
    IF NOT EXISTS (
      SELECT 1 FROM course_comments parent
      JOIN courses c ON c.id = parent.course_id
      WHERE parent.id = NEW.parent_id AND parent.parent_id IS NULL
        AND parent.course_id = NEW.course_id
        AND (c.lecturer_id = NEW.user_id OR parent.user_id = NEW.user_id)
    ) THEN
      SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'REPLY_OWNER_MISMATCH';
    END IF;
  END IF;
END$$

DROP TRIGGER IF EXISTS trg_course_comments_reply_owner_bu$$

CREATE TRIGGER trg_course_comments_reply_owner_bu
BEFORE UPDATE ON course_comments
FOR EACH ROW
BEGIN
  IF NEW.parent_id IS NOT NULL THEN
    IF NOT EXISTS (
      SELECT 1 FROM course_comments parent
      JOIN courses c ON c.id = parent.course_id
      WHERE parent.id = NEW.parent_id AND parent.parent_id IS NULL
        AND parent.course_id = NEW.course_id
        AND (c.lecturer_id = NEW.user_id OR parent.user_id = NEW.user_id)
    ) THEN
      SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'REPLY_OWNER_MISMATCH';
    END IF;
  END IF;
END$$

DROP TRIGGER IF EXISTS trg_course_learning_initial_ai$$

CREATE TRIGGER trg_course_learning_initial_ai
AFTER INSERT ON course_learning_records
FOR EACH ROW
BEGIN
  IF NEW.status <> 'NOT_STARTED' THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'COURSE_LEARNING_REQUIRES_UPDATE';
  END IF;
END$$

DROP TRIGGER IF EXISTS trg_course_learning_times_bu$$

CREATE TRIGGER trg_course_learning_times_bu
BEFORE UPDATE ON course_learning_records
FOR EACH ROW
BEGIN
  IF OLD.started_at IS NOT NULL AND NOT (OLD.started_at <=> NEW.started_at) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'COURSE_STARTED_AT_IMMUTABLE';
  END IF;
  IF OLD.completed_at IS NOT NULL AND NOT (OLD.completed_at <=> NEW.completed_at) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'COURSE_COMPLETION_MONOTONIC';
  END IF;
  IF OLD.last_learned_at IS NOT NULL
    AND (NEW.last_learned_at IS NULL OR NEW.last_learned_at < OLD.last_learned_at) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'COURSE_LEARNING_MONOTONIC';
  END IF;
END$$

DROP TRIGGER IF EXISTS trg_course_learning_completed_bu$$

CREATE TRIGGER trg_course_learning_completed_bu
BEFORE UPDATE ON course_learning_records
FOR EACH ROW
BEGIN
  DECLARE valid_video_count INT DEFAULT 0;
  DECLARE completed_video_count INT DEFAULT 0;
  IF OLD.status = 'COMPLETED' AND NEW.status <> 'COMPLETED' THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'COURSE_COMPLETION_MONOTONIC';
  END IF;
  IF NEW.status = 'COMPLETED' AND OLD.status <> 'COMPLETED' THEN
    SELECT COUNT(*) INTO valid_video_count
    FROM videos v JOIN course_chapters ch ON ch.id = v.chapter_id
    WHERE ch.course_id = NEW.course_id AND ch.enabled = 1 AND v.enabled = 1 AND v.status = 'READY';
    SELECT COUNT(*) INTO completed_video_count
    FROM video_progress vp
    JOIN videos v ON v.id = vp.video_id
    JOIN course_chapters ch ON ch.id = v.chapter_id
    WHERE vp.user_id = NEW.user_id AND vp.course_id = NEW.course_id
      AND ch.enabled = 1 AND v.enabled = 1 AND v.status = 'READY' AND vp.status = 'COMPLETED';
    IF valid_video_count = 0 OR completed_video_count < valid_video_count THEN
      SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'COURSE_COMPLETION_PRECONDITION';
    END IF;
  END IF;
END$$

DROP TRIGGER IF EXISTS trg_videos_ready_scope_bi$$

CREATE TRIGGER trg_videos_ready_scope_bi
BEFORE INSERT ON videos
FOR EACH ROW
BEGIN
  IF NEW.status = 'READY' AND (NEW.duration_sec IS NULL OR NEW.duration_sec <= 0 OR NEW.width IS NULL OR NEW.height IS NULL) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'VIDEO_METADATA_REQUIRED';
  END IF;
END$$

DROP TRIGGER IF EXISTS trg_videos_ready_scope_bu$$

CREATE TRIGGER trg_videos_ready_scope_bu
BEFORE UPDATE ON videos
FOR EACH ROW
BEGIN
  -- Metadata is Worker-owned and read-only for the API. Once a video is READY (or already has
  -- learning progress) duration, width and height are frozen; a correction requires a new upload
  -- and therefore a new videos row, never an overwrite of the extracted values.
  IF NOT (OLD.duration_sec <=> NEW.duration_sec) AND (
    OLD.status = 'READY'
    OR EXISTS (SELECT 1 FROM video_progress WHERE video_id = OLD.id)
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'VIDEO_DURATION_IMMUTABLE';
  END IF;
  IF (NOT (OLD.width <=> NEW.width) OR NOT (OLD.height <=> NEW.height)) AND (
    OLD.status = 'READY'
    OR EXISTS (SELECT 1 FROM video_progress WHERE video_id = OLD.id)
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'VIDEO_DIMENSIONS_IMMUTABLE';
  END IF;
  -- A READY video must never fall back to UPLOADING / PROCESSING / FAILED: cover, ASR and AI
  -- failures are recorded on media_jobs and must not break review, playback or progress.
  IF OLD.status = 'READY' AND NEW.status <> 'READY' THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'VIDEO_READY_IMMUTABLE';
  END IF;
  IF NEW.status = 'READY' AND (NEW.duration_sec IS NULL OR NEW.duration_sec <= 0 OR NEW.width IS NULL OR NEW.height IS NULL) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'VIDEO_METADATA_REQUIRED';
  END IF;
END$$

DROP TRIGGER IF EXISTS trg_quiz_questions_active_attempt_bd$$

CREATE TRIGGER trg_quiz_questions_active_attempt_bd
BEFORE DELETE ON quiz_questions
FOR EACH ROW
BEGIN
  IF EXISTS (
    SELECT 1 FROM quiz_attempts a
    WHERE a.quiz_id = OLD.quiz_id AND a.status IN ('STARTED','IN_PROGRESS')
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'QUIZ_QUESTION_HAS_ACTIVE_ATTEMPTS';
  END IF;
END$$

DROP TRIGGER IF EXISTS trg_quiz_options_active_attempt_bd$$

CREATE TRIGGER trg_quiz_options_active_attempt_bd
BEFORE DELETE ON quiz_options
FOR EACH ROW
BEGIN
  IF EXISTS (
    SELECT 1
    FROM quiz_options o
    JOIN quiz_questions q ON q.id = o.question_id
    JOIN quiz_attempts a ON a.quiz_id = q.quiz_id
    WHERE o.id = OLD.id AND a.status IN ('STARTED','IN_PROGRESS')
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'QUIZ_OPTION_HAS_ACTIVE_ATTEMPTS';
  END IF;
END$$

DROP TRIGGER IF EXISTS trg_quiz_questions_scope_bu$$

CREATE TRIGGER trg_quiz_questions_scope_bu
BEFORE UPDATE ON quiz_questions
FOR EACH ROW
BEGIN
  IF OLD.quiz_id <> NEW.quiz_id THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'QUIZ_QUESTION_SCOPE_IMMUTABLE';
  END IF;
END$$

DROP TRIGGER IF EXISTS trg_quiz_options_scope_bu$$

CREATE TRIGGER trg_quiz_options_scope_bu
BEFORE UPDATE ON quiz_options
FOR EACH ROW
BEGIN
  IF OLD.question_id <> NEW.question_id THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'QUIZ_OPTION_SCOPE_IMMUTABLE';
  END IF;
END$$

DROP TRIGGER IF EXISTS trg_quiz_answers_submitted_bi$$

CREATE TRIGGER trg_quiz_answers_submitted_bi
BEFORE INSERT ON quiz_answers
FOR EACH ROW
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM quiz_attempts a JOIN quiz_questions q ON q.quiz_id = a.quiz_id
    WHERE a.id = NEW.attempt_id AND q.id = NEW.question_id
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'QUIZ_ANSWER_SCOPE_MISMATCH';
  END IF;
  IF NOT EXISTS (
    SELECT 1
    FROM quiz_attempts a
    JOIN JSON_TABLE(a.question_snapshot, '$[*]' COLUMNS (
      snapshot_question_id CHAR(36) PATH '$.questionId',
      snapshot_index FOR ORDINALITY
    )) expected_question ON expected_question.snapshot_question_id = NEW.question_id
    WHERE a.id = NEW.attempt_id
      AND JSON_EQUALS(JSON_EXTRACT(a.question_snapshot, CONCAT('$[', expected_question.snapshot_index - 1, ']')), NEW.question_snapshot)
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'QUIZ_ANSWER_SNAPSHOT_MISMATCH';
  END IF;
  IF NEW.earned_score IS NOT NULL AND (
    JSON_EXTRACT(NEW.question_snapshot, '$.score') IS NULL
    OR JSON_TYPE(JSON_EXTRACT(NEW.question_snapshot, '$.score')) <> 'INTEGER'
    OR NEW.earned_score > CAST(JSON_UNQUOTE(JSON_EXTRACT(NEW.question_snapshot, '$.score')) AS UNSIGNED)
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'QUIZ_SCORE_INVALID';
  END IF;
  IF (SELECT status FROM quiz_attempts WHERE id = NEW.attempt_id) = 'SUBMITTED' THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'SUBMITTED_ANSWER_LOCKED';
  END IF;
  IF EXISTS (
    SELECT 1
    FROM JSON_TABLE(NEW.selected_option_ids, '$[*]' COLUMNS (option_id CHAR(36) PATH '$')) selected
    LEFT JOIN quiz_options o ON o.id = selected.option_id AND o.question_id = NEW.question_id
    WHERE o.id IS NULL
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'QUIZ_OPTION_MISMATCH';
  END IF;
END$$

DROP TRIGGER IF EXISTS trg_quiz_attempts_snapshot_bu$$

CREATE TRIGGER trg_quiz_attempts_snapshot_bu
BEFORE UPDATE ON quiz_attempts
FOR EACH ROW
BEGIN
  IF NEW.quiz_id <> OLD.quiz_id OR NEW.user_id <> OLD.user_id OR NEW.started_at <> OLD.started_at
    OR NOT (OLD.question_snapshot <=> NEW.question_snapshot) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'QUIZ_ATTEMPT_SNAPSHOT_LOCKED';
  END IF;
END$$

DROP TRIGGER IF EXISTS trg_quiz_attempts_submit_bu$$

CREATE TRIGGER trg_quiz_attempts_submit_bu
BEFORE UPDATE ON quiz_attempts
FOR EACH ROW
BEGIN
  DECLARE expected_total_score DECIMAL(20,0) DEFAULT 0;
  DECLARE answer_score_total DECIMAL(20,0) DEFAULT 0;

  SELECT COALESCE(SUM(CAST(JSON_UNQUOTE(JSON_EXTRACT(
    NEW.question_snapshot, CONCAT('$[', snapshot_question.snapshot_index - 1, '].score')
  )) AS UNSIGNED)), 0) INTO expected_total_score
  FROM JSON_TABLE(NEW.question_snapshot, '$[*]' COLUMNS (
    snapshot_question_id CHAR(36) PATH '$.questionId',
    snapshot_index FOR ORDINALITY
  )) snapshot_question;

  SELECT COALESCE(SUM(earned_score), 0) INTO answer_score_total
  FROM quiz_answers WHERE attempt_id = NEW.id;

  IF OLD.status = 'SUBMITTED' AND (
    NEW.status <> 'SUBMITTED' OR NEW.score <> OLD.score OR NEW.total_score <> OLD.total_score
    OR NEW.submitted_at <> OLD.submitted_at
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'SUBMITTED_ATTEMPT_LOCKED';
  END IF;
  IF NEW.status = 'SUBMITTED' AND (
    JSON_LENGTH(NEW.question_snapshot) = 0
    OR (SELECT COUNT(*) FROM quiz_answers WHERE attempt_id = NEW.id) <> JSON_LENGTH(NEW.question_snapshot)
    OR EXISTS (SELECT 1 FROM quiz_answers WHERE attempt_id = NEW.id AND earned_score IS NULL)
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'SUBMITTED_ATTEMPT_ANSWERS_REQUIRED';
  END IF;
  IF NEW.status = 'SUBMITTED' AND (
    NEW.total_score <> expected_total_score OR NEW.score <> answer_score_total
    OR EXISTS (
      SELECT 1
      FROM JSON_TABLE(NEW.question_snapshot, '$[*]' COLUMNS (
        snapshot_question_id CHAR(36) PATH '$.questionId',
        snapshot_index FOR ORDINALITY
      )) snapshot_question
      WHERE snapshot_question.snapshot_question_id IS NULL
        OR JSON_EXTRACT(NEW.question_snapshot, CONCAT('$[', snapshot_question.snapshot_index - 1, '].score')) IS NULL
        OR JSON_TYPE(JSON_EXTRACT(NEW.question_snapshot, CONCAT('$[', snapshot_question.snapshot_index - 1, '].score'))) <> 'INTEGER'
        OR CAST(JSON_UNQUOTE(JSON_EXTRACT(NEW.question_snapshot, CONCAT('$[', snapshot_question.snapshot_index - 1, '].score'))) AS UNSIGNED) = 0
    )
    OR EXISTS (
      SELECT 1
      FROM quiz_answers answer
      WHERE answer.attempt_id = NEW.id
        AND NOT EXISTS (
          SELECT 1
          FROM JSON_TABLE(NEW.question_snapshot, '$[*]' COLUMNS (
            snapshot_question_id CHAR(36) PATH '$.questionId',
            snapshot_index FOR ORDINALITY
          )) snapshot_question
          WHERE snapshot_question.snapshot_question_id = answer.question_id
            AND JSON_EQUALS(JSON_EXTRACT(NEW.question_snapshot, CONCAT('$[', snapshot_question.snapshot_index - 1, ']')), answer.question_snapshot)
        )
    )
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'QUIZ_SCORE_INVALID';
  END IF;
END$$

DROP TRIGGER IF EXISTS trg_quiz_answers_attempt_scope_bu$$

CREATE TRIGGER trg_quiz_answers_attempt_scope_bu
BEFORE UPDATE ON quiz_answers
FOR EACH ROW
BEGIN
  IF OLD.attempt_id <> NEW.attempt_id OR OLD.question_id <> NEW.question_id THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'QUIZ_ANSWER_SCOPE_IMMUTABLE';
  END IF;
  IF (SELECT status FROM quiz_attempts WHERE id = NEW.attempt_id) = 'SUBMITTED' THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'SUBMITTED_ANSWER_LOCKED';
  END IF;
  IF NOT EXISTS (
    SELECT 1 FROM quiz_attempts a JOIN quiz_questions q ON q.quiz_id = a.quiz_id
    WHERE a.id = NEW.attempt_id AND q.id = NEW.question_id
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'QUIZ_ANSWER_SCOPE_MISMATCH';
  END IF;
  IF NOT EXISTS (
    SELECT 1
    FROM quiz_attempts a
    JOIN JSON_TABLE(a.question_snapshot, '$[*]' COLUMNS (
      snapshot_question_id CHAR(36) PATH '$.questionId',
      snapshot_index FOR ORDINALITY
    )) expected_question ON expected_question.snapshot_question_id = NEW.question_id
    WHERE a.id = NEW.attempt_id
      AND JSON_EQUALS(JSON_EXTRACT(a.question_snapshot, CONCAT('$[', expected_question.snapshot_index - 1, ']')), NEW.question_snapshot)
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'QUIZ_ANSWER_SNAPSHOT_MISMATCH';
  END IF;
  IF NEW.earned_score IS NOT NULL AND (
    JSON_EXTRACT(NEW.question_snapshot, '$.score') IS NULL
    OR JSON_TYPE(JSON_EXTRACT(NEW.question_snapshot, '$.score')) <> 'INTEGER'
    OR NEW.earned_score > CAST(JSON_UNQUOTE(JSON_EXTRACT(NEW.question_snapshot, '$.score')) AS UNSIGNED)
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'QUIZ_SCORE_INVALID';
  END IF;
  IF EXISTS (
    SELECT 1
    FROM JSON_TABLE(NEW.selected_option_ids, '$[*]' COLUMNS (option_id CHAR(36) PATH '$')) selected
    LEFT JOIN quiz_options o ON o.id = selected.option_id AND o.question_id = NEW.question_id
    WHERE o.id IS NULL
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'QUIZ_OPTION_MISMATCH';
  END IF;
END$$

DROP TRIGGER IF EXISTS trg_quiz_answers_submitted_bd$$

CREATE TRIGGER trg_quiz_answers_submitted_bd
BEFORE DELETE ON quiz_answers
FOR EACH ROW
BEGIN
  IF (SELECT status FROM quiz_attempts WHERE id = OLD.attempt_id) = 'SUBMITTED' THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'SUBMITTED_ANSWER_LOCKED';
  END IF;
END$$

DROP TRIGGER IF EXISTS trg_quiz_attempts_submitted_bd$$

CREATE TRIGGER trg_quiz_attempts_submitted_bd
BEFORE DELETE ON quiz_attempts
FOR EACH ROW
BEGIN
  IF OLD.status = 'SUBMITTED' THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'SUBMITTED_ATTEMPT_LOCKED';
  END IF;
END$$

DROP TRIGGER IF EXISTS trg_course_audit_version_bi$$

CREATE TRIGGER trg_course_audit_version_bi
BEFORE INSERT ON course_audit_records
FOR EACH ROW
BEGIN
  IF NEW.course_version <> (SELECT version FROM courses WHERE id = NEW.course_id) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'COURSE_AUDIT_VERSION_MISMATCH';
  END IF;
END$$

DROP TRIGGER IF EXISTS trg_course_audit_version_ai$$

CREATE TRIGGER trg_course_audit_version_ai
AFTER INSERT ON course_audit_records
FOR EACH ROW
BEGIN
  IF NEW.action = 'APPROVE' AND (
    (SELECT approved_version FROM courses WHERE id = NEW.course_id) IS NULL
    OR (SELECT approved_version FROM courses WHERE id = NEW.course_id) <> NEW.course_version
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'COURSE_APPROVAL_VERSION_MISMATCH';
  END IF;
END$$

DROP TRIGGER IF EXISTS trg_course_audit_append_only_bu$$

CREATE TRIGGER trg_course_audit_append_only_bu
BEFORE UPDATE ON course_audit_records
FOR EACH ROW
BEGIN
  SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'AUDIT_RECORD_APPEND_ONLY';
END$$

DROP TRIGGER IF EXISTS trg_course_audit_append_only_bd$$

CREATE TRIGGER trg_course_audit_append_only_bd
BEFORE DELETE ON course_audit_records
FOR EACH ROW
BEGIN
  SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'AUDIT_RECORD_APPEND_ONLY';
END$$

DROP TRIGGER IF EXISTS trg_course_comment_moderation_append_only_bu$$

CREATE TRIGGER trg_course_comment_moderation_append_only_bu
BEFORE UPDATE ON course_comment_moderation_records
FOR EACH ROW
BEGIN
  SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'AUDIT_RECORD_APPEND_ONLY';
END$$

DROP TRIGGER IF EXISTS trg_course_comment_moderation_append_only_bd$$

CREATE TRIGGER trg_course_comment_moderation_append_only_bd
BEFORE DELETE ON course_comment_moderation_records
FOR EACH ROW
BEGIN
  SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'AUDIT_RECORD_APPEND_ONLY';
END$$

DROP TRIGGER IF EXISTS trg_operation_logs_append_only_bu$$

CREATE TRIGGER trg_operation_logs_append_only_bu
BEFORE UPDATE ON operation_logs
FOR EACH ROW
BEGIN
  SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'AUDIT_RECORD_APPEND_ONLY';
END$$

DROP TRIGGER IF EXISTS trg_operation_logs_append_only_bd$$

CREATE TRIGGER trg_operation_logs_append_only_bd
BEFORE DELETE ON operation_logs
FOR EACH ROW
BEGIN
  SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'AUDIT_RECORD_APPEND_ONLY';
END$$

DELIMITER ;

-- Active-session and media resource/version uniqueness use generated nullable slots and unique indexes.
-- The media triggers provide readable validation errors; the unique keys also protect concurrent inserts.
DELIMITER $$

DROP TRIGGER IF EXISTS trg_media_jobs_dedupe_bi$$

CREATE TRIGGER trg_media_jobs_dedupe_bi
BEFORE INSERT ON media_jobs
FOR EACH ROW
BEGIN
  IF (NEW.type IN ('VIDEO_METADATA','ASR') AND (
    NEW.course_id IS NOT NULL OR NEW.video_id IS NULL OR NEW.resource_id <> NEW.video_id
  )) OR (NEW.type = 'COVER_EXTRACT' AND (
    NEW.course_id IS NULL OR NEW.video_id IS NULL OR NEW.resource_id <> NEW.course_id
    OR NOT EXISTS (SELECT 1 FROM videos v JOIN course_chapters ch ON ch.id = v.chapter_id WHERE v.id = NEW.video_id AND ch.course_id = NEW.course_id)
  )) OR (NEW.type IN ('SUMMARY','PREDEFINED_QA','LEARNING_ASSIST') AND (
    NEW.course_id IS NULL OR NEW.video_id IS NOT NULL OR NEW.resource_id <> NEW.course_id
  )) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'MEDIA_JOB_SCOPE_MISMATCH';
  END IF;
  IF NEW.type IN ('ASR','SUMMARY','PREDEFINED_QA','LEARNING_ASSIST') AND (
    EXISTS (SELECT 1 FROM courses WHERE id = NEW.course_id AND sensitivity = 'SENSITIVE')
    OR EXISTS (
      SELECT 1 FROM videos v
      JOIN course_chapters ch ON ch.id = v.chapter_id
      JOIN courses c ON c.id = ch.course_id
      WHERE v.id = NEW.video_id AND c.sensitivity = 'SENSITIVE'
    )
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'SENSITIVE_AI_FORBIDDEN';
  END IF;
  IF EXISTS (
    SELECT 1 FROM media_jobs
    WHERE video_id = NEW.video_id AND type = NEW.type AND content_version = NEW.content_version
      AND NEW.video_id IS NOT NULL AND status IN ('PENDING', 'RUNNING', 'RETRY_WAIT')
  ) OR EXISTS (
    SELECT 1 FROM media_jobs
    WHERE course_id = NEW.course_id AND type = NEW.type AND content_version = NEW.content_version
      AND NEW.course_id IS NOT NULL AND status IN ('PENDING', 'RUNNING', 'RETRY_WAIT')
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'MEDIA_JOB_DUPLICATE';
  END IF;
END$$

DROP TRIGGER IF EXISTS trg_media_jobs_dedupe_bu$$

CREATE TRIGGER trg_media_jobs_dedupe_bu
BEFORE UPDATE ON media_jobs
FOR EACH ROW
BEGIN
  IF OLD.status IN ('FAILED','SUCCEEDED','CANCELLED') AND NEW.status <> OLD.status THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'MEDIA_JOB_TERMINAL_IMMUTABLE';
  END IF;
  IF (OLD.type IN ('VIDEO_METADATA','ASR') AND (
    NEW.course_id IS NOT NULL OR NEW.video_id IS NULL OR NEW.resource_id <> NEW.video_id
  )) OR (OLD.type = 'COVER_EXTRACT' AND (
    NEW.course_id IS NULL OR NEW.video_id IS NULL OR NEW.resource_id <> NEW.course_id
    OR NOT EXISTS (SELECT 1 FROM videos v JOIN course_chapters ch ON ch.id = v.chapter_id WHERE v.id = NEW.video_id AND ch.course_id = NEW.course_id)
  )) OR (OLD.type IN ('SUMMARY','PREDEFINED_QA','LEARNING_ASSIST') AND (
    NEW.course_id IS NULL OR NEW.video_id IS NOT NULL OR NEW.resource_id <> NEW.course_id
  )) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'MEDIA_JOB_SCOPE_MISMATCH';
  END IF;
  IF NOT (OLD.video_id <=> NEW.video_id AND OLD.course_id <=> NEW.course_id AND OLD.type = NEW.type AND OLD.content_version = NEW.content_version) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'MEDIA_JOB_SCOPE_IMMUTABLE';
  END IF;
  IF OLD.status <> NEW.status AND NOT (
    (OLD.status = 'PENDING' AND NEW.status IN ('RUNNING','CANCELLED'))
    OR (OLD.status = 'RUNNING' AND NEW.status IN ('RETRY_WAIT','SUCCEEDED','FAILED','CANCELLED'))
    OR (OLD.status = 'RETRY_WAIT' AND NEW.status IN ('RUNNING','CANCELLED'))
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'INVALID_MEDIA_JOB_TRANSITION';
  END IF;
  IF NEW.attempt_count <> OLD.attempt_count AND NOT (
    NEW.status = 'RUNNING' AND OLD.status IN ('PENDING','RETRY_WAIT')
    AND NEW.attempt_count = OLD.attempt_count + 1
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'MEDIA_JOB_ATTEMPT_INVALID';
  END IF;
  IF EXISTS (
    SELECT 1 FROM media_jobs
    WHERE id <> OLD.id AND status IN ('PENDING', 'RUNNING', 'RETRY_WAIT')
      AND ((video_id = NEW.video_id AND NEW.video_id IS NOT NULL) OR (course_id = NEW.course_id AND NEW.course_id IS NOT NULL))
      AND type = NEW.type AND content_version = NEW.content_version
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'MEDIA_JOB_DUPLICATE';
  END IF;
END$$

DELIMITER ;
