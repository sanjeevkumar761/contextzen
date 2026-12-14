import asyncio
from unittest.mock import AsyncMock

import pytest
from copilot import CopilotClient
from copilot.session import CopilotSession

from contextzen.agent import ResearchAgent, validate_answer
from contextzen.evaluate import Cases, score
from contextzen.models import (
    Answer,
    AppError,
    FinancialComparison,
    Fixture,
    ParallelResearchInput,
    ResearchTask,
    Settings,
)
from contextzen.parallel import PROFILES, ParallelResearch
from contextzen.plugin_loader import PluginRegistry, load_yaml
from contextzen.tools import RequestBudget, ResearchTools
from tests.conftest import ROOT
from tests.test_research import answer_with


def batch(*profiles: str) -> ParallelResearchInput:
    return ParallelResearchInput.model_validate({
        "tasks": [
            {
                "task_id": f"task-{index}", "profile": profile,
                "question": "Investigate Microsoft using synthetic sources.",
                "deliverable": "Return cited findings.",
            }
            for index, profile in enumerate(profiles or ("research", "financials"))
        ]
    })


@pytest.fixture
def shared_client() -> AsyncMock:
    client = AsyncMock(spec=CopilotClient)
    client.create_session.side_effect = lambda **kwargs: AsyncMock(spec=CopilotSession)
    return client


@pytest.fixture
def dispatcher(
    tools: ResearchTools, shared_client: AsyncMock,
    workspace: tuple[Settings, PluginRegistry, Fixture],
) -> ParallelResearch:
    settings, _, _ = workspace
    tools.budget = RequestBudget(40)
    return ParallelResearch(settings, tools, ROOT, shared_client)


async def findings(agent: ResearchAgent) -> Answer:
    tools = agent.tools
    tools.begin_turn()
    if tools.scope == PROFILES["financials"].scope:
        await tools.execute("load_skill", {"skill_id": "compare-financials"})
        await tools.execute("read_context", {"context_id": "financial-method"})
        result = await tools.execute("query_financials", {
            "context_id": "company-financials", "company": "Microsoft",
            "period": "2026-Q3", "comparison_period": "2026-Q2",
        })
        comparison = FinancialComparison.model_validate(result["comparison"])
        return answer_with(
            financial_comparison=comparison,
            claims=[{"text": "Synthetic financials.", "evidence_refs": [result["evidence_id"]]}],
        )
    await tools.execute("load_skill", {"skill_id": "find-reports"})
    result = await tools.execute("query_reports", {
        "context_id": "report-catalog", "subject": "Microsoft", "limit": 1,
    })
    await tools.execute("read_context", {
        "context_id": "research-reports", "report_document_id": "ms-007",
    })
    return answer_with(
        report_ids=["MS-007"],
        claims=[{"text": "Synthetic report.", "evidence_refs": [result["evidence_id"]]}],
    )


async def test_workers_overlap_and_import_verified_evidence_without_shared_state(
    dispatcher: ParallelResearch, monkeypatch: pytest.MonkeyPatch,
    shared_client: AsyncMock,
) -> None:
    ready = asyncio.Event()
    agents: list[ResearchAgent] = []

    async def investigate(agent: ResearchAgent, question: str) -> Answer:
        agents.append(agent)
        if len(agents) == 2:
            ready.set()
        await asyncio.wait_for(ready.wait(), 2)
        return await findings(agent)

    monkeypatch.setattr(ResearchAgent, "ask", investigate)
    result = await dispatcher.run(batch())
    assert result["status"] == "ok"
    assert len(agents) == 2
    assert agents[0].client is agents[1].client is shared_client
    assert agents[0].tools is not agents[1].tools
    assert agents[0].tools.evidence.keys().isdisjoint(agents[1].tools.evidence)
    assert all(agent.tools.scope is not None for agent in agents)
    assert dispatcher.tools.financial_results
    assert dispatcher.tools.report_lists == [["MS-007"]]
    assert "ms-007" in dispatcher.tools.readable_report_ids
    assert len(dispatcher.tools.evidence) == 4
    case = load_yaml(ROOT / "evaluations" / "cases.yaml", Cases).cases[0].model_copy(
        update={"required_worker_profiles": ["research", "financials"]}
    )
    assert score(case, answer_with(), dispatcher.tools, "fixture")["workers_overlapped"]
    assert all(ref.split(":")[1].startswith("w") for ref in dispatcher.tools.evidence)
    shared_client.start.assert_not_awaited()
    shared_client.stop.assert_not_awaited()
    assert all(agent.session is not None for agent in agents)
    for agent in agents:
        assert isinstance(agent.session, AsyncMock)
        agent.session.disconnect.assert_awaited_once()
    financial = next(
        agent for agent in agents if agent.tools.scope == PROFILES["financials"].scope
    )
    assert "find-reports" not in str(financial.tools.catalog())
    assert "run_parallel_research" not in {
        tool.name for tool in financial.tools.definitions()
    }


