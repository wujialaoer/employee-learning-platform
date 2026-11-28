-- Read models for P0 pages. Permission filters must be applied by the API.

CREATE OR REPLACE VIEW v_active_videos AS
SELECT
  v.id,
  ch.course_id,
  ch.title AS chapter_title,
  ch.sort_order AS chapter_sort_order,
  v.title,
  v.object_key,
  v.file_name,
  v.size_bytes,
  v.content_type,
  v.duration_sec,
  v.width,
  v.height,
  v.sort_order,
  v.created_at,
  v.updated_at
FROM videos v
JOIN course_chapters ch ON ch.id = v.chapter_id
WHERE v.enabled = 1 AND v.status = 'READY' AND ch.enabled = 1;

CREATE OR REPLACE VIEW v_course_catalog AS
SELECT
  c.id AS course_id,
  c.title,
  c.summary,
  c.lecturer_id,
  u.display_name AS lecturer_name,
  c.category_id,
  cat.name AS category_name,
  c.cover_status,
  c.cover_object_key,
  c.published_at,
  (
    SELECT COUNT(*)
    FROM course_chapters ch
    JOIN videos v ON v.chapter_id = ch.id
    WHERE ch.course_id = c.id AND ch.enabled = 1
      AND v.enabled = 1 AND v.status = 'READY'
  ) AS valid_video_count,
  (
    SELECT COALESCE(SUM(v.duration_sec), 0)
    FROM course_chapters ch
    JOIN videos v ON v.chapter_id = ch.id
    WHERE ch.course_id = c.id AND ch.enabled = 1
      AND v.enabled = 1 AND v.status = 'READY'
  ) AS total_duration_sec,
  (
    SELECT COUNT(DISTINCT ls.user_id)
    FROM learning_sessions ls
    WHERE ls.course_id = c.id
  ) AS learner_count,
  (
    SELECT COUNT(*)
    FROM course_reviews r
    WHERE r.course_id = c.id AND r.moderation_status = 'VISIBLE'
  ) AS review_count,
  (
    SELECT ROUND(AVG(r.rating), 1)
    FROM course_reviews r
    WHERE r.course_id = c.id AND r.moderation_status = 'VISIBLE'
  ) AS average_rating
FROM courses c
JOIN users u ON u.id = c.lecturer_id
JOIN course_categories cat ON cat.id = c.category_id
WHERE c.status = 'PUBLISHED';

CREATE OR REPLACE VIEW v_my_learning AS
SELECT
  clr.user_id,
  clr.course_id,
  c.title AS course_title,
  c.lecturer_id,
  u.display_name AS lecturer_name,
  c.cover_status,
  c.cover_object_key,
  clr.status,
  clr.started_at,
  clr.last_learned_at,
  clr.completed_at,
  COUNT(DISTINCT v.id) AS valid_video_count,
  COUNT(DISTINCT CASE WHEN vp.status = 'COMPLETED' THEN vp.video_id END) AS completed_video_count,
  MAX(CASE WHEN vp.status <> 'COMPLETED' THEN vp.last_watched_at END) AS last_incomplete_watched_at
FROM course_learning_records clr
JOIN courses c ON c.id = clr.course_id
JOIN users u ON u.id = c.lecturer_id
LEFT JOIN course_chapters ch ON ch.course_id = c.id AND ch.enabled = 1
LEFT JOIN videos v ON v.chapter_id = ch.id AND v.enabled = 1 AND v.status = 'READY'
LEFT JOIN video_progress vp ON vp.user_id = clr.user_id AND vp.course_id = clr.course_id AND vp.video_id = v.id
WHERE clr.status <> 'NOT_STARTED'
GROUP BY clr.user_id, clr.course_id, c.title, c.lecturer_id, u.display_name,
         c.cover_status, c.cover_object_key, clr.status, clr.started_at,
         clr.last_learned_at, clr.completed_at;

CREATE OR REPLACE VIEW v_course_reviews_public AS
SELECT
  r.id AS review_id,
  r.course_id,
  r.user_id,
  u.display_name AS user_name,
  r.rating,
  r.content,
  r.created_at,
  r.updated_at,
  rr.id AS reply_id,
  rr.lecturer_id,
  lu.display_name AS lecturer_name,
  rr.content AS reply_content,
  rr.created_at AS reply_created_at,
  rr.updated_at AS reply_updated_at
FROM course_reviews r
JOIN users u ON u.id = r.user_id
LEFT JOIN review_replies rr ON rr.review_id = r.id
LEFT JOIN users lu ON lu.id = rr.lecturer_id
WHERE r.moderation_status = 'VISIBLE';

CREATE OR REPLACE VIEW v_lecturer_pending_replies AS
SELECT
  r.id AS review_id,
  r.course_id,
  c.lecturer_id,
  c.title AS course_title,
  r.user_id,
  u.display_name AS user_name,
  r.rating,
  r.content,
  r.created_at
FROM course_reviews r
JOIN courses c ON c.id = r.course_id
JOIN users u ON u.id = r.user_id
LEFT JOIN review_replies rr ON rr.review_id = r.id
WHERE r.moderation_status = 'VISIBLE' AND rr.id IS NULL;

CREATE OR REPLACE VIEW v_available_quizzes AS
SELECT
  q.id AS quiz_id,
  q.course_id,
  c.title AS course_title,
  c.lecturer_id,
  c.cover_status,
  c.cover_object_key,
  q.title,
  q.description,
  COUNT(qq.id) AS question_count,
  COALESCE(SUM(qq.score), 0) AS total_score
FROM quizzes q
JOIN courses c ON c.id = q.course_id AND c.status = 'PUBLISHED'
LEFT JOIN quiz_questions qq ON qq.quiz_id = q.id
WHERE q.enabled = 1
GROUP BY q.id, q.course_id, c.title, c.lecturer_id, c.cover_status, c.cover_object_key, q.title, q.description;
