import pytest

from lib.supabase_client import _configuration


def test_configuration_reports_all_missing_required_variables(monkeypatch):
    required = (
        "SUPABASE_URL",
        "SUPABASE_ANON_KEY",
        "SUPABASE_SERVICE_ROLE_KEY",
    )
    for name in required:
        monkeypatch.delenv(name, raising=False)

    with pytest.raises(RuntimeError) as exc_info:
        _configuration()

    assert all(name in str(exc_info.value) for name in required)


def test_configuration_normalizes_supabase_rest_url(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co/rest/v1/")
    monkeypatch.setenv("SUPABASE_ANON_KEY", "anon-key")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "service-role-key")

    url, _, _ = _configuration()

    assert url == "https://example.supabase.co"
