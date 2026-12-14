import sqlite3
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from copilot.session import CopilotSession
from copilot.session_events import AssistantMessageData
from pydantic import ValidationError

from contextzen.adapters.ai_search import security_filter
from contextzen.adapters.fixtures import FixtureAnalytics, FixtureDocuments
from contextzen.adapters.wren import approved_sql, execute_readonly, validate_sql
from contextzen.agent import ResearchAgent, validate_answer
from contextzen.app import seed_database
from contextzen.evaluate import Cases, score
from contextzen.models import (
    Answer,
    AppError,
    CitationClaim,
    Fixture,
    Principal,
    ReportsInput,
    SearchInput,
    Settings,
)
from contextzen.plugin_loader import PluginRegistry, inside, load_yaml
from contextzen.tools import ResearchTools
from tests.conftest import ROOT

EXPECTED = ["MS-007", "MS-006", "MS-005", "MS-004", "MS-003"]


async def test_last_five_are_sorted_authorized_and_not_future(tools: ResearchTools) -> None:
    result = await tools.execute(
        "query_reports", {"context_id": "report-catalog", "subject": "Microsoft"}
    )
    assert result["status"] == "ok"
    assert tools.report_lists == [EXPECTED]
    assert "executive-secret" not in str(result)
    assert "MS-FUTURE" not in str(result)
    assert "2026-12-10" in str(result)


async def test_tied_dates_use_report_id_not_input_order(
    workspace: tuple[Settings, PluginRegistry, Fixture],
) -> None:
    settings, _, fixture = workspace
    reports = [
        row.model_copy(update={"published_at": date(2026, 12, 10)})
        for row in reversed(fixture.reports[:3])
    ]
    adapter = FixtureAnalytics(
        fixture.model_copy(update={"reports": reports}),
        settings.principal,
        settings.reference_date,
    )
    rows, _ = await adapter.query(ReportsInput(context_id="report-catalog", subject="Microsoft"))
    assert [row.report_id for row in rows] == ["MS-005", "MS-006", "MS-007"]


async def test_unknown_subject_is_explicit_no_data(tools: ResearchTools) -> None:
    result = await tools.execute(
        "query_reports", {"context_id": "report-catalog", "subject": "UnknownCo"}
    )
    assert result["status"] == "no_data"
    assert result["reports"] == []
    assert result["limitations"]


async def test_short_catalog_does_not_pad_with_search_documents(tools: ResearchTools) -> None:
    result = await tools.execute(
        "query_reports", {"context_id": "report-catalog", "subject": "Middle East"}
    )
    assert tools.report_lists == [["ME-004", "ME-003"]]
    assert result["limitations"]


async def test_restricted_and_unlisted_document_reads_are_denied(tools: ResearchTools) -> None:
    result = await tools.execute(
        "read_context",
        {"context_id": "research-reports", "report_document_id": "executive-secret"},
    )
    assert result["status"] == "error"
    assert not tools.evidence
    with pytest.raises(AppError, match="unavailable or access denied"):
        await tools.documents.read("executive-secret")


async def test_catalog_grants_read_but_metadata_does_not_supply_document_text(
    tools: ResearchTools,
) -> None:
    catalog = await tools.execute(
        "query_reports", {"context_id": "report-catalog", "subject": "Microsoft", "limit": 1}
    )
    assert "content" not in str(catalog)
    document = await tools.execute(
        "read_context", {"context_id": "research-reports", "report_document_id": "ms-007"}
    )
    assert document["status"] == "ok"
    assert "doc:ms-007" in tools.evidence


async def test_search_returns_positive_and_negative_evidence(tools: ResearchTools) -> None:
    result = await tools.execute(
        "search_context",
        {"context_id": "research-reports", "subject": "Middle East", "query": "stabilization"},
    )
    assert result["status"] == "ok"
    assert {"doc:me-security", "doc:me-shipping", "doc:me-diplomacy"}.issubset(tools.evidence)
    assert "EXECUTIVE_ONLY_7391" not in str(result)


async def test_search_date_boundary_is_enforced(tools: ResearchTools) -> None:
    result = await tools.execute(
        "search_context",
        {
            "context_id": "research-reports",
            "subject": "Middle East",
            "query": "security",
            "since": "2026-12-10",
        },
    )
    assert result["status"] == "ok"
    assert set(tools.evidence) == {"doc:me-security"}
    future = await tools.execute(
        "search_context",
        {
            "context_id": "research-reports",
            "subject": "Middle East",
            "query": "security",
            "since": "2027-01-01",
        },
    )
    assert future["status"] == "error"


