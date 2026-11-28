#!/usr/bin/env python3
"""P0-20C 演示种子只读核验；只输出脱敏 JSON 摘要。"""

from __future__ import annotations

import json
import sys
from typing import Any

import pymysql
from seed_demo import (
    CATEGORIES,
    COURSE_DRAFT,
    COURSE_OFFLINE,
    COURSE_PENDING,
    COURSE_PUBLISHED,
    COURSE_REJECTED,
    COURSE_SENSITIVE,
    USERS,
    DatabaseConfig,
    DemoError,
    assert_server_baseline,
    connect,
    load_database_config,
    scalar,
)

EXPECTED_COURSE_STATES = {
    COURSE_PUBLISHED: "PUBLISHED",
    COURSE_SENSITIVE: "PUBLISHED",
    COURSE_DRAFT: "DRAFT",
    COURSE_PENDING: "PENDING_REVIEW",
    COURSE_REJECTED: "REJECTED",
    COURSE_OFFLINE: "OFFLINE",
}
EXPECTED_OWNERS = {
    COURSE_PUBLISHED: USERS[1].id,
    COURSE_SENSITIVE: USERS[3].id,
    COURSE_DRAFT: USERS[4].id,
    COURSE_PENDING: USERS[1].id,
    COURSE_REJECTED: USERS[1].id,
    COURSE_OFFLINE: USERS[3].id,
}
EXPECTED_COUNTS = {
    "users": 5,
    "course_categories": 5,
    "courses": 6,
    "course_chapters": 7,
    "videos": 7,
    "learning_sessions": 5,
    "course_learning_records": 4,
    "video_progress": 5,
    "progress_events": 10,
    "course_reviews": 4,
    "review_replies": 2,
    "review_moderation_records": 3,
    "course_audit_records": 10,
    "operation_logs": 3,
    "media_jobs": 20,
    "learning_assist_contents": 4,
    "ai_question_logs": 0,
}


def emit(payload: dict[str, Any]) -> None:
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True, default=float))


def count_courses(cursor: Any, table: str) -> int:
    placeholders = ",".join(["%s"] * len(EXPECTED_COURSE_STATES))
    return int(
        scalar(
            cursor,
            f"SELECT COUNT(*) FROM {table} WHERE course_id IN ({placeholders})",
            tuple(EXPECTED_COURSE_STATES),
        )
    )


def collect_counts(cursor: Any) -> dict[str, int]:
    course_ids = tuple(EXPECTED_COURSE_STATES)
    placeholders = ",".join(["%s"] * len(course_ids))
    user_ids = tuple(user.id for user in USERS)
    user_placeholders = ",".join(["%s"] * len(user_ids))
    category_ids = tuple(category.id for category in CATEGORIES)
    category_placeholders = ",".join(["%s"] * len(category_ids))
    operation_ids = tuple(
        f"82000000-0000-4000-8000-{index:012x}" for index in range(1, 4)
    )
    operation_placeholders = ",".join(["%s"] * len(operation_ids))

    return {
        "users": int(
            scalar(
                cursor,
                f"SELECT COUNT(*) FROM users WHERE id IN ({user_placeholders})",
                user_ids,
            )
        ),
        "course_categories": int(
            scalar(
                cursor,
                "SELECT COUNT(*) FROM course_categories "
                f"WHERE id IN ({category_placeholders})",
                category_ids,
            )
        ),
        "courses": int(
            scalar(
                cursor,
                f"SELECT COUNT(*) FROM courses WHERE id IN ({placeholders})",
                course_ids,
            )
        ),
        "course_chapters": count_courses(cursor, "course_chapters"),
        "videos": int(
            scalar(
                cursor,
                "SELECT COUNT(*) FROM videos v JOIN course_chapters ch "
                "ON ch.id = v.chapter_id "
                f"WHERE ch.course_id IN ({placeholders})",
                course_ids,
            )
        ),
        "learning_sessions": count_courses(cursor, "learning_sessions"),
        "course_learning_records": count_courses(cursor, "course_learning_records"),
        "video_progress": count_courses(cursor, "video_progress"),
        "progress_events": count_courses(cursor, "progress_events"),
        "course_reviews": count_courses(cursor, "course_reviews"),
        "review_replies": int(
            scalar(
                cursor,
                "SELECT COUNT(*) FROM review_replies rr "
                "JOIN course_reviews r ON r.id = rr.review_id "
                f"WHERE r.course_id IN ({placeholders})",
                course_ids,
            )
        ),
        "review_moderation_records": int(
            scalar(
                cursor,
                "SELECT COUNT(*) FROM review_moderation_records mr "
                "JOIN course_reviews r ON r.id = mr.review_id "
                f"WHERE r.course_id IN ({placeholders})",
                course_ids,
            )
        ),
        "course_audit_records": count_courses(cursor, "course_audit_records"),
        "operation_logs": int(
            scalar(
                cursor,
                "SELECT COUNT(*) FROM operation_logs "
                f"WHERE id IN ({operation_placeholders})",
                operation_ids,
            )
        ),
        "media_jobs": int(
            scalar(
                cursor,
                "SELECT COUNT(*) FROM media_jobs j "
                "WHERE j.course_id IN (" + placeholders + ") "
                "OR j.video_id IN ("
                "SELECT v.id FROM videos v JOIN course_chapters ch "
                "ON ch.id = v.chapter_id WHERE ch.course_id IN (" + placeholders + "))",
                course_ids + course_ids,
            )
        ),
        "learning_assist_contents": count_courses(cursor, "learning_assist_contents"),
        "ai_question_logs": count_courses(cursor, "ai_question_logs"),
    }