async def test_worker_scope_is_enforced_even_for_direct_tool_calls(tools: ResearchTools) -> None:
    research = tools.fork(PROFILES["research"].scope, "worker-", 10)
    finance = tools.fork(PROFILES["financials"].scope, "finance-", 10)
    for name, arguments in [
        ("load_skill", {"skill_id": "compare-financials"}),
        ("read_context", {"context_id": "financial-method"}),
        ("query_financials", {}),
        ("run_parallel_research", batch().model_dump()),
    ]:
        assert (await research.execute(name, arguments))["status"] == "error"
    assert (await finance.execute("search_context", {
        "context_id": "research-reports", "subject": "Microsoft", "query": "risk",
    }))["status"] == "error"
    assert not research.evidence and not finance.evidence
    # Even a legitimate search context cannot expose the other plugin's documents.
    result = await research.execute("search_context", {
        "context_id": "research-reports", "subject": "Method", "query": "definitions",
    })
    assert "financial-method" not in str(result)
    assert research.documents is not tools.documents
    assert research.principal.collections == ["investment-research"]
    assert tools.principal.collections == ["investment-research", "company-financials"]


async def test_aggregate_budget_is_shared_and_not_reset_by_workers(tools: ResearchTools) -> None:
    tools.budget = RequestBudget(2)
    first = tools.fork(PROFILES["research"].scope, "one-", 10)
    second = tools.fork(PROFILES["financials"].scope, "two-", 10)
    await first.execute("load_skill", {"skill_id": "find-reports"})
    second.begin_turn()
    await second.execute("load_skill", {"skill_id": "compare-financials"})
    result = await tools.execute("load_skill", {"skill_id": "find-reports"})
    assert result["status"] == "error"
    assert "Request-wide" in str(result)
    assert tools.source_failures == ["load_skill"]
    assert tools.budget.used == 2


@pytest.mark.parametrize("invalid", ["duplicate", "limit", "missing-profile"])
async def test_invalid_batch_starts_no_workers(
    dispatcher: ParallelResearch, shared_client: AsyncMock, invalid: str,
) -> None:
    tasks = batch()
    if invalid == "duplicate":
        tasks.tasks[1].task_id = tasks.tasks[0].task_id
    elif invalid == "limit":
        tasks = batch("research", "financials", "counterevidence")
        dispatcher.settings = dispatcher.settings.model_copy(update={
            "parallel": dispatcher.settings.parallel.model_copy(update={"max_workers": 2})
        })
    else:
        del dispatcher.profiles["financials"]
    with pytest.raises(AppError):
        await dispatcher.run(tasks)
    shared_client.create_session.assert_not_awaited()
    assert not dispatcher.tools.delegated