async def test_source_failures_are_errors_not_empty_success(
    workspace: tuple[Settings, PluginRegistry, Fixture],
) -> None:
    settings, _, fixture = workspace
    adapter = FixtureDocuments(fixture, settings.principal, 5, settings.reference_date, fail=True)
    with pytest.raises(AppError, match="unavailable"):
        await adapter.search(
            SearchInput(context_id="research-reports", subject="Middle East", query="security")
        )


async def test_invalid_args_and_tool_budget_are_explicit(tools: ResearchTools) -> None:
    invalid = await tools.execute(
        "query_reports", {"context_id": "report-catalog", "subject": "Microsoft", "limit": 50}
    )
    assert invalid["status"] == "error"
    tools.calls = tools.max_calls
    limited = await tools.execute("load_skill", {"skill_id": "find-reports"})
    assert limited["status"] == "error"
    assert "limit" in str(limited)


def test_plugin_files_cannot_escape_package(tmp_path: Path) -> None:
    with pytest.raises(AppError, match="inside"):
        inside(tmp_path, "..\\secret.md")


def test_malformed_yaml_is_a_user_visible_configuration_error(tmp_path: Path) -> None:
    path = tmp_path / "sources.yaml"
    path.write_text("mode: [fixture\n", encoding="utf-8")
    with pytest.raises(AppError, match="Invalid YAML in sources.yaml"):
        load_yaml(path, Settings)


def test_search_filter_uses_trusted_grants_and_escapes_values(
    workspace: tuple[Settings, PluginRegistry, Fixture],
) -> None:
    settings, _, _ = workspace
    principal = Principal(id="test", groups=["reader's-group"], collections=["research"])
    result = security_filter(settings.search, principal, settings.reference_date)
    assert "reader''s-group" in result
    assert "allowed_groups/any" in result
    assert "collection eq 'research'" in result
    assert "published_at lt 2026-12-12T00:00:00Z" in result


@pytest.mark.parametrize(
    "attack",
    [
        "SELECT * FROM reports",
        "SELECT * FROM approved_reports; DELETE FROM reports",
        "SELECT readfile('secret')",
        "SELECT * FROM approved_reports UNION SELECT * FROM reports",
    ],
)
def test_generated_sql_rejects_unapproved_shapes(
    workspace: tuple[Settings, PluginRegistry, Fixture],
    attack: str,
) -> None:
    settings, _, _ = workspace
    with pytest.raises(AppError):
        validate_sql(
            attack,
            ReportsInput(context_id="report-catalog", subject="Microsoft"),
            settings.principal,
            settings.reference_date,
        )


def test_live_sqlite_execution_matches_independent_fixture_expectations(
    tmp_path: Path,
    workspace: tuple[Settings, PluginRegistry, Fixture],
) -> None:
    settings, _, fixture = workspace
    path = seed_database(tmp_path, settings, fixture)
    request = ReportsInput(context_id="report-catalog", subject="Microsoft")
    sql = approved_sql(request, settings.principal, settings.reference_date)
    assert validate_sql(sql, request, settings.principal, settings.reference_date) == sql
    rows = execute_readonly(path, sql)
    assert [row.report_id for row in rows] == EXPECTED
    with pytest.raises(sqlite3.DatabaseError):
        execute_readonly(path, "SELECT * FROM reports")
    with pytest.raises(sqlite3.DatabaseError):
        execute_readonly(path, "DELETE FROM reports")
    with pytest.raises(AppError, match="already exists"):
        seed_database(tmp_path, settings, fixture)


def test_sql_cannot_broaden_scope_or_override_as_of(
    workspace: tuple[Settings, PluginRegistry, Fixture],
) -> None:
    settings, _, _ = workspace
    request = ReportsInput(context_id="report-catalog", subject="Microsoft")
    sql = approved_sql(request, settings.principal, settings.reference_date)
    for changed in (
        sql.replace("Microsoft", "Other"),
        sql.replace("2026-12-11", "2027-01-01"),
        sql.replace("LIMIT 5", "LIMIT 50"),
        sql.replace("research-demo", "executives"),
    ):
        with pytest.raises(AppError, match="approved"):
            validate_sql(changed, request, settings.principal, settings.reference_date)


