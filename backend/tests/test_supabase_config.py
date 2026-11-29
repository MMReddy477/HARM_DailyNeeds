import pytest

from lib import supabase_client
from lib.supabase_client import _configuration


@pytest.mark.parametrize(
    "configured_url",
    [
        "https://example.supabase.co",
        "https://example.supabase.co/rest/v1/",
        "https://example.supabase.co/rest/v1/rest/v1/harm_documents",
    ],
)
def test_configuration_normalizes_supabase_url_to_project_origin(
    monkeypatch, configured_url
):
    monkeypatch.setenv("SUPABASE_URL", configured_url)
    monkeypatch.setenv("SUPABASE_ANON_KEY", "anon-key")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "service-role-key")

    url, _, _ = _configuration()

    assert url == "https://example.supabase.co"


@pytest.mark.asyncio
async def test_supabase_request_appends_rest_path_once(monkeypatch):
    monkeypatch.setenv(
        "SUPABASE_URL", "https://example.supabase.co/rest/v1/rest/v1/"
    )
    monkeypatch.setenv("SUPABASE_ANON_KEY", "anon-key")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "service-role-key")
    requested_urls = []

    class MockResponse:
        status_code = 200
        is_error = False
        content = b"[]"

        def json(self):
            return []

    class MockClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return None

        async def request(self, method, url, **kwargs):
            requested_urls.append(url)
            return MockResponse()

    monkeypatch.setattr(
        supabase_client.httpx, "AsyncClient", lambda timeout: MockClient()
    )

    await supabase_client.supabase_request("GET", "/rest/v1/harm_documents")

    assert requested_urls == [
        "https://example.supabase.co/rest/v1/harm_documents"
    ]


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
