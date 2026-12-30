import logging
import os
import re
from collections.abc import Iterator, Sequence
from pathlib import Path

from sqlalchemy import Connection

logger = logging.getLogger(__name__)

BASELINE_FILES = (
    "schema/01_create_tables.sql",
    "schema/02_constraints_indexes.sql",
    "schema/03_views.sql",
    "init/01_reference_data.sql",
)
TRIGGER_BASELINE_FILE = "schema/02_constraints_indexes.sql"
DELIMITER_DIRECTIVE = re.compile(r"[ \t]*DELIMITER[ \t]+(\S+)[ \t]*(?:\r?\n|$)", re.IGNORECASE)
TRIGGER_STATEMENT = re.compile(
    r"\b(?:DROP\s+TRIGGER\s+IF\s+EXISTS|CREATE\s+TRIGGER)\s+"
    r"`?([A-Za-z_][A-Za-z0-9_]*)`?",
    re.IGNORECASE,
)
CREATE_TABLE_STATEMENT = re.compile(
    r"CREATE\s+TABLE\s+IF\s+NOT\s+EXISTS\s+`?([A-Za-z_][A-Za-z0-9_]*)`?",
    re.IGNORECASE,
)


def split_sql_statements(script: str) -> Iterator[str]:
    delimiter = ";"
    buffer: list[str] = []
    quote: str | None = None
    in_line_comment = False
    in_block_comment = False
    at_line_start = True
    index = 0

    while index < len(script):
        if at_line_start:
            directive = DELIMITER_DIRECTIVE.match(script, index)
            if directive:
                pending = "".join(buffer).strip()
                if pending and not all(
                    not line.strip() or line.lstrip().startswith(("--", "#"))
                    for line in pending.splitlines()
                ):
                    raise ValueError(
                        "DELIMITER directive encountered before the previous statement ended"
                    )
                buffer.clear()
                delimiter = directive.group(1)
                index = directive.end()
                at_line_start = True
                continue

        character = script[index]
        following = script[index + 1] if index + 1 < len(script) else ""

        if in_line_comment:
            buffer.append(character)
            if character == "\n":
                in_line_comment = False
                at_line_start = True
            index += 1
            continue

        if in_block_comment:
            buffer.append(character)
            if character == "*" and following == "/":
                buffer.append(following)
                index += 2
                in_block_comment = False
            else:
                index += 1
            continue

        if quote is not None:
            buffer.append(character)
            if character == "\\" and quote in {"'", '"'}:
                buffer.append(following)
                index += 2
                continue
            if character == quote:
                if following == quote:
                    buffer.append(following)
                    index += 2
                    continue
                quote = None
            index += 1
            continue

        if character in {"'", '"', "`"}:
            quote = character
            buffer.append(character)
            at_line_start = False
            index += 1
            continue
        if character == "#":
            in_line_comment = True
            buffer.append(character)
            at_line_start = False
            index += 1
            continue
        if character == "-" and following == "-" and (
            index + 2 == len(script) or script[index + 2].isspace()
        ):
            in_line_comment = True
            buffer.append(character)
            at_line_start = False
            index += 1
            continue
        if character == "/" and following == "*":
            in_block_comment = True
            buffer.extend((character, following))
            at_line_start = False
            index += 2
            continue
        if script.startswith(delimiter, index):
            statement = "".join(buffer).strip()
            if statement:
                yield statement
            buffer.clear()
            index += len(delimiter)
            at_line_start = False
            continue

        buffer.append(character)
        at_line_start = character == "\n"
        index += 1

    statement = "".join(buffer).strip()
    if statement:
        yield statement


def resolve_baseline_dir() -> Path:
    configured = os.environ.get("ELP_SQL_BASELINE_DIR")
    if configured:
        return Path(configured).resolve()
    return Path(__file__).resolve().parents[3] / "database"


def select_trigger_replacement_statements(
    script: str, trigger_names: Sequence[str]
) -> list[str]:
    requested = set(trigger_names)
    if not requested:
        raise ValueError("At least one canonical trigger name is required")

    selected: list[str] = []
    operations: dict[str, set[str]] = {name: set() for name in requested}
    for statement in split_sql_statements(script):
        match = TRIGGER_STATEMENT.search(statement)
        if match is None:
            continue
        name = match.group(1)
        if name not in requested:
            continue
        operation = "DROP" if match.group(0).upper().startswith("DROP") else "CREATE"
        if operation in operations[name]:
            raise ValueError(f"Duplicate canonical {operation} for trigger {name}")
        operations[name].add(operation)
        selected.append(statement)

    missing = [
        name for name in sorted(requested) if operations[name] != {"DROP", "CREATE"}
    ]
    if missing:
        raise ValueError(
            "Canonical trigger replacements must contain DROP and CREATE for: "
            + ", ".join(missing)
        )
    return selected