@pytest.mark.parametrize("failure", ["provider", "invalid-evidence", "partial"])
async def test_worker_failure_is_explicit_and_independent_result_survives(
    dispatcher: ParallelResearch, monkeypatch: pytest.MonkeyPatch, failure: str,
) -> None:
    async def investigate(agent: ResearchAgent, question: str) -> Answer:
        if agent.tools.scope == PROFILES["financials"].scope:
            if failure == "provider":
                raise RuntimeError("Synthetic provider failure")
            if failure == "invalid-evidence":
                return answer_with()
            return answer_with(
                status="partial", claims=[], limitations=["Financial source unavailable."],
            )
        return await findings(agent)

    monkeypatch.setattr(ResearchAgent, "ask", investigate)
    result = await dispatcher.run(batch())
    assert result["status"] == "partial"
    assert dispatcher.tools.report_lists == [["MS-007"]]
    assert not dispatcher.tools.financial_results
    assert dispatcher.tools.research_gaps
    assert all("query:test" != ref for ref in dispatcher.tools.evidence)
    with pytest.raises(AppError, match="incomplete worker"):
        validate_answer(answer_with(), dispatcher.tools)
    validate_answer(
        answer_with(status="partial", claims=[], limitations=dispatcher.tools.research_gaps),
        dispatcher.tools,
    )
    with pytest.raises(AppError, match="one parallel"):
        await dispatcher.run(batch())


async def test_cancellation_drains_workers_and_disconnects_sessions(
    dispatcher: ParallelResearch, monkeypatch: pytest.MonkeyPatch,
) -> None:
    ready = asyncio.Event()
    agents: list[ResearchAgent] = []

    async def investigate(agent: ResearchAgent, question: str) -> Answer:
        agents.append(agent)
        if len(agents) == 2:
            ready.set()
        await asyncio.Event().wait()
        raise AssertionError("unreachable")

    monkeypatch.setattr(ResearchAgent, "ask", investigate)
    task = asyncio.create_task(dispatcher.run(batch()))
    await asyncio.wait_for(ready.wait(), 2)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert not dispatcher.active
    assert not dispatcher.tools.evidence
    assert len(dispatcher.tools.worker_records) == 2
    for agent in agents:
        assert isinstance(agent.session, AsyncMock)
        agent.session.disconnect.assert_awaited_once()


async def test_cancelled_sdk_wait_explicitly_aborts_session(
    tools: ResearchTools, workspace: tuple[Settings, PluginRegistry, Fixture],
) -> None:
    settings, _, _ = workspace
    agent = ResearchAgent(settings, tools, ROOT)
    session = AsyncMock(spec=CopilotSession)
    agent.session = session
    ready = asyncio.Event()

    async def wait(*args: object, **kwargs: object) -> None:
        ready.set()
        await asyncio.Event().wait()

    session.send_and_wait.side_effect = wait
    task = asyncio.create_task(agent.ask("Investigate."))
    await asyncio.wait_for(ready.wait(), 2)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    session.abort.assert_awaited_once()


async def test_worker_timeout_preserves_other_findings(
    dispatcher: ParallelResearch, monkeypatch: pytest.MonkeyPatch,
) -> None:
    dispatcher.settings = dispatcher.settings.model_copy(update={
        "parallel": dispatcher.settings.parallel.model_copy(update={"worker_timeout_seconds": 1})
    })

    async def investigate(agent: ResearchAgent, question: str) -> Answer:
        if agent.tools.scope == PROFILES["financials"].scope:
            await asyncio.Event().wait()
        return await findings(agent)

    monkeypatch.setattr(ResearchAgent, "ask", investigate)
    result = await dispatcher.run(batch())
    assert result["status"] == "partial"
    assert dispatcher.tools.report_lists == [["MS-007"]]
    assert "TimeoutError" in str(result)
    assert not dispatcher.active


async def test_parallel_is_opt_in_and_workers_never_delegate(
    tools: ResearchTools, shared_client: AsyncMock,
    workspace: tuple[Settings, PluginRegistry, Fixture],
) -> None:
    settings, _, _ = workspace
    assert not settings.parallel.enabled
    assert "run_parallel_research" not in {tool.name for tool in tools.definitions()}
    enabled = settings.model_copy(update={
        "parallel": settings.parallel.model_copy(update={"enabled": True})
    })
    worker = tools.fork(PROFILES["financials"].scope, "worker-", 10)
    async with ResearchAgent(enabled, worker, ROOT, shared_client=shared_client):
        assert worker.parallel_handler is None
    shared_client.stop.assert_not_awaited()