def collect_accounts(cursor: Any) -> tuple[list[dict[str, Any]], bool]:
    details: list[dict[str, Any]] = []
    ok = True
    for user in USERS:
        cursor.execute(
            "SELECT username, status, must_change_password FROM users WHERE id = %s",
            (user.id,),
        )
        row = cursor.fetchone()
        present = row is not None
        if not present:
            ok = False
            details.append({"username": user.username, "present": False})
            continue
        username, status, must_change_password = row
        cursor.execute(
            "SELECT r.code FROM user_roles ur JOIN roles r ON r.id = ur.role_id "
            "WHERE ur.user_id = %s",
            (user.id,),
        )
        role_codes = {item[0] for item in cursor.fetchall()}
        cursor.execute(
            "SELECT code FROM roles WHERE id IN ("
            + ",".join(["%s"] * len(user.role_ids))
            + ")",
            user.role_ids,
        )
        required_codes = {item[0] for item in cursor.fetchall()}
        roles_ok = required_codes.issubset(role_codes)
        account_ok = username == user.username and status == "ENABLED" and roles_ok
        ok = ok and account_ok
        details.append(
            {
                "username": username,
                "present": True,
                "status": status,
                "mustChangePassword": bool(must_change_password),
                "roles": sorted(role_codes),
                "requiredRolesPresent": roles_ok,
            }
        )
    return details, ok


def collect_courses(cursor: Any) -> tuple[list[dict[str, Any]], dict[str, int], bool]:
    details: list[dict[str, Any]] = []
    by_status: dict[str, int] = {}
    by_sensitivity: dict[str, int] = {}
    ok = True
    for course_id, expected_status in EXPECTED_COURSE_STATES.items():
        cursor.execute(
            """
            SELECT c.title, c.lecturer_id, c.status, c.sensitivity,
                   c.cover_status, c.approved_version, c.version
            FROM courses c WHERE c.id = %s
            """,
            (course_id,),
        )
        row = cursor.fetchone()
        if row is None:
            ok = False
            details.append({"courseId": course_id, "present": False})
            continue
        title, lecturer_id, status, sensitivity, cover_status, approved, version = row
        by_status[status] = by_status.get(status, 0) + 1
        by_sensitivity[sensitivity] = by_sensitivity.get(sensitivity, 0) + 1
        course_ok = (
            status == expected_status
            and lecturer_id == EXPECTED_OWNERS[course_id]
            and (status not in ("PUBLISHED", "OFFLINE") or approved == version)
        )
        ok = ok and course_ok
        details.append(
            {
                "courseId": course_id,
                "title": title,
                "status": status,
                "sensitivity": sensitivity,
                "coverStatus": cover_status,
                "ownerMatches": lecturer_id == EXPECTED_OWNERS[course_id],
            }
        )
    return details, {"byStatus": by_status, "bySensitivity": by_sensitivity}, ok


