"""CLI entry points. Fixture mode still uses the real SDK for ask/chat/evaluate."""

import argparse
import asyncio
import json
import logging
import os
import sqlite3
import sys
from collections.abc import Callable
from importlib.metadata import version
from pathlib import Path

from copilot import JsonRpcError
from pydantic import ValidationError

from contextzen.adapters.ai_search import AzureSearchDocuments
from contextzen.adapters.financials import FixtureFinancials
from contextzen.adapters.fixtures import FixtureAnalytics, FixtureDocuments
from contextzen.adapters.wren import COLUMNS, WrenAnalytics
from contextzen.agent import ResearchAgent
from contextzen.models import AppError, FinancialFixture, Fixture, Settings
from contextzen.plugin_loader import PluginRegistry, inside, load_workspace, load_yaml
from contextzen.tools import ResearchTools


def build_tools(
    root: Path,
    settings: Settings,
    plugin: PluginRegistry,
    fixture: Fixture,
    fault: str = "none",
) -> tuple[ResearchTools, Callable[[], None]]:
    if settings.mode == "fixture":
        financial_fixture = (
            load_yaml(inside(root, settings.financial_fixture_file), FinancialFixture)
            if "company-financials" in plugin.contexts
            else None
        )
        document_fixture = fixture
        if financial_fixture is not None:
            document_fixture = fixture.model_copy(
                update={"documents": [*fixture.documents, *financial_fixture.documents]}
            )
        documents = FixtureDocuments(
            document_fixture,
            settings.principal,
            settings.search.top_k,
            settings.reference_date,
            fail=fault == "documents",
        )
        analytics = FixtureAnalytics(
            fixture, settings.principal, settings.reference_date, fail=fault == "catalog"
        )
        return ResearchTools(
            plugin,
            documents,
            analytics,
            settings.principal,
            settings.reference_date,
            settings.limits.max_tool_calls,
            financials=(
                FixtureFinancials(
                    financial_fixture,
                    settings.principal,
                    settings.reference_date,
                    fail=fault == "financials",
                )
                if financial_fixture is not None
                else None
            ),
        ), lambda: None
    if fault != "none":
        raise AppError("Injected failures are supported only in fixture mode.")
    wren = WrenAnalytics(
        settings.wren,
        settings.principal,
        inside(root, settings.wren.database),
        settings.reference_date,
    )
    search = AzureSearchDocuments(settings.search, settings.principal, settings.reference_date)
    return ResearchTools(
        plugin,
        search,
        wren,
        settings.principal,
        settings.reference_date,
        settings.limits.max_tool_calls,
    ), search.close


