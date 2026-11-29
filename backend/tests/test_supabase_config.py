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