def select_create_table_statements(table_names: Sequence[str]) -> list[str]:
    requested = set(table_names)
    if not requested:
        raise ValueError("At least one canonical table name is required")
    sql_file = resolve_baseline_dir() / BASELINE_FILES[0]
    selected: list[str] = []
    found: set[str] = set()
    for statement in split_sql_statements(sql_file.read_text(encoding="utf-8")):
        match = CREATE_TABLE_STATEMENT.search(statement)
        if match is None or match.group(1) not in requested:
            continue
        if match.group(1) in found:
            raise ValueError(f"Duplicate canonical CREATE TABLE for {match.group(1)}")
        found.add(match.group(1))
        selected.append(statement)
    missing = sorted(requested - found)
    if missing:
        raise ValueError(f"Canonical CREATE TABLE statements not found: {missing}")
    return selected


def _strip_sql_line_comments(statement: str) -> str:
    """按 mariadb CLI 默认去注释口径剔除语句内引号外的 `-- ...` 注释，保证触发器正文一致。"""
    out: list[str] = []
    quote: str | None = None
    in_block = False
    i = 0
    length = len(statement)
    while i < length:
        ch = statement[i]
        nxt = statement[i + 1] if i + 1 < length else ""
        if in_block:
            out.append(ch)
            if ch == "*" and nxt == "/":
                out.append(nxt)
                i += 2
                in_block = False
            else:
                i += 1
            continue
        if quote is not None:
            out.append(ch)
            if ch == "\\" and quote in {"'", '"'}:
                if nxt:
                    out.append(nxt)
                i += 2
                continue
            if ch == quote:
                if nxt == quote:
                    out.append(nxt)
                    i += 2
                    continue
                quote = None
            i += 1
            continue
        if ch in {"'", '"', "`"}:
            quote = ch
            out.append(ch)
            i += 1
            continue
        if ch == "/" and nxt == "*":
            in_block = True
            out.extend((ch, nxt))
            i += 2
            continue
        if ch == "-" and nxt == "-" and (i + 2 == length or statement[i + 2].isspace()):
            # 与 mariadb CLI 默认 --skip-comments 对齐：跳过 `-- ...` 注释文本，保留行首缩进与换行。
            while i < length and statement[i] != "\n":
                i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out).strip()


def _normalize_statement(statement: str) -> str:
    if TRIGGER_STATEMENT.search(statement) is not None and "CREATE" in statement[:32].upper():
        return _strip_sql_line_comments(statement)
    return statement


def execute_trigger_replacements(
    connection: Connection, trigger_names: Sequence[str]
) -> None:
    sql_file = resolve_baseline_dir() / TRIGGER_BASELINE_FILE
    if not sql_file.is_file():
        raise FileNotFoundError(f"SQL baseline file is missing: {sql_file}")
    statements = select_trigger_replacement_statements(
        sql_file.read_text(encoding="utf-8"), trigger_names
    )

    connection.exec_driver_sql("SET NAMES utf8mb4 COLLATE utf8mb4_0900_ai_ci")
    connection.exec_driver_sql("SET time_zone = '+00:00'")
    for statement in statements:
        connection.exec_driver_sql(_normalize_statement(statement))
    logger.info(
        "sql_baseline_triggers_applied",
        extra={
            "file": TRIGGER_BASELINE_FILE,
            "triggers": len(trigger_names),
            "statements": len(statements),
        },
    )


def execute_baseline(connection: Connection) -> None:
    baseline_dir = resolve_baseline_dir()
    connection.exec_driver_sql("SET NAMES utf8mb4 COLLATE utf8mb4_0900_ai_ci")
    connection.exec_driver_sql("SET time_zone = '+00:00'")

    for relative_path in BASELINE_FILES:
        sql_file = baseline_dir / relative_path
        if not sql_file.is_file():
            raise FileNotFoundError(f"SQL baseline file is missing: {sql_file}")
        statements = list(split_sql_statements(sql_file.read_text(encoding="utf-8")))
        for statement in statements:
            connection.exec_driver_sql(_normalize_statement(statement))
        logger.info(
            "sql_baseline_file_applied",
            extra={"file": relative_path, "statements": len(statements)},
        )