async def test_parallel_evaluator_uses_worker_traces_and_namespaced_sources(
    dispatcher: ParallelResearch, monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def investigate(agent: ResearchAgent, question: str) -> Answer:
        return await findings(agent)

    monkeypatch.setattr(ResearchAgent, "ask", investigate)
    await dispatcher.run(batch())
    case = next(
        case for case in load_yaml(ROOT / "evaluations" / "cases.yaml", Cases).cases
        if case.id == "cross-plugin-research-and-financials"
    )
    reference, comparison = next(iter(dispatcher.tools.financial_results.items()))
    document_ref = next(
        ref for ref, evidence in dispatcher.tools.evidence.items()
        if evidence.get("id") == "ms-007"
    )
    answer = answer_with(
        report_ids=["MS-007"], financial_comparison=comparison,
        claims=[{"text": "Synthetic findings.", "evidence_refs": [reference, document_ref]}],
    )
    validate_answer(answer, dispatcher.tools)
    case.required_citations = ["doc:ms-007"]
    assert all(score(case, answer, dispatcher.tools, "fixture").values())


async def test_colliding_worker_evidence_is_not_imported(
    dispatcher: ParallelResearch, monkeypatch: pytest.MonkeyPatch,
) -> None:
    dispatcher.tools.evidence["query:collision"] = {"original": True}

    async def investigate(agent: ResearchAgent, question: str) -> Answer:
        if agent.tools.scope == PROFILES["financials"].scope:
            agent.tools.evidence["query:collision"] = {"original": False}
            return answer_with(
                claims=[{"text": "Synthetic finding.", "evidence_refs": ["query:collision"]}],
            )
        return await findings(agent)

    monkeypatch.setattr(ResearchAgent, "ask", investigate)
    result = await dispatcher.run(batch())
    assert result["status"] == "partial"
    assert dispatcher.tools.evidence["query:collision"] == {"original": True}
    assert "collision" in str(result)


async def test_shared_runtime_client_is_owned_only_by_coordinator(
    tools: ResearchTools, shared_client: AsyncMock, monkeypatch: pytest.MonkeyPatch,
    workspace: tuple[Settings, PluginRegistry, Fixture],
) -> None:
    settings, _, _ = workspace
    enabled = settings.model_copy(update={
        "parallel": settings.parallel.model_copy(update={"enabled": True})
    })
    monkeypatch.setattr("contextzen.agent.CopilotClient", lambda **kwargs: shared_client)
    async with ResearchAgent(enabled, tools, ROOT):
        assert "run_parallel_research" in {tool.name for tool in tools.definitions()}
    shared_client.start.assert_awaited_once()
    shared_client.stop.assert_awaited_once()


def test_task_contract_rejects_untrusted_execution_fields() -> None:
    with pytest.raises(ValueError):
        ResearchTask.model_validate({
            "task_id": "one", "profile": "financials", "question": "Compare.",
            "deliverable": "Figures.", "credentials": "not-allowed",
        })


def test_evaluator_requires_research_overlap_not_just_session_lifecycle_overlap(
    tools: ResearchTools,
) -> None:
    case = load_yaml(ROOT / "evaluations" / "cases.yaml", Cases).cases[0].model_copy(
        update={"required_worker_profiles": ["research", "financials"]}
    )
    tools.worker_records = [
        {
            "profile": "research", "status": "complete", "started": 0.0, "finished": 10.0,
            "research_started": 1.0, "research_finished": 2.0,
        },
        {
            "profile": "financials", "status": "complete", "started": 0.0, "finished": 10.0,
            "research_started": 2.0, "research_finished": 3.0,
        },
    ]
    assert not score(case, answer_with(), tools, "fixture")["workers_overlapped"]
