"""SQLAlchemy 模型与 canonical SQL 的逐列比对（只读，不连接数据库）。

用法（在 elp-api/ 下执行）：
    uv run python ../scripts/test/models_vs_sql.py

比对口径：表与列的集合、可空性、类型族、长度、UNSIGNED、ENUM 取值。
ORM 不持有 DDL（外键、CHECK、触发器、索引只由 canonical SQL 与 Alembic 基线维护），
因此下列既有约定只作为 CONVENTION 提示，不计为差异：
- SQL `CHAR(n)` 映射为模型 `String(n)`（主键/外键 UUID 列）；
- SQL `ENUM(...)` 映射为模型定长 `String`，取值由服务层白名单校验；
- SQL `DATETIME(6)` 映射为模型 `DateTime`（精度由数据库列持有）。
"""

from __future__ import annotations

import importlib
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SQL_FILE = REPO_ROOT / "database/schema/01_create_tables.sql"
APP_DIR = REPO_ROOT / "elp-api/app"

MODEL_MODULES = (
    "category",
    "chapter",
    "course",
    "course_audit",
    "course_comment",
    "course_comment_moderation",
    "course_rating",
    "learning_session",
    "media_job",
    "progress",
    "role",
    "session",
    "user",
    "video",
)

_TABLE_RE = re.compile(
    r"CREATE\s+TABLE(?:\s+IF\s+NOT\s+EXISTS)?\s+`?(\w+)`?\s*\((.*?)\)\s*ENGINE",
    re.IGNORECASE | re.DOTALL,
)
_SKIP_PREFIXES = (
    "PRIMARY KEY",
    "UNIQUE KEY",
    "UNIQUE INDEX",
    "KEY ",
    "INDEX ",
    "CONSTRAINT ",
    "FOREIGN KEY",
    "CHECK ",
    "FULLTEXT",
)
# 视为等价的类型族（MariaDB 与 SQLAlchemy 渲染差异）
_FAMILY_EQUIV = (
    {"CHAR", "VARCHAR"},
    {"INT", "INTEGER"},
    {"TINYINT", "BOOL", "BOOLEAN"},
    {"TEXT", "MEDIUMTEXT", "LONGTEXT"},
    {"DECIMAL", "NUMERIC"},
)
_LENGTH_FAMILIES = {"CHAR", "VARCHAR"}


def _same_family(sql_family: str, model_family: str) -> bool:
    return sql_family == model_family or any(
        sql_family in group and model_family in group for group in _FAMILY_EQUIV
    )


def _split_top_level(body: str) -> list[str]:
    items: list[str] = []
    depth = 0
    quote: str | None = None
    current: list[str] = []
    for char in body:
        if quote is not None:
            current.append(char)
            if char == quote:
                quote = None
            continue
        if char in "'\"`":
            quote = char
            current.append(char)
            continue
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
        if char == "," and depth == 0:
            items.append("".join(current))
            current = []
            continue
        current.append(char)
    if current:
        items.append("".join(current))
    return [item.strip() for item in items if item.strip()]


def parse_sql(path: Path) -> dict[str, dict[str, dict[str, object]]]:
    text = path.read_text(encoding="utf-8")
    tables: dict[str, dict[str, dict[str, object]]] = {}
    for name, body in _TABLE_RE.findall(text):
        columns: dict[str, dict[str, object]] = {}
        primary_key: set[str] = set()
        for item in _split_top_level(body):
            upper = item.upper()
            if upper.startswith("PRIMARY KEY"):
                primary_key = {
                    part.strip(" `")
                    for part in re.search(r"\((.*)\)", item, re.DOTALL).group(1).split(",")
                }
                continue
            if upper.startswith(_SKIP_PREFIXES):
                continue
            match = re.match(r"`?(\w+)`?\s+(\w+)(\s*\([^)]*\))?(.*)$", item, re.DOTALL)
            if not match:
                raise SystemExit(f"无法解析列定义：{item!r}（表 {name}）")
            column, family, args, rest = match.groups()
            args = (args or "").strip()
            rest_upper = rest.upper()
            nullable = "NOT NULL" not in rest_upper or column in primary_key
            values: tuple[str, ...] = ()
            length: int | None = None
            if family.upper() == "ENUM" and args:
                values = tuple(re.findall(r"'([^']*)'", args))
            if family.upper() in _LENGTH_FAMILIES and args:
                digits = re.search(r"(\d+)", args)
                length = int(digits.group(1)) if digits else None
            columns[column] = {
                "family": family.upper(),
                "length": length,
                "unsigned": "UNSIGNED" in rest_upper or "UNSIGNED" in args.upper(),
                "nullable": nullable,
                "enum": values,
                "generated": "GENERATED ALWAYS" in rest_upper,
            }
        tables[name] = columns
    return tables


