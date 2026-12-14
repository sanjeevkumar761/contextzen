"""Controlled tools shared across plugins, with evidence and execution records."""

import json
import logging
import sqlite3
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import date
from uuid import uuid4

import httpx
from azure.core.exceptions import AzureError
from copilot.tools import Tool, ToolInvocation, ToolResult
from pydantic import ValidationError

from contextzen.adapters.financials import FixtureFinancials
from contextzen.adapters.fixtures import Analytics, Documents, visible_report
from contextzen.models import (
    AppError,
    Document,
    FinancialComparison,
    FinancialsInput,
    LoadSkillInput,
    Model,
    ParallelResearchInput,
    Principal,
    ReadReportInput,
    ReportsInput,
    SearchInput,
    SourceError,
)
from contextzen.plugin_loader import PluginRegistry

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ToolScope:
    skills: frozenset[str]
    contexts: frozenset[str]
    tools: frozenset[str]
    collections: frozenset[str]


@dataclass
class RequestBudget:
    limit: int
    used: int = 0
    deadline: float | None = None

    def consume(self) -> None:
        if self.deadline is not None and time.monotonic() >= self.deadline:
            raise SourceError("Request-wide research deadline exceeded.")
        if self.used >= self.limit:
            raise SourceError("Request-wide tool-call budget exhausted; disclose incomplete work.")
        self.used += 1


