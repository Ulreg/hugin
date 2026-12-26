from hugin.telemetry import (
    NullTelemetryStore,
    PostgresTelemetryStore,
    default_telemetry_store,
)


def test_database_url_alone_does_not_enable_telemetry(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql:///hugin")
    monkeypatch.delenv("HUGIN_TELEMETRY_ENABLED", raising=False)
    assert isinstance(default_telemetry_store(), NullTelemetryStore)


def test_telemetry_opt_in_enables_postgres_store(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql:///hugin")
    monkeypatch.setenv("HUGIN_TELEMETRY_ENABLED", "1")
    assert isinstance(default_telemetry_store(), PostgresTelemetryStore)