def consistency_counts(cursor: Any) -> dict[str, int]:
    course_ids = tuple(EXPECTED_COURSE_STATES)
    placeholders = ",".join(["%s"] * len(course_ids))

    not_ready = int(
        scalar(
            cursor,
            """
            SELECT COUNT(*) FROM courses c
            WHERE c.id IN ("""
            + placeholders
            + """) AND c.status IN ('PENDING_REVIEW','PUBLISHED') AND (
              c.cover_status NOT IN ('READY','PLACEHOLDER')
              OR NOT EXISTS (
                SELECT 1 FROM course_chapters ch
                WHERE ch.course_id = c.id AND ch.enabled = 1
              )
              OR EXISTS (
                SELECT 1 FROM course_chapters ch
                WHERE ch.course_id = c.id AND ch.enabled = 1
                  AND NOT EXISTS (
                    SELECT 1 FROM videos v
                    WHERE v.chapter_id = ch.id AND v.enabled = 1 AND v.status = 'READY'
                  )
              )
              OR EXISTS (
                SELECT 1 FROM videos v JOIN course_chapters ch ON ch.id = v.chapter_id
                WHERE ch.course_id = c.id AND v.enabled = 1
                  AND v.status IN ('UPLOADING','PROCESSING','FAILED')
              )
            )
            """,
            course_ids,
        )
    )
    sensitive_ai = int(
        scalar(
            cursor,
            """
            SELECT
              (SELECT COUNT(*) FROM learning_assist_contents a
               JOIN courses c ON c.id = a.course_id
               WHERE c.id IN ("""
            + placeholders
            + """) AND c.sensitivity = 'SENSITIVE')
              +
              (SELECT COUNT(*) FROM ai_question_logs a
               JOIN courses c ON c.id = a.course_id
               WHERE c.id IN ("""
            + placeholders
            + """) AND c.sensitivity = 'SENSITIVE')
              +
              (SELECT COUNT(*) FROM media_jobs j
               WHERE j.type IN ('ASR','SUMMARY','PREDEFINED_QA','LEARNING_ASSIST')
                 AND (
                   j.course_id IN (
                     SELECT c.id FROM courses c
                     WHERE c.id IN ("""
            + placeholders
            + """) AND c.sensitivity = 'SENSITIVE'
                   )
                   OR j.video_id IN (
                     SELECT v.id FROM videos v JOIN course_chapters ch ON ch.id = v.chapter_id
                     JOIN courses c ON c.id = ch.course_id
                     WHERE c.id IN ("""
            + placeholders
            + """) AND c.sensitivity = 'SENSITIVE'
                   )
                 ))
            """,
            course_ids * 4,
        )
    )
    session_scope = int(
        scalar(
            cursor,
            """
            SELECT COUNT(*) FROM learning_sessions s
            JOIN courses c ON c.id = s.course_id
            LEFT JOIN videos v ON v.id = s.current_video_id
            LEFT JOIN course_chapters ch ON ch.id = v.chapter_id
            LEFT JOIN learning_sessions next_session ON next_session.id = s.superseded_by
            WHERE s.course_id IN ("""
            + placeholders
            + """)
              AND (
                c.status <> 'PUBLISHED'
                OR (s.current_video_id IS NOT NULL AND (
                  ch.course_id <> s.course_id OR ch.enabled <> 1
                  OR v.enabled <> 1 OR v.status <> 'READY'
                ))
                OR (s.status = 'SUPERSEDED' AND (
                  next_session.id IS NULL OR next_session.user_id <> s.user_id
                  OR next_session.course_id <> s.course_id
                ))
              )
            """,
            course_ids,
        )
    )
    event_scope = int(
        scalar(
            cursor,
            """
            SELECT COUNT(*) FROM progress_events pe
            JOIN learning_sessions s ON s.id = pe.session_id
            JOIN videos v ON v.id = pe.video_id
            JOIN course_chapters ch ON ch.id = v.chapter_id
            WHERE pe.course_id IN ("""
            + placeholders
            + """)
              AND (s.user_id <> pe.user_id OR s.course_id <> pe.course_id
                   OR ch.course_id <> pe.course_id)
            """,
            course_ids,
        )
    )
    progress_scope = int(
        scalar(
            cursor,
            """
            SELECT COUNT(*) FROM video_progress vp
            JOIN videos v ON v.id = vp.video_id
            JOIN course_chapters ch ON ch.id = v.chapter_id
            WHERE vp.course_id IN ("""
            + placeholders
            + """)
              AND (ch.course_id <> vp.course_id OR v.duration_sec <> vp.duration_sec
                   OR ch.enabled <> 1 OR v.enabled <> 1 OR v.status <> 'READY')
            """,
            course_ids,
        )
    )
    sequence_gaps = int(
        scalar(
            cursor,
            """
            SELECT COUNT(*) FROM (
              SELECT pe.user_id, pe.course_id, pe.video_id,
                     MAX(CASE WHEN pe.processing_result = 'APPLIED'
                              THEN pe.sequence END) AS max_sequence,
                     COUNT(DISTINCT CASE WHEN pe.processing_result = 'APPLIED'
                                         THEN pe.sequence END) AS applied_sequences
              FROM progress_events pe
              WHERE pe.course_id IN ("""
            + placeholders
            + """)
              GROUP BY pe.user_id, pe.course_id, pe.video_id
            ) events
            LEFT JOIN video_progress vp
              ON vp.user_id = events.user_id AND vp.course_id = events.course_id
             AND vp.video_id = events.video_id
            WHERE vp.id IS NULL OR vp.last_sequence <> events.max_sequence
               OR events.applied_sequences <> events.max_sequence
            """,
            course_ids,
        )
    )
    completion_errors = int(
        scalar(
            cursor,
            """
            SELECT COUNT(*) FROM course_learning_records clr
            WHERE clr.course_id IN ("""
            + placeholders
            + """) AND clr.status = 'COMPLETED' AND (
              (SELECT COUNT(*) FROM videos v
               JOIN course_chapters ch ON ch.id = v.chapter_id
               WHERE ch.course_id = clr.course_id AND ch.enabled = 1
                 AND v.enabled = 1 AND v.status = 'READY') = 0
              OR EXISTS (
                SELECT 1 FROM videos v
                JOIN course_chapters ch ON ch.id = v.chapter_id
                WHERE ch.course_id = clr.course_id AND ch.enabled = 1
                  AND v.enabled = 1 AND v.status = 'READY'
                  AND NOT EXISTS (
                    SELECT 1 FROM video_progress vp
                    WHERE vp.user_id = clr.user_id AND vp.course_id = clr.course_id
                      AND vp.video_id = v.id AND vp.status = 'COMPLETED'
                  )
              )
            )
            """,
            course_ids,
        )
    )
    premature_video_completion = int(
        scalar(
            cursor,
            """
            SELECT COUNT(*) FROM video_progress vp
            WHERE vp.course_id IN ("""
            + placeholders
            + """) AND vp.status = 'COMPLETED'
              AND vp.valid_watched_sec < vp.duration_sec * 0.90
            """,
            course_ids,
        )
    )
    reply_owner_errors = int(
        scalar(
            cursor,
            """
            SELECT COUNT(*) FROM review_replies rr
            JOIN course_reviews r ON r.id = rr.review_id
            JOIN courses c ON c.id = r.course_id
            WHERE r.course_id IN ("""
            + placeholders
            + """) AND c.lecturer_id <> rr.lecturer_id
            """,
            course_ids,
        )
    )
    moderation_errors = int(
        scalar(
            cursor,
            """
            WITH ranked AS (
              SELECT mr.review_id, mr.action,
                     ROW_NUMBER() OVER (
                       PARTITION BY mr.review_id
                       ORDER BY mr.created_at DESC, mr.id DESC
                     ) AS position,
                     COUNT(*) OVER (PARTITION BY mr.review_id) AS record_count
              FROM review_moderation_records mr
              JOIN course_reviews r ON r.id = mr.review_id
              WHERE r.course_id IN ("""
            + placeholders
            + """)
            )
            SELECT COUNT(*) FROM course_reviews r
            LEFT JOIN ranked latest
              ON latest.review_id = r.id AND latest.position = 1
            WHERE r.course_id IN ("""
            + placeholders
            + """)
              AND (
                r.moderation_version <> COALESCE(latest.record_count, 0)
                OR r.moderation_status <> CASE
                  WHEN latest.action = 'HIDE' THEN 'HIDDEN'
                  WHEN latest.action = 'RESTORE' THEN 'VISIBLE'
                  ELSE 'VISIBLE'
                END
              )
            """,
            course_ids * 2,
        )
    )
    approval_errors = int(
        scalar(
            cursor,
            """
            SELECT COUNT(*) FROM course_audit_records a
            JOIN courses c ON c.id = a.course_id
            WHERE a.course_id IN ("""
            + placeholders
            + """) AND a.action = 'APPROVE'
              AND (c.approved_version IS NULL OR c.approved_version <> a.course_version)
            """,
            course_ids,
        )
    )
    return {
        "notReadyPendingOrPublished": not_ready,
        "sensitiveAiArtifacts": sensitive_ai,
        "sessionScopeMismatches": session_scope,
        "progressEventScopeMismatches": event_scope,
        "videoProgressScopeMismatches": progress_scope,
        "appliedSequenceGaps": sequence_gaps,
        "courseCompletionErrors": completion_errors,
        "prematureVideoCompletions": premature_video_completion,
        "replyOwnerMismatches": reply_owner_errors,
        "moderationStateMismatches": moderation_errors,
        "approvalVersionMismatches": approval_errors,
    }


