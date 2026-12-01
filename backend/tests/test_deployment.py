from backend.app import Settings


def test_production_database_path_and_cookie_settings(monkeypatch):
    monkeypatch.setenv('DATABASE_PATH', '/var/data/accounts.sqlite3')
    monkeypatch.setenv('COOKIE_SECURE', 'true')
    settings = Settings.from_env()
    assert settings.database_path == '/var/data/accounts.sqlite3'
    assert settings.cookie_secure is True
