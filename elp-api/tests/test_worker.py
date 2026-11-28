from app import worker


def test_worker_entrypoint_is_importable() -> None:
    assert callable(worker.main)
