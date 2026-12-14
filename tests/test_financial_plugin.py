from decimal import Decimal

import pytest

from contextzen.adapters.financials import FixtureFinancials
from contextzen.agent import validate_answer
from contextzen.app import build_tools
from contextzen.evaluate import Cases, score
from contextzen.models import (
    AppError,
    FinancialComparison,
    FinancialFixture,
    FinancialsInput,
    Fixture,
    Settings,
    SourceError,
)
from contextzen.plugin_loader import Plugin, PluginRegistry, load_yaml
from contextzen.tools import ResearchTools
from tests.conftest import ROOT
from tests.test_research import answer_with


@pytest.fixture
def financial_fixture() -> FinancialFixture:
    return load_yaml(ROOT / "sample-data" / "financials.yaml", FinancialFixture)


def request(company: str = "Microsoft") -> FinancialsInput:
    return FinancialsInput(
        context_id="company-financials",
        company=company,
        period="2026-Q3",
        comparison_period="2026-Q2",
    )


def test_registry_loads_both_plugins_and_routes_to_the_owner(
    workspace: tuple[Settings, PluginRegistry, Fixture],
) -> None:
    _, registry, _ = workspace
    assert registry.versions() == ["investment-research@1.0.0", "company-financial-analysis@1.0.0"]
    assert registry.load_skill("find-reports") == (
        ROOT / "plugins" / "investment-research" / "skills" / "find-reports.md"
    ).read_text(encoding="utf-8")
    assert registry.load_skill("compare-financials") == (
        ROOT / "plugins" / "company-financial-analysis" / "skills" / "compare-financials.md"
    ).read_text(encoding="utf-8")
    assert registry.skill_owners["compare-financials"].manifest.id == "company-financial-analysis"
    with pytest.raises(AppError, match="Unknown skill"):
        registry.load_skill("not-installed")


@pytest.mark.parametrize("collision", ["plugin", "skill", "context"])
def test_registry_rejects_ambiguous_ids(collision: str) -> None:
    first = Plugin(ROOT / "plugins" / "investment-research")
    second = Plugin(ROOT / "plugins" / "investment-research")
    if collision != "plugin":
        second.manifest = second.manifest.model_copy(update={"id": "another-plugin"})
    if collision == "context":
        second.skills = {f"other-{key}": value for key, value in second.skills.items()}
    with pytest.raises(AppError, match=f"Duplicate {collision} ID"):
        PluginRegistry([first, second])


def test_registry_and_finance_tool_respect_configured_plugin_list(
    workspace: tuple[Settings, PluginRegistry, Fixture],
) -> None:
    settings, registry, fixture = workspace
    research_only = PluginRegistry([registry.plugins[0]])
    research_tools, _ = build_tools(ROOT, settings, research_only, fixture)
    assert "query_financials" not in {tool.name for tool in research_tools.definitions()}
    assert "compare-financials" not in research_only.skill_owners
    finance_only = PluginRegistry([registry.plugins[1]])
    assert "find-reports" not in finance_only.skill_owners


async def test_exact_financial_calculations_and_method_document(tools: ResearchTools) -> None:
    skill = await tools.execute("load_skill", {"skill_id": "compare-financials"})
    assert skill["plugin_id"] == "company-financial-analysis"
    method = await tools.execute("read_context", {"context_id": "financial-method"})
    assert method["status"] == "ok"
    result = await tools.execute("query_financials", request().model_dump())
    assert result["status"] == "ok"
    expected = load_yaml(ROOT / "evaluations" / "cases.yaml", Cases).cases[15]
    comparison = FinancialComparison.model_validate(result["comparison"])
    assert comparison == expected.expected_financial_comparison
    assert comparison.revenue_change_percent == "10.00"
    assert comparison.earnings_change_percent == "21.00"
    assert comparison.net_margin_change_pp == "2.00"


async def test_zero_and_negative_baselines_remain_explicit(
    financial_fixture: FinancialFixture,
    workspace: tuple[Settings, PluginRegistry, Fixture],
) -> None:
    settings, _, _ = workspace
    adapter = FixtureFinancials(financial_fixture, settings.principal, settings.reference_date)
    zero, gaps = await adapter.query(request("ZeroBase Demo"))
    assert zero is not None
    assert zero.revenue_change_percent is None
    assert zero.earnings_change_percent is None
    assert zero.comparison.net_margin_percent is None
    assert zero.net_margin_change_pp is None
    assert len(gaps) == 3
    loss, gaps = await adapter.query(request("Loss Demo"))
    assert loss is not None
    assert loss.earnings_change == "15.00"
    assert loss.earnings_change_percent is None
    assert loss.net_margin_change_pp == "14.17"
    assert len(gaps) == 1


