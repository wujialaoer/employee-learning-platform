from pathlib import Path

import pytest

from app.db.sql_baseline import (
    BASELINE_FILES,
    TRIGGER_BASELINE_FILE,
    resolve_baseline_dir,
    select_trigger_replacement_statements,
    split_sql_statements,
)

CURRICULUM_FREEZE_TRIGGERS = (
    "trg_chapters_delete_guard_bd",
    "trg_videos_delete_guard_bd",
    "trg_chapters_course_status_bi",
    "trg_chapters_course_status_bu",
    "trg_chapters_course_status_bd",
    "trg_videos_chapter_status_bi",
    "trg_videos_chapter_status_bu",
    "trg_videos_chapter_status_bd",
)


def test_splitter_handles_trigger_body_and_delimiter_directives() -> None:
    script = """
-- header comment
DELIMITER $$
CREATE TRIGGER sample BEFORE INSERT ON sample FOR EACH ROW
BEGIN
  SET NEW.id = 'semi;colon';
  IF NEW.id = '$$' THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'bad';
  END IF;
END$$
DELIMITER ;
SELECT 'done';
"""

    statements = list(split_sql_statements(script))

    assert len(statements) == 2
    assert statements[0].startswith("CREATE TRIGGER")
    assert "SIGNAL SQLSTATE" in statements[0]
    assert statements[1] == "SELECT 'done'"


def test_canonical_sql_files_parse_without_delimiter_directives() -> None:
    baseline_dir = resolve_baseline_dir()
    assert baseline_dir.is_dir()

    for relative_path in BASELINE_FILES:
        sql_file = baseline_dir / relative_path
        statements = list(split_sql_statements(sql_file.read_text(encoding="utf-8")))
        assert statements
        assert all(not statement.upper().startswith("DELIMITER") for statement in statements)


def test_curriculum_freeze_replacements_use_canonical_trigger_definitions() -> None:
    script = (resolve_baseline_dir() / TRIGGER_BASELINE_FILE).read_text(encoding="utf-8")

    statements = select_trigger_replacement_statements(script, CURRICULUM_FREEZE_TRIGGERS)

    assert len(statements) == 16
    for name in CURRICULUM_FREEZE_TRIGGERS:
        drops = [
            statement
            for statement in statements
            if f"DROP TRIGGER IF EXISTS {name}" in statement
        ]
        creates = [
            statement
            for statement in statements
            if f"CREATE TRIGGER {name}" in statement
        ]
        assert len(drops) == 1
        assert len(creates) == 1
        assert "FROM course_learning_records" in creates[0]
        assert "status IN ('IN_PROGRESS','COMPLETED')" not in creates[0]
        assert "FROM video_progress" in creates[0]


def test_trigger_replacement_selection_rejects_missing_canonical_names() -> None:
    with pytest.raises(ValueError, match="missing_trigger"):
        select_trigger_replacement_statements("SELECT 1;", ("missing_trigger",))


def test_default_baseline_path_points_to_repository() -> None:
    expected = Path(__file__).resolve().parents[2] / "preparation" / "database"
    assert resolve_baseline_dir() == expected