class ResearchTools:
    def __init__(
        self,
        plugin: PluginRegistry,
        documents: Documents,
        analytics: Analytics,
        principal: Principal,
        as_of: date,
        max_calls: int,
        financials: FixtureFinancials | None = None,
    ) -> None:
        self.plugin = plugin
        self.documents = documents
        self.analytics = analytics
        self.principal = principal
        self.as_of = as_of
        self.max_calls = max_calls
        self.financials = financials
        self.calls = 0
        self.records: list[dict[str, object]] = []
        self.evidence: dict[str, dict[str, object]] = {}
        self.readable_report_ids: set[str] = set()
        self.report_lists: list[list[str]] = []
        self.source_failures: list[str] = []
        self.financial_results: dict[str, FinancialComparison] = {}
        self.scope: ToolScope | None = None
        self.namespace = ""
        self.budget: RequestBudget | None = None
        self.parallel_handler: (
            Callable[[ParallelResearchInput], Awaitable[dict[str, object]]] | None
        ) = None
        self.parallel_profiles: list[dict[str, object]] = []
        self.delegated = False
        self.research_gaps: list[str] = []
        self.worker_records: list[dict[str, object]] = []

    def begin_turn(self) -> None:
        self.calls = 0
        self.source_failures = []
        self.research_gaps = []
        self.delegated = False

    def catalog(self) -> dict[str, object]:
        if self.scope is None:
            return self.plugin.catalog()
        plugins = []
        for plugin in self.plugin.plugins:
            skills = [
                skill.model_dump() for skill in plugin.skills.values()
                if skill.id in self.scope.skills
            ]
            if skills:
                manifest = plugin.manifest.model_dump(exclude={"context", "skills"})
                manifest["skills"] = skills
                plugins.append({
                    "plugin": manifest,
                    "contexts": [
                        context.model_dump() for context in plugin.contexts.values()
                        if context.id in self.scope.contexts
                    ],
                })
        return {"plugins": plugins}

    def fork(self, scope: ToolScope, namespace: str, max_calls: int) -> "ResearchTools":
        if not scope.collections.issubset(self.principal.collections):
            raise AppError("Worker collections exceed the principal's grants.")
        principal = self.principal.model_copy(update={"collections": sorted(scope.collections)})
        worker = ResearchTools(
            self.plugin, self.documents.scoped(principal), self.analytics.scoped(principal),
            principal, self.as_of, max_calls,
            FixtureFinancials(
                self.financials.fixture, principal, self.as_of, fail=self.financials.fail
            ) if self.financials is not None else None,
        )
        worker.scope = scope
        worker.namespace = namespace
        worker.budget = self.budget
        return worker

    def all_records(self) -> list[dict[str, object]]:
        records = list(self.records)
        for worker in self.worker_records:
            worker_records = worker.get("tool_records")
            if isinstance(worker_records, list):
                records.extend(record for record in worker_records if isinstance(record, dict))
        return records

    def _documents(self, documents: list[Document]) -> dict[str, object]:
        if self.scope is not None and any(
            document.collection not in self.scope.collections for document in documents
        ):
            raise AppError("Retrieved documents are outside this worker's approved collections.")
        evidence = []
        for document in documents:
            item = document.model_dump(mode="json", exclude={"allowed_groups"})
            item["evidence_id"] = f"doc:{self.namespace}{document.id}"
            self.evidence[str(item["evidence_id"])] = item
            self.readable_report_ids.add(document.id)
            evidence.append(item)
        return {
            "status": "ok" if evidence else "no_data",
            "as_of": self.as_of.isoformat(),
            "documents": evidence,
            "limitations": [] if evidence else ["No matching authorized documents were retrieved."],
        }

    async def execute(self, name: str, arguments: object) -> dict[str, object]:
        started = time.monotonic()
        self.calls += 1
        try:
            if self.budget is not None:
                self.budget.consume()
            if self.scope is not None and name not in self.scope.tools:
                raise AppError("Tool is outside this worker's approved scope.")
            if self.calls > self.max_calls:
                raise AppError("Tool-call limit reached. Answer with current evidence and gaps.")
            if name == "load_skill":
                skill = LoadSkillInput.model_validate(arguments)
                if self.scope is not None and skill.skill_id not in self.scope.skills:
                    raise AppError("Skill is outside this worker's approved scope.")
                owner = self.plugin.skill_owners.get(skill.skill_id)
                if owner is None:
                    raise AppError("Unknown skill. Use a skill ID from the plugin catalog.")
                result: dict[str, object] = {
                    "status": "ok",
                    "skill_id": skill.skill_id,
                    "instructions": self.plugin.load_skill(skill.skill_id),
                    "plugin_id": owner.manifest.id,
                }
            elif name == "read_context":
                read = ReadReportInput.model_validate(arguments)
                self._check_context(read.context_id)
                context = self.plugin.contexts.get(read.context_id)
                if context is None:
                    raise AppError("Unknown context ID.")
                if context.kind == "document" and read.report_document_id in {
                    None,
                    context.document_id,
                }:
                    if context.document_id is None:
                        raise AppError("Document binding is incomplete.")
                    result = self._documents(await self.documents.read(context.document_id))
                elif context.kind == "search" and read.report_document_id:
                    if read.report_document_id not in self.readable_report_ids:
                        raise AppError(
                            "First retrieve this report through the authorized catalog/search."
                        )
                    result = self._documents(await self.documents.read(read.report_document_id))
                else:
                    raise AppError("Use the appropriate context tool and document ID.")
            elif name == "search_context":
                search = SearchInput.model_validate(arguments)
                self._check_context(search.context_id)
                if search.context_id not in self.plugin.contexts:
                    raise AppError("Search context is not declared by this plugin.")
                result = self._documents(await self.documents.search(search))
            elif name == "query_reports":
                query = ReportsInput.model_validate(arguments)
                self._check_context(query.context_id)
                if query.context_id not in self.plugin.contexts:
                    raise AppError("Catalog context is not declared by this plugin.")
                rows, query_text = await self.analytics.query(query)
                if any(
                    not visible_report(row, self.principal, self.as_of)
                    or (self.scope is not None and row.collection not in self.scope.collections)
                    or row.subject.casefold() != query.subject.casefold()
                    for row in rows
                ):
                    raise AppError("Catalog returned rows outside the authorized requested scope.")
                if rows != sorted(
                    rows, key=lambda row: (-row.published_at.toordinal(), row.report_id)
                ):
                    raise AppError("Catalog returned incorrectly ordered rows.")
                if len(rows) > query.limit or len({row.report_id for row in rows}) != len(rows):
                    raise AppError("Catalog returned too many or duplicate reports.")
                evidence_id = f"query:{self.namespace}{uuid4().hex}"
                result = {
                    "status": "ok" if rows else "no_data",
                    "evidence_id": evidence_id,
                    "as_of": self.as_of.isoformat(),
                    "subject": query.subject,
                    "requested_limit": query.limit,
                    "query": query_text,
                    "reports": [
                        row.model_dump(mode="json", exclude={"access_group", "collection"})
                        for row in rows
                    ],
                    "limitations": (
                        [f"Only {len(rows)} matching authorized reports; requested {query.limit}."]
                        if len(rows) < query.limit
                        else []
                    ),
                }
                self.evidence[evidence_id] = result
                self.report_lists.append([row.report_id for row in rows])
                self.readable_report_ids.update(row.document_id for row in rows)
            elif name == "query_financials":
                financial = FinancialsInput.model_validate(arguments)
                self._check_context(financial.context_id)
                context = self.plugin.contexts.get(financial.context_id)
                if context is None or context.binding != "company-financials":
                    raise AppError("Financial context is not declared by a loaded plugin.")
                if self.financials is None:
                    raise SourceError(
                        "Company financials are fixture-only; "
                        "no live financial adapter is configured."
                    )
                comparison, limitations = await self.financials.query(financial)
                evidence_id = f"query:{self.namespace}{uuid4().hex}"
                result = {
                    "status": "ok" if comparison else "no_data",
                    "evidence_id": evidence_id,
                    "as_of": self.as_of.isoformat(),
                    "fixture_version": self.financials.fixture.version,
                    "query": (
                        "Authorized synthetic financial rows; deterministic Decimal calculation."
                    ),
                    "comparison": comparison.model_dump() if comparison else None,
                    "limitations": limitations,
                }
                self.evidence[evidence_id] = result
                if comparison is not None:
                    self.financial_results[evidence_id] = comparison
            elif name == "run_parallel_research" and self.parallel_handler is not None:
                result = await self.parallel_handler(
                    ParallelResearchInput.model_validate(arguments)
                )
            else:
                raise AppError("Unknown tool.")
        except (
            AppError,
            ValidationError,
            httpx.HTTPError,
            AzureError,
            sqlite3.Error,
            OSError,
        ) as error:
            if isinstance(
                error, SourceError | httpx.HTTPError | AzureError | sqlite3.Error | OSError
            ):
                self.source_failures.append(name)
            message = (
                str(error)
                if isinstance(error, AppError)
                else (
                    "Invalid tool arguments."
                    if isinstance(error, ValidationError)
                    else f"Source operation failed ({type(error).__name__}); "
                    "check configuration/access."
                )
            )
            logger.warning("tool=%s failed: %s", name, message)
            result = {"status": "error", "error": message}
        self.records.append(
            {
                "tool": name,
                "arguments": arguments,
                "result": result,
                "duration_ms": round((time.monotonic() - started) * 1000),
            }
        )
        logger.info("tool=%s status=%s", name, result["status"])
        return result

    def _check_context(self, context_id: str) -> None:
        if self.scope is not None and context_id not in self.scope.contexts:
            raise AppError("Context is outside this worker's approved scope.")

    def definitions(self) -> list[Tool]:
        specs: list[tuple[str, str, type[Model]]] = [
            (
                "load_skill",
                "Load a declared business skill before performing its task.",
                LoadSkillInput,
            ),
            (
                "read_context",
                "Read declared context; for reports use a document ID returned by catalog/search.",
                ReadReportInput,
            ),
            (
                "search_context",
                "Find dated document evidence for a subject. Search is not a last-N catalog query.",
                SearchInput,
            ),
            (
                "query_reports",
                "List latest authorized reports by subject, date DESC then ID ASC, maximum five.",
                ReportsInput,
            ),
        ]
        if "company-financials" in self.plugin.contexts:
            specs.append(
                (
                    "query_financials",
                    "Compare revenue, net income, and net margins for two explicit quarters. "
                    "Returns deterministic figures; fixture-only, unavailable in live mode.",
                    FinancialsInput,
                )
            )
        if self.parallel_handler is not None:
            specs.append((
                "run_parallel_research",
                "Run ONE batch of 2-3 independent research assignments concurrently. "
                "Use only advertised worker profiles; simple questions need no workers.",
                ParallelResearchInput,
            ))
        return [
            self._tool(name, description, schema) for name, description, schema in specs
            if self.scope is None or name in self.scope.tools
        ]

    def _tool(self, name: str, description: str, schema: type[Model]) -> Tool:
        async def handler(invocation: ToolInvocation) -> ToolResult:
            result = await self.execute(name, invocation.arguments)
            return ToolResult(
                text_result_for_llm=json.dumps(result, default=str),
                result_type="failure" if result["status"] == "error" else "success",
            )

        return Tool(
            name=name,
            description=description,
            parameters=schema.model_json_schema(),
            handler=handler,
            skip_permission=True,
            defer="never",
        )