@pytest.mark.parametrize("company", ["UnknownCo", "Restricted Demo"])
async def test_missing_and_restricted_financials_are_not_zero(
    tools: ResearchTools,
    company: str,
) -> None:
    result = await tools.execute("query_financials", request(company).model_dump())
    assert result["status"] == "no_data"
    assert result["comparison"] is None
    assert result["limitations"]
    assert not tools.financial_results


async def test_future_and_reversed_periods(tools: ResearchTools) -> None:
    future = request().model_copy(update={"period": "2026-Q4"})
    result = await tools.execute("query_financials", future.model_dump())
    assert result["status"] == "no_data"
    reversed_periods = request().model_copy(update={"comparison_period": "2026-Q4"})
    result = await tools.execute("query_financials", reversed_periods.model_dump())
    assert result["status"] == "error"


@pytest.mark.parametrize("bad_data", ["duplicate", "currency", "unit"])
async def test_ambiguous_or_incompatible_financial_rows_fail(
    financial_fixture: FinancialFixture,
    workspace: tuple[Settings, PluginRegistry, Fixture],
    bad_data: str,
) -> None:
    settings, _, _ = workspace
    rows = list(financial_fixture.rows)
    if bad_data == "duplicate":
        rows.append(rows[0])
    else:
        rows[0] = rows[0].model_copy(
            update={
                "currency" if bad_data == "currency" else "unit": "EUR"
                if bad_data == "currency"
                else "billions"
            }
        )
    adapter = FixtureFinancials(
        financial_fixture.model_copy(update={"rows": rows}),
        settings.principal,
        settings.reference_date,
    )
    with pytest.raises(SourceError):
        await adapter.query(request())


async def test_margin_change_rounds_only_final_difference(
    financial_fixture: FinancialFixture,
    workspace: tuple[Settings, PluginRegistry, Fixture],
) -> None:
    settings, _, _ = workspace
    rows = [
        financial_fixture.rows[0].model_copy(
            update={"revenue": Decimal("3"), "earnings": Decimal("1")}
        ),
        financial_fixture.rows[1].model_copy(
            update={"revenue": Decimal("6"), "earnings": Decimal("1")}
        ),
    ]
    adapter = FixtureFinancials(
        financial_fixture.model_copy(update={"rows": rows}),
        settings.principal,
        settings.reference_date,
    )
    result, _ = await adapter.query(request())
    assert result is not None
    assert result.current.net_margin_percent == "16.67"
    assert result.comparison.net_margin_percent == "33.33"
    assert result.net_margin_change_pp == "-16.67"


async def test_no_live_financial_fixture_fallback(tools: ResearchTools) -> None:
    tools.financials = None
    result = await tools.execute("query_financials", request().model_dump())
    assert result["status"] == "error"
    assert "fixture-only" in str(result)
    assert tools.source_failures == ["query_financials"]
    assert not tools.evidence


async def test_altered_financial_answer_is_rejected_and_scored(tools: ResearchTools) -> None:
    await tools.execute("load_skill", {"skill_id": "compare-financials"})
    result = await tools.execute("query_financials", request().model_dump())
    comparison = FinancialComparison.model_validate(result["comparison"])
    answer = answer_with(
        financial_comparison=comparison,
        claims=[
            {"text": "Synthetic financial comparison.", "evidence_refs": [result["evidence_id"]]}
        ],
    )
    validate_answer(answer, tools)
    case = next(
        c
        for c in load_yaml(ROOT / "evaluations" / "cases.yaml", Cases).cases
        if c.id == "financial-microsoft"
    )
    answer = answer.model_copy(
        update={
            "financial_comparison": comparison.model_copy(
                update={"earnings_change_percent": "99.00"}
            )
        }
    )
    assert not score(case, answer, tools, "fixture")["exact_financial_comparison"]
    with pytest.raises(AppError, match="financial values"):
        validate_answer(answer, tools)


async def test_finance_outage_is_recorded(
    workspace: tuple[Settings, PluginRegistry, Fixture],
) -> None:
    settings, registry, fixture = workspace
    tools, cleanup = build_tools(ROOT, settings, registry, fixture, fault="financials")
    try:
        result = await tools.execute("query_financials", request().model_dump())
        assert result["status"] == "error"
        assert tools.source_failures == ["query_financials"]
    finally:
        cleanup()
