"""Network-free checks of the documented live Wren request/response contract."""

import json
from pathlib import Path

import httpx
import pytest

from contextzen.adapters.wren import WrenAnalytics, approved_sql
from contextzen.app import seed_database
from contextzen.models import AppError, Fixture, ReportsInput, Settings
from contextzen.plugin_loader import PluginRegistry


async def test_wren_generation_contract_and_local_readonly_execution(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    workspace: tuple[Settings, PluginRegistry, Fixture],
) -> None:
    settings, _, fixture = workspace
    database = seed_database(tmp_path, settings, fixture)
    request = ReportsInput(context_id="report-catalog", subject="Microsoft")
    sql = approved_sql(request, settings.principal, settings.reference_date)
    monkeypatch.setenv("WREN_API_KEY", "synthetic-test-key")
    monkeypatch.setenv("WREN_PROJECT_ID", "123")

    def handle(incoming: httpx.Request) -> httpx.Response:
        assert incoming.method == "POST"
        assert str(incoming.url) == settings.wren.endpoint
        assert incoming.headers["Authorization"] == "Bearer synthetic-test-key"
        payload = json.loads(incoming.content)
        assert payload["projectId"] == 123
        assert sql in payload["question"]
        return httpx.Response(200, json={"sql": sql, "threadId": "synthetic-thread"})

    original = httpx.AsyncClient

    def client_factory(**kwargs: object) -> httpx.AsyncClient:
        return original(transport=httpx.MockTransport(handle))

    monkeypatch.setattr("contextzen.adapters.wren.httpx.AsyncClient", client_factory)
    adapter = WrenAnalytics(settings.wren, settings.principal, database, settings.reference_date)
    rows, executed = await adapter.query(request)
    assert [row.report_id for row in rows] == ["MS-007", "MS-006", "MS-005", "MS-004", "MS-003"]
    assert executed == sql
    principal = settings.principal.model_copy(update={"collections": ["investment-research"]})
    scoped = adapter.scoped(principal)
    scoped_sql = approved_sql(request, scoped.principal, scoped.as_of)
    assert "company-financials" not in scoped_sql
    assert "company-financials" in sql
    assert adapter.principal.collections == ["investment-research", "company-financials"]


@pytest.mark.parametrize(
    "payload",
    [
        {"code": "NON_SQL_QUERY", "error": "Synthetic refusal"},
        {"sql": "SELECT * FROM reports"},
        "not-json",
    ],
)
async def test_wren_refusal_or_unapproved_sql_is_not_a_fixture_fallback(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    workspace: tuple[Settings, PluginRegistry, Fixture],
    payload: dict[str, str] | str,
) -> None:
    settings, _, fixture = workspace
    database = seed_database(tmp_path, settings, fixture)
    monkeypatch.setenv("WREN_API_KEY", "synthetic-test-key")
    monkeypatch.setenv("WREN_PROJECT_ID", "123")
    original = httpx.AsyncClient

    def client_factory(**kwargs: object) -> httpx.AsyncClient:
        def handle(request: httpx.Request) -> httpx.Response:
            if isinstance(payload, str):
                return httpx.Response(200, content=payload)
            return httpx.Response(200, json=payload)

        return original(transport=httpx.MockTransport(handle))

    monkeypatch.setattr("contextzen.adapters.wren.httpx.AsyncClient", client_factory)
    adapter = WrenAnalytics(settings.wren, settings.principal, database, settings.reference_date)
    with pytest.raises(AppError):
        await adapter.query(ReportsInput(context_id="report-catalog", subject="Microsoft"))
