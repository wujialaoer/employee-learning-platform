from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

settings = get_settings()
engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
    pool_size=settings.database_pool_size,
    max_overflow=settings.database_max_overflow,
    # 异常与 SQL 日志不得携带密码哈希、令牌等绑定参数。
    hide_parameters=True,
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

_TRANSIENT_DB_CODES = frozenset({1020, 1205, 1213, 2006, 2013})


def is_transient_db_error(exc: BaseException) -> bool:
    original = getattr(exc, "orig", None)
    arguments = getattr(original, "args", ())
    return bool(
        arguments
        and isinstance(arguments[0], int)
        and arguments[0] in _TRANSIENT_DB_CODES
    )


def get_db() -> Iterator[Session]:
    with SessionLocal() as session:
        yield session