def collect_reconciliation(cursor: Any) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for course_id in (COURSE_PUBLISHED, COURSE_SENSITIVE):
        cursor.execute(
            """
            SELECT
              (SELECT COUNT(DISTINCT user_id) FROM learning_sessions
               WHERE course_id = %s) AS learner_count,
              (SELECT COUNT(*) FROM learning_sessions WHERE course_id = %s)
                AS session_count,
              (SELECT COUNT(*) FROM video_progress
               WHERE course_id = %s AND status = 'COMPLETED')
                AS completed_video_count,
              (SELECT COUNT(*) FROM course_learning_records
               WHERE course_id = %s AND status = 'COMPLETED')
                AS completed_course_count,
              (SELECT COUNT(*) FROM course_reviews
               WHERE course_id = %s AND moderation_status = 'VISIBLE')
                AS review_count,
              (SELECT ROUND(AVG(rating), 1) FROM course_reviews
               WHERE course_id = %s AND moderation_status = 'VISIBLE')
                AS average_rating
            """,
            (course_id,) * 6,
        )
        base = cursor.fetchone()
        cursor.execute(
            """
            SELECT learner_count, valid_video_count, review_count, average_rating
            FROM v_course_catalog WHERE course_id = %s
            """,
            (course_id,),
        )
        view = cursor.fetchone()
        base_average = None if base[5] is None else float(base[5])
        view_average = None if view[3] is None else float(view[3])
        rows.append(
            {
                "courseId": course_id,
                "learnerCount": int(base[0]),
                "learningSessionCount": int(base[1]),
                "validVideoCount": int(view[1]),
                "completedVideoCount": int(base[2]),
                "completedCourseCount": int(base[3]),
                "visibleReviewCount": int(base[4]),
                "averageRating": base_average,
                "viewMatchesBaseTables": (
                    int(base[0]) == int(view[0])
                    and int(base[4]) == int(view[2])
                    and base_average == view_average
                ),
            }
        )
    return rows


