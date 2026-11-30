import pytest
from sqlalchemy.exc import OperationalError

from app import worker
from app.db.session import is_transient_db_error


def test_worker_entrypoint_is_importable() -> None:
    assert callable(worker.main)


@pytest.mark.parametrize("code", [1020, 1205, 1213, 2006, 2013])
def test_transient_database_errors_are_retryable(code: int) -> None:
    error = OperationalError("statement", {}, Exception(code, "transient"))
    assert is_transient_db_error(error)


def test_non_transient_database_errors_are_not_retryable() -> None:
    error = OperationalError("statement", {}, Exception(1064, "syntax"))
    assert not is_transient_db_error(error)
