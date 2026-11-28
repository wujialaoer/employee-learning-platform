import pytest
from pydantic import ValidationError

from app.core.config import Settings, get_settings


def test_learning_defaults() -> None:
    settings = Settings(_env_file=None)

    assert settings.learning_session_ttl_seconds == 1800
    assert settings.learning_completion_threshold_ratio == 0.90


def test_comma_separated_security_lists(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TRUSTED_HOSTS", "example.test,api.example.test")
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", "https://example.test,https://admin.example.test")
    get_settings.cache_clear()

    settings = get_settings()

    assert settings.trusted_hosts == ["example.test", "api.example.test"]
    assert settings.cors_allowed_origins == ["https://example.test", "https://admin.example.test"]
    get_settings.cache_clear()


@pytest.mark.parametrize("ratio", [0, -0.1, 1.1])
def test_invalid_completion_threshold_is_rejected(ratio: float) -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, learning_completion_threshold_ratio=ratio)


def test_wildcard_proxy_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, trust_proxy_headers=True, forwarded_allow_ips="*")