def seed_database(root: Path, settings: Settings, fixture: Fixture) -> Path:
    path = inside(root, settings.wren.database)
    if path.exists():
        raise AppError(
            "Database already exists; choose a new configured path. No data overwritten."
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    try:
        connection.execute(
            "CREATE TABLE reports (report_id TEXT PRIMARY KEY, title TEXT NOT NULL, "
            "subject TEXT NOT NULL, published_at TEXT NOT NULL, publisher TEXT NOT NULL, "
            "document_id TEXT NOT NULL, collection TEXT NOT NULL, access_group TEXT NOT NULL)"
        )
        connection.executemany(
            f"INSERT INTO reports VALUES ({', '.join('?' for _ in COLUMNS)})",
            [
                tuple(row.model_dump(mode="json")[column] for column in COLUMNS)
                for row in fixture.reports
            ],
        )
        connection.execute(
            f"CREATE VIEW approved_reports AS SELECT {', '.join(COLUMNS)} FROM reports"
        )
        connection.commit()
    finally:
        connection.close()
    return path


def seed_search(settings: Settings, fixture: Fixture) -> None:
    from azure.core.exceptions import ResourceExistsError
    from azure.identity import DefaultAzureCredential
    from azure.search.documents import SearchClient
    from azure.search.documents.indexes import SearchIndexClient
    from azure.search.documents.indexes.models import (
        SearchableField,
        SearchField,
        SearchFieldDataType,
        SearchIndex,
        SimpleField,
    )

    endpoint = os.environ.get(settings.search.endpoint_env)
    if not endpoint or not endpoint.startswith("https://"):
        raise AppError("Set AZURE_SEARCH_ENDPOINT to an HTTPS endpoint first.")
    f = settings.search.fields
    fields = [
        SimpleField(name=f.id, type="Edm.String", key=True, filterable=True, sortable=True),
        SearchableField(name=f.title, type="Edm.String"),
        SearchableField(name=f.content, type="Edm.String"),
        SimpleField(name=f.source_url, type="Edm.String"),
        SearchField(
            name=f.groups,
            type=SearchFieldDataType.Collection(SearchFieldDataType.String),
            filterable=True,
            hidden=True,
        ),
        SimpleField(name=f.collection, type="Edm.String", filterable=True),
        SimpleField(name=f.subject, type="Edm.String", filterable=True),
        SimpleField(name=f.published_at, type="Edm.DateTimeOffset", filterable=True, sortable=True),
    ]
    with DefaultAzureCredential() as credential:
        with SearchIndexClient(endpoint, credential) as indexes:
            try:
                indexes.create_index(SearchIndex(name=settings.search.index_name, fields=fields))
            except ResourceExistsError as error:
                raise AppError(
                    "Search index already exists. Choose a new demo index; no index overwritten."
                ) from error
        documents = [
            {
                f.id: d.id,
                f.title: d.title,
                f.content: d.content,
                f.source_url: d.source_url,
                f.groups: d.allowed_groups,
                f.collection: d.collection,
                f.subject: d.subject,
                f.published_at: f"{d.published_at.isoformat()}T00:00:00Z",
            }
            for d in fixture.documents
        ]
        with SearchClient(endpoint, settings.search.index_name, credential) as client:
            results = client.upload_documents(documents)
            if any(not result.succeeded for result in results):
                raise AppError("Search upload was partially unsuccessful. Inspect the demo index.")


def show_answer(answer: object) -> None:
    from contextzen.models import Answer

    if not isinstance(answer, Answer):
        raise TypeError("Expected an Answer.")
    print(f"\n[{answer.status}; as of {answer.as_of}] {answer.summary}")
    for claim in answer.claims:
        print(f"- {claim.text} " + " ".join(f"[{ref}]" for ref in claim.evidence_refs))
    for limitation in answer.limitations:
        print(f"Limitation: {limitation}")
    if answer.clarification_question:
        print(answer.clarification_question)


async def run(args: argparse.Namespace) -> int:
    root = args.root.resolve()
    settings, plugin, fixture = load_workspace(root)
    if args.mode:
        settings = settings.model_copy(update={"mode": args.mode})
    if args.parallel:
        settings = settings.model_copy(
            update={"parallel": settings.parallel.model_copy(update={"enabled": True})}
        )
    cache = root / ".contextzen-runtime"
    if (cache / "prebuilds").is_dir():
        os.environ.setdefault("COPILOT_CLI_EXTRACT_DIR", str(cache))
    if args.command == "doctor":
        print(
            json.dumps(
                {
                    "sdk": version("microsoft-copilot-sdk"),
                    "mode": settings.mode,
                    "plugins": plugin.versions(),
                    "fixture": fixture.version,
                    "as_of": settings.reference_date.isoformat(),
                    "parallel": settings.parallel.model_dump(),
                    "model": os.environ.get("COPILOT_MODEL", "runtime default"),
                    "live_environment_present": {
                        key: bool(os.environ.get(key))
                        for key in (
                            settings.search.endpoint_env,
                            settings.wren.api_key_env,
                            settings.wren.project_id_env,
                        )
                    },
                    "note": (
                        "Configuration check only; no model, Search, or Wren connectivity tested."
                    ),
                },
                indent=2,
            )
        )
        return 0
    if args.command == "inspect":
        print(json.dumps(plugin.catalog(), indent=2))
        return 0
    if args.command == "seed":
        print(f"Created synthetic report database: {seed_database(root, settings, fixture)}")
        return 0
    if args.command == "seed-search":
        seed_search(settings, fixture)
        print("Created and populated a new synthetic demo index.")
        return 0
    if args.command == "evaluate":
        from contextzen.evaluate import evaluate

        return await evaluate(root, settings, plugin, fixture, args)
    tools, cleanup = build_tools(root, settings, plugin, fixture)
    try:
        if args.command == "demo":
            # Explicit adapter demonstration, never advertised as an agent evaluation.
            catalog = await tools.execute(
                "query_reports",
                {"context_id": "report-catalog", "subject": "Microsoft", "limit": 5},
            )
            evidence = await tools.execute(
                "search_context",
                {
                    "context_id": "research-reports",
                    "subject": "Middle East",
                    "query": "stabilization",
                },
            )
            print(
                json.dumps(
                    {
                        "note": "Adapter demo ONLY. No Copilot SDK/model call was made.",
                        "catalog": catalog,
                        "situation_evidence": evidence,
                    },
                    indent=2,
                )
            )
            return 0
        async with ResearchAgent(settings, tools, root) as agent:
            if args.command == "ask":
                answer = await agent.ask(args.question)
                if args.json:
                    print(answer.model_dump_json(indent=2))
                else:
                    show_answer(answer)
                return 0
            print(
                f"ContextZen / {settings.mode} / as of {settings.reference_date}. "
                "Type exit to stop."
            )
            while True:
                question = await asyncio.to_thread(input, "\nYou: ")
                if question.strip().lower() in {"exit", "quit"}:
                    break
                if question.strip():
                    show_answer(await agent.ask(question))
        return 0
    finally:
        cleanup()


def main() -> None:
    parser = argparse.ArgumentParser(description="ContextZen investment research MVP")
    parser.add_argument(
        "--root", type=Path, default=Path.cwd(), help="Workspace with config/plugins"
    )
    parser.add_argument("--mode", choices=["fixture", "live"])
    parser.add_argument(
        "--parallel", action="store_true",
        help="Enable bounded coordinator/worker research; simple tasks can still run directly",
    )
    parser.add_argument(
        "--verbose", action="store_true", help="Log tool names/status, not source text"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("doctor", "inspect", "seed", "seed-search", "demo", "chat"):
        commands.add_parser(name)
    ask = commands.add_parser("ask")
    ask.add_argument("question")
    ask.add_argument("--json", action="store_true")
    evaluation = commands.add_parser("evaluate")
    evaluation.add_argument("--case", action="append", help="Case ID; repeat to select multiple")
    evaluation.add_argument("--output", type=Path, default=Path("results"))
    evaluation.add_argument("--repeat", type=int, default=1, choices=range(1, 4))
    args = parser.parse_args()
    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING,
        format="%(levelname)s %(name)s: %(message)s",
    )
    try:
        code = asyncio.run(run(args))
    except (
        AppError,
        ValidationError,
        JsonRpcError,
        OSError,
        RuntimeError,
        ValueError,
        TimeoutError,
    ) as error:
        print(f"ContextZen failed: {error}", file=sys.stderr)
        code = 1
    except (KeyboardInterrupt, EOFError):
        code = 130
    raise SystemExit(code)