def load_models() -> dict[str, dict[str, dict[str, object]]]:
    for module in MODEL_MODULES:
        importlib.import_module(f"app.models.{module}")
    from sqlalchemy.dialects import mysql

    from app.db.base import Base

    dialect = mysql.dialect()
    tables: dict[str, dict[str, dict[str, object]]] = {}
    for table in Base.metadata.tables.values():
        columns: dict[str, dict[str, object]] = {}
        for column in table.columns:
            # 按 MySQL/MariaDB 方言渲染，才能反映 with_variant 的真实列类型。
            rendered = str(column.type.compile(dialect=dialect)).upper()
            family = rendered.split("(")[0].split()[0].strip()
            length: int | None = None
            if family in _LENGTH_FAMILIES:
                digits = re.search(r"\((\d+)\)", rendered)
                length = int(digits.group(1)) if digits else None
            values = tuple(re.findall(r"'([^']*)'", rendered)) if family == "ENUM" else ()
            columns[column.name] = {
                "family": family,
                "length": length,
                "unsigned": "UNSIGNED" in rendered,
                "nullable": bool(column.nullable),
                "enum": values,
            }
        tables[table.name] = columns
    return tables


def _used_by_raw_sql(table: str) -> bool:
    """表是否由服务层原生 SQL 访问（无 ORM 模型属既有意图）。"""
    return any(table in path.read_text(encoding="utf-8") for path in APP_DIR.rglob("*.py"))


def main() -> int:
    sql_tables = parse_sql(SQL_FILE)
    model_tables = load_models()
    findings: list[str] = []
    conventions: list[str] = []

    for table in sorted(set(sql_tables) - set(model_tables)):
        if _used_by_raw_sql(table):
            conventions.append(f"[约定] {table}：无 ORM 模型，由服务层原生 SQL 访问")
        else:
            findings.append(f"[表缺失] {table}：canonical SQL 有，模型无")
    for table in sorted(set(model_tables) - set(sql_tables)):
        findings.append(f"[表多余] {table}：模型有，canonical SQL 无")

    for table in sorted(set(sql_tables) & set(model_tables)):
        sql_columns = sql_tables[table]
        model_columns = model_tables[table]
        for column in sorted(set(sql_columns) - set(model_columns)):
            if sql_columns[column]["generated"]:
                conventions.append(
                    f"[约定] {table}.{column}：GENERATED ALWAYS 生成列，模型不映射"
                )
            else:
                findings.append(f"[列缺失] {table}.{column}：canonical SQL 有，模型无")
        for column in sorted(set(model_columns) - set(sql_columns)):
            findings.append(f"[列多余] {table}.{column}：模型有，canonical SQL 无")
        for column in sorted(set(sql_columns) & set(model_columns)):
            sql_column = sql_columns[column]
            model_column = model_columns[column]
            where = f"{table}.{column}"
            if bool(sql_column["nullable"]) != bool(model_column["nullable"]):
                findings.append(
                    f"[可空性] {where}：SQL nullable={sql_column['nullable']}，"
                    f"模型 nullable={model_column['nullable']}"
                )
            sql_family = str(sql_column["family"])
            model_family = str(model_column["family"])
            if sql_family == "ENUM" and model_family != "ENUM":
                conventions.append(
                    f"[约定] {where}：SQL ENUM{sql_column['enum']} 映射为 {model_family}"
                )
            elif not _same_family(sql_family, model_family):
                findings.append(f"[类型] {where}：SQL {sql_family}，模型 {model_family}")
                continue
            else:
                if sql_family in _LENGTH_FAMILIES and model_family in _LENGTH_FAMILIES:
                    if sql_column["length"] != model_column["length"]:
                        findings.append(
                            f"[长度] {where}：SQL {sql_family}({sql_column['length']})，"
                            f"模型 {model_family}({model_column['length']})"
                        )
                    elif sql_family != model_family:
                        conventions.append(
                            f"[约定] {where}：SQL {sql_family}({sql_column['length']}) 映射为 "
                            f"{model_family}({model_column['length']})"
                        )
                if sql_family == "ENUM" and tuple(sql_column["enum"]) != tuple(
                    model_column["enum"]
                ):
                    findings.append(
                        f"[ENUM] {where}：SQL {sql_column['enum']}，模型 {model_column['enum']}"
                    )
            if bool(sql_column["unsigned"]) != bool(model_column["unsigned"]):
                conventions.append(
                    f"[约定] {where}：SQL 声明 UNSIGNED，ORM 不持有 DDL，由数据库列约束"
                )

    sql_column_count = sum(len(columns) for columns in sql_tables.values())
    model_column_count = sum(len(columns) for columns in model_tables.values())
    print(f"canonical SQL：{len(sql_tables)} 张表 / {sql_column_count} 个字段")
    print(f"SQLAlchemy 模型：{len(model_tables)} 张表 / {model_column_count} 个字段")
    print(f"差异：{len(findings)} 项；既有约定提示：{len(conventions)} 项")
    for line in findings:
        print(line)
    if conventions:
        print("--- 约定（不计为差异）---")
        for line in conventions:
            print(line)
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
