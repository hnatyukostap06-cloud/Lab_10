from store_api.config import Settings, get_settings


def test_default_settings() -> None:
    settings = Settings()
    assert settings.environment in {"development", "test", "production"}
    assert settings.database_url


def test_settings_can_be_read_from_environment(monkeypatch) -> None:
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")
    get_settings.cache_clear()
    settings = Settings()
    assert settings.environment == "production"
    assert settings.log_level == "DEBUG"
    get_settings.cache_clear()