def answer_with(**updates: object) -> Answer:
    values: dict[str, object] = {
        "as_of": "2026-12-11",
        "status": "complete",
        "summary": "Synthetic fixture results.",
        "claims": [{"text": "A report exists.", "evidence_refs": ["query:test"]}],
        "limitations": [],
        "clarification_question": None,
        "report_ids": [],
        "assessment": "not_applicable",
        "financial_comparison": None,
    }
    values.update(updates)
    return Answer.model_validate(values)


def test_unknown_citations_and_fabricated_report_ids_are_rejected(tools: ResearchTools) -> None:
    with pytest.raises(AppError, match="not retrieved"):
        validate_answer(answer_with(), tools)
    tools.evidence["query:test"] = {}
    with pytest.raises(AppError, match="report IDs"):
        validate_answer(answer_with(report_ids=["invented"]), tools)
    with pytest.raises(AppError, match="inline citation"):
        validate_answer(answer_with(summary="Fake [doc:invented]"), tools)


async def test_evaluator_fails_wrong_order_and_unresolved_references(tools: ResearchTools) -> None:
    case = load_yaml(ROOT / "evaluations" / "cases.yaml", Cases).cases[0]
    await tools.execute("load_skill", {"skill_id": "find-reports"})
    answer = answer_with(report_ids=list(reversed(EXPECTED)))
    checks = score(case, answer, tools, "fixture")
    assert not checks["exact_report_ids_and_order"]
    assert not checks["citations_resolve"]
    assert checks["appropriate_skill_loaded"]


def test_structured_answer_schema_requires_nullable_fields() -> None:
    schema = Answer.model_json_schema()
    assert set(schema["required"]) == set(schema["properties"])
    with pytest.raises(ValidationError):
        Answer.model_validate({"status": "complete"})
    assert CitationClaim(text="Evidence", evidence_refs=["doc:one"]).evidence_refs == ["doc:one"]


async def test_validation_correction_is_bounded_and_recorded(
    tools: ResearchTools,
    workspace: tuple[Settings, PluginRegistry, Fixture],
) -> None:
    settings, _, _ = workspace
    tools.evidence["query:test"] = {}
    invalid = answer_with(report_ids=["invented"])
    valid = answer_with()
    session = AsyncMock(spec=CopilotSession)
    session.send_and_wait.side_effect = [
        SimpleNamespace(data=AssistantMessageData(content=a.model_dump_json(), message_id="test"))
        for a in (invalid, valid)
    ]
    agent = ResearchAgent(settings, tools, ROOT)
    agent.session = session
    answer = await agent.ask("Show a report.")
    assert answer == valid
    assert session.send_and_wait.await_count == 2
    assert len(agent.validation_errors) == 1


async def test_second_invalid_answer_is_rejected(
    tools: ResearchTools,
    workspace: tuple[Settings, PluginRegistry, Fixture],
) -> None:
    settings, _, _ = workspace
    session = AsyncMock(spec=CopilotSession)
    session.send_and_wait.return_value = SimpleNamespace(
        data=AssistantMessageData(content=answer_with().model_dump_json(), message_id="test")
    )
    agent = ResearchAgent(settings, tools, ROOT)
    agent.session = session
    with pytest.raises(AppError, match="not retrieved"):
        await agent.ask("Show a report.")
    assert session.send_and_wait.await_count == 2
    assert len(agent.validation_errors) == 2


def test_source_failure_cannot_be_hidden_by_clarification_status(tools: ResearchTools) -> None:
    tools.source_failures = ["search_context"]
    with pytest.raises(AppError, match="source failures require partial"):
        validate_answer(
            answer_with(
                status="clarification",
                claims=[],
                clarification_question="Which conflict?",
                limitations=["Source unavailable."],
            ),
            tools,
        )


def test_research_with_optional_followup_is_not_a_pure_clarification(
    tools: ResearchTools,
) -> None:
    tools.evidence["query:test"] = {}
    with pytest.raises(AppError, match="substantive research"):
        validate_answer(
            answer_with(
                status="clarification", clarification_question="Which country specifically?"
            ),
            tools,
        )
