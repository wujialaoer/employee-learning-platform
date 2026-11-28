"""P0-20C 脚本与场景的静态/无数据库测试。"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import uuid
from pathlib import Path
from unittest import mock

import pytest
from argon2 import PasswordHasher

DEMO_DIR = Path(__file__).resolve().parents[1]
ROOT_DIR = DEMO_DIR.parents[2]
sys.path.insert(0, str(DEMO_DIR))

import seed_demo
import verify_demo


def test_fixed_primary_uuids_are_valid_and_unique() -> None:
    ids = [
        *(role[0] for role in seed_demo.ROLES),
        *(user.id for user in seed_demo.USERS),
        *(category.id for category in seed_demo.CATEGORIES),
        *(course.id for course in seed_demo.COURSES),
        *(chapter.id for course in seed_demo.COURSES for chapter in course.chapters),
        *(
            video.id
            for course in seed_demo.COURSES
            for chapter in course.chapters
            for video in chapter.videos
        ),
        seed_demo.REVIEW_EMPLOYEE_PUBLISHED,
        seed_demo.REVIEW_LECTURER2_PUBLISHED,
        seed_demo.REVIEW_MULTI_HIDDEN,
        seed_demo.REVIEW_EMPLOYEE_SENSITIVE,
        seed_demo.REPLY_PUBLISHED,
        seed_demo.REPLY_SENSITIVE,
        seed_demo.SESSION_EMPLOYEE_OLD,
        seed_demo.SESSION_EMPLOYEE_ACTIVE,
        seed_demo.SESSION_LECTURER2_PUBLISHED,
        seed_demo.SESSION_MULTI_PUBLISHED,
        seed_demo.SESSION_MULTI_SENSITIVE,
    ]
    assert len(ids) == len(set(ids))
    assert all(uuid.UUID(value).version == 4 for value in ids)


def test_course_fixture_covers_states_and_sensitivity() -> None:
    assert {course.final_status for course in seed_demo.COURSES} == {
        "DRAFT",
        "PENDING_REVIEW",
        "PUBLISHED",
        "REJECTED",
        "OFFLINE",
    }
    assert sum(course.sensitivity == "NORMAL" for course in seed_demo.COURSES) == 5
    assert sum(course.sensitivity == "SENSITIVE" for course in seed_demo.COURSES) == 1
    assert len(seed_demo.USERS) == 5
    assert {user.username for user in seed_demo.USERS} == {
        "admin",
        "lecturer",
        "employee",
        "lecturer2",
        "multi_role",
    }


def test_virtual_object_keys_use_allowed_prefixes() -> None:
    videos = [
        video
        for course in seed_demo.COURSES
        for chapter in course.chapters
        for video in chapter.videos
    ]
    assert len(videos) == 7
    assert all(video.object_key.startswith("raw/demo/") for video in videos)
    assert all(
        course.cover_object_key is None
        or course.cover_object_key.startswith("covers/demo/")
        for course in seed_demo.COURSES
    )


@pytest.mark.parametrize("name", ["elp_demo_test_p0_20c", "elp_test", "elp_test_123"])
def test_database_guard_accepts_only_isolated_prefixes(name: str) -> None:
    seed_demo.validate_database_name(name)


@pytest.mark.parametrize(
    "name",
    ["elp", "elp_demo", "production", "employee_learning", "ELP_TEST", "elp-test"],
)
def test_database_guard_rejects_shared_or_unsafe_names(name: str) -> None:
    with pytest.raises(seed_demo.DemoError) as error:
        seed_demo.validate_database_name(name)
    assert error.value.code == "UNSAFE_DATABASE_NAME"


def test_connection_config_has_no_defaults_and_hides_password_repr() -> None:
    environment = {
        "ELP_DEMO_DB_HOST": "127.0.0.1",
        "ELP_DEMO_DB_PORT": "3306",
        "ELP_DEMO_DB_USER": "unit-test-user",
        "ELP_DEMO_DB_PASSWORD": "unit-test-placeholder",
        "ELP_DEMO_DB_NAME": "elp_demo_test_unit",
    }
    with mock.patch.dict(os.environ, environment, clear=True):
        config = seed_demo.load_database_config()
    assert config.database == "elp_demo_test_unit"
    assert "unit-test-placeholder" not in repr(config)


def test_initial_password_is_hashed_with_argon2id() -> None:
    placeholder = "unit-test-only-placeholder"
    encoded = PasswordHasher().hash(placeholder)
    assert encoded.startswith("$argon2id$")
    assert PasswordHasher().verify(encoded, placeholder)
    assert placeholder not in encoded


def test_seed_source_has_no_legacy_default_password_or_dotenv_loading() -> None:
    source = (DEMO_DIR / "seed_demo.py").read_text(encoding="utf-8")
    assert "admin123" not in source
    assert "DEMO_PASSWORD" not in source
    assert "load_dotenv" not in source
    assert "MARIADB_ROOT_PASSWORD" not in source


def test_verifier_source_contains_no_data_write_statements() -> None:
    source = (DEMO_DIR / "verify_demo.py").read_text(encoding="utf-8")
    write_pattern = re.compile(
        r"\b(?:INSERT\s+INTO|UPDATE\s+\w+|DELETE\s+FROM|"
        r"DROP\s+(?:DATABASE|TABLE)|ALTER\s+TABLE|CREATE\s+TABLE)\b",
        re.IGNORECASE,
    )
    assert write_pattern.search(source) is None
    assert "START TRANSACTION READ ONLY" in source


def test_scenarios_cover_accounts_flow_and_recovery() -> None:
    scenarios = json.loads((DEMO_DIR / "scenarios.json").read_text(encoding="utf-8"))
    assert {item["username"] for item in scenarios["accounts"]} == {
        "admin",
        "lecturer",
        "employee",
        "lecturer2",
        "multi_role",
    }
    assert [item["id"] for item in scenarios["coreFlow"]] == [
        "create-course",
        "upload",
        "learning-assist",
        "audit",
        "learn",
        "review",
        "reply",
        "statistics",
    ]
    recovery_ids = {item["id"] for item in scenarios["exceptionRecovery"]}
    assert {
        "duplicate-progress-event",
        "sequence-conflict-and-stale",
        "superseded-session",
        "sensitive-ai-block",
        "curriculum-freeze",
        "repeat-seed",
    }.issubset(recovery_ids)


def test_scenario_baseline_matches_verifier_expectations() -> None:
    scenarios = json.loads((DEMO_DIR / "scenarios.json").read_text(encoding="utf-8"))
    baseline = scenarios["baselineReconciliation"]
    assert baseline["users"] == verify_demo.EXPECTED_COUNTS["users"]
    assert baseline["courses"] == verify_demo.EXPECTED_COUNTS["courses"]
    assert baseline["chapters"] == verify_demo.EXPECTED_COUNTS["course_chapters"]
    assert baseline["videos"] == verify_demo.EXPECTED_COUNTS["videos"]
    assert baseline["progressEvents"] == verify_demo.EXPECTED_COUNTS["progress_events"]
    assert (
        baseline["auditRecords"] == verify_demo.EXPECTED_COUNTS["course_audit_records"]
    )
    assert baseline["mediaJobs"] == verify_demo.EXPECTED_COUNTS["media_jobs"]


def _reset_environment(database: str) -> dict[str, str]:
    environment = os.environ.copy()
    environment.update(
        {
            "ELP_DEMO_DB_HOST": "127.0.0.1",
            "ELP_DEMO_DB_PORT": "3306",
            "ELP_DEMO_DB_USER": "unit-test-user",
            "ELP_DEMO_DB_PASSWORD": "unit-test-placeholder",
            "ELP_DEMO_DB_NAME": database,
        }
    )
    return environment


def test_reset_requires_explicit_matching_confirmation() -> None:
    script = ROOT_DIR / "preparation/scripts/demo/reset_demo.sh"
    environment = _reset_environment("elp_demo_test_unit")
    result = subprocess.run(
        [str(script)],
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0
    assert "EXPLICIT_CONFIRMATION_REQUIRED" in result.stderr

    result = subprocess.run(
        [str(script), "--confirm", "elp_demo_test_other"],
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0
    assert "CONFIRMATION_MISMATCH" in result.stderr


def test_shell_entrypoints_reject_shared_database_names() -> None:
    environment = _reset_environment("elp")
    environment["ELP_DEMO_INITIAL_PASSWORD"] = "unit-test-only-placeholder"
    for script_name in ("run_demo.sh", "reset_demo.sh"):
        script = ROOT_DIR / "preparation/scripts/demo" / script_name
        arguments = [str(script)]
        if script_name == "reset_demo.sh":
            arguments.extend(["--confirm", "elp"])
        result = subprocess.run(
            arguments,
            env=environment,
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode != 0
        assert "UNSAFE_DATABASE_NAME" in result.stderr


def test_scripts_do_not_bypass_constraints_or_touch_shared_services() -> None:
    seed_source = (DEMO_DIR / "seed_demo.py").read_text(encoding="utf-8")
    verify_source = (DEMO_DIR / "verify_demo.py").read_text(encoding="utf-8")
    reset_source = (ROOT_DIR / "preparation/scripts/demo/reset_demo.sh").read_text(
        encoding="utf-8"
    )
    assert "FOREIGN_KEY_CHECKS" not in seed_source
    assert "INSERT IGNORE" not in seed_source
    assert "password_hash" not in verify_source
    assert "token_hash" not in verify_source
    assert "csrf_token_hash" not in verify_source
    assert "podman" not in reset_source
    assert "down -v" not in reset_source
    assert "/Users/woo/container" not in reset_source