def verify(cursor: Any, config: DatabaseConfig) -> dict[str, Any]:
    cursor.execute("SET SESSION TRANSACTION READ ONLY")
    cursor.execute("START TRANSACTION READ ONLY")
    checks: list[dict[str, Any]] = []

    def add_check(name: str, ok: bool, **details: Any) -> None:
        checks.append({"name": name, "ok": bool(ok), **details})

    counts = collect_counts(cursor)
    count_mismatches = {
        name: {"expected": expected, "actual": counts[name]}
        for name, expected in EXPECTED_COUNTS.items()
        if counts[name] != expected
    }
    add_check("seedDataCounts", not count_mismatches, mismatches=count_mismatches)

    accounts, accounts_ok = collect_accounts(cursor)
    add_check("accountsAndRequiredRoles", accounts_ok)

    categories_enabled = int(
        scalar(
            cursor,
            "SELECT COUNT(*) FROM course_categories WHERE enabled = 1 "
            "AND id IN (" + ",".join(["%s"] * len(CATEGORIES)) + ")",
            tuple(category.id for category in CATEGORIES),
        )
    )
    categories_disabled = int(
        scalar(
            cursor,
            "SELECT COUNT(*) FROM course_categories WHERE enabled = 0 "
            "AND id IN (" + ",".join(["%s"] * len(CATEGORIES)) + ")",
            tuple(category.id for category in CATEGORIES),
        )
    )
    add_check(
        "enabledAndDisabledCategories",
        categories_enabled > 0 and categories_disabled > 0,
        enabled=categories_enabled,
        disabled=categories_disabled,
    )

    courses, course_summary, courses_ok = collect_courses(cursor)
    add_check("courseStatesAndOwners", courses_ok)
    add_check(
        "normalAndSensitiveCourses",
        course_summary["bySensitivity"].get("NORMAL") == 5
        and course_summary["bySensitivity"].get("SENSITIVE") == 1,
        **course_summary,
    )

    consistency = consistency_counts(cursor)
    for name, value in consistency.items():
        add_check(name, value == 0, violations=value)

    reconciliation = collect_reconciliation(cursor)
    add_check(
        "statisticsReconciliation",
        all(row["viewMatchesBaseTables"] for row in reconciliation),
    )

    cursor.execute("SELECT VERSION()")
    server_version = str(cursor.fetchone()[0])
    return {
        "status": "OK" if all(item["ok"] for item in checks) else "FAILED",
        "database": config.database,
        "readOnly": True,
        "serverVersion": server_version,
        "accounts": {
            "expected": len(USERS),
            "present": sum(1 for item in accounts if item["present"]),
            "mustChangePassword": sum(
                1 for item in accounts if item.get("mustChangePassword", False)
            ),
            "details": accounts,
        },
        "categories": {"enabled": categories_enabled, "disabled": categories_disabled},
        "courses": {"details": courses, **course_summary},
        "counts": counts,
        "consistency": consistency,
        "reconciliation": reconciliation,
        "checks": checks,
    }


def main() -> int:
    try:
        config = load_database_config()
        connection = connect(config)
        try:
            with connection.cursor() as cursor:
                cursor.execute("SET NAMES utf8mb4 COLLATE utf8mb4_0900_ai_ci")
                cursor.execute("SET time_zone = '+00:00'")
                assert_server_baseline(cursor, config)
                payload = verify(cursor, config)
            connection.rollback()
        finally:
            connection.close()
        emit(payload)
        return 0 if payload["status"] == "OK" else 1
    except DemoError as exc:
        emit({"status": "ERROR", "code": exc.code, "readOnly": True})
        return 1
    except pymysql.MySQLError:
        emit({"status": "ERROR", "code": "DEMO_DATABASE_ERROR", "readOnly": True})
        return 1
    except Exception:  # noqa: BLE001 - 只输出固定脱敏错误码
        emit({"status": "ERROR", "code": "DEMO_VERIFY_FAILED", "readOnly": True})
        return 1


if __name__ == "__main__":
    sys.exit(main())
