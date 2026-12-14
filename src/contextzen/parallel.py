"""Bounded host-owned delegation; workers reuse plugins, not each other's state."""

import asyncio
import json
import logging
import time
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from copilot import CopilotClient, JsonRpcError
from pydantic import ValidationError

from contextzen.agent import ResearchAgent, validate_answer
from contextzen.models import AppError, ParallelResearchInput, ResearchTask, Settings
from contextzen.tools import ResearchTools, ToolScope

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class WorkerProfile:
    scope: ToolScope
    instructions: str


RESEARCH_CONTEXTS = frozenset({"research-method", "research-reports", "report-catalog"})
RESEARCH_TOOLS = frozenset({"load_skill", "read_context", "search_context", "query_reports"})
PROFILES = {
    "research": WorkerProfile(
        ToolScope(
            frozenset({"find-reports", "assess-situation", "review-company"}),
            RESEARCH_CONTEXTS, RESEARCH_TOOLS, frozenset({"investment-research"}),
        ),
        "Investigate the assigned question using appropriate research skills. "
        "Read document contents before summarizing conclusions.",
    ),
    "financials": WorkerProfile(
        ToolScope(
            frozenset({"compare-financials"}),
            frozenset({"financial-method", "company-financials"}),
            frozenset({"load_skill", "read_context", "query_financials"}),
            frozenset({"company-financials"}),
        ),
        "Use compare-financials and deterministic tool figures. Do not fetch research reports.",
    ),
    "counterevidence": WorkerProfile(
        ToolScope(
            frozenset({"review-company", "assess-situation"}),
            frozenset({"research-method", "research-reports"}),
            frozenset({"load_skill", "read_context", "search_context"}),
            frozenset({"investment-research"}),
        ),
        "Seek evidence challenging the premise, not confirmation. "
        "Use review-company for company research or assess-situation for geopolitics. "
        "Report balanced uncertainty; do not invent negative evidence.",
    ),
}


class ParallelResearch:
    def __init__(
        self, settings: Settings, tools: ResearchTools, root: Path, client: CopilotClient,
    ) -> None:
        self.settings = settings
        self.tools = tools
        self.root = root
        self.client = client
        self.profiles = {
            name: profile for name, profile in PROFILES.items()
            if profile.scope.skills.issubset(tools.plugin.skill_owners)
            and profile.scope.contexts.issubset(tools.plugin.contexts)
            and profile.scope.collections.issubset(tools.principal.collections)
        }
        self.active: set[asyncio.Task[dict[str, object]]] = set()

    async def cancel(self) -> None:
        workers = list(self.active)
        for worker in workers:
            worker.cancel()
        await asyncio.gather(*workers, return_exceptions=True)

    def catalog(self) -> list[dict[str, object]]:
        return [
            {
                "profile": name, "instructions": profile.instructions,
                "skills": sorted(profile.scope.skills),
                "contexts": sorted(profile.scope.contexts),
                "tools": sorted(profile.scope.tools),
                "collections": sorted(profile.scope.collections),
            }
            for name, profile in self.profiles.items()
        ]

    async def run(self, batch: ParallelResearchInput) -> dict[str, object]:
        if self.tools.delegated:
            raise AppError("Only one parallel research batch is allowed per user turn.")
        if len(batch.tasks) > self.settings.parallel.max_workers:
            raise AppError("Batch exceeds configured worker limit.")
        if len({task.task_id for task in batch.tasks}) != len(batch.tasks):
            raise AppError("Worker task IDs must be unique within the batch.")
        if any(task.profile not in self.profiles for task in batch.tasks):
            raise AppError("Worker profile is unavailable for the configured plugins.")
        self.tools.delegated = True
        workers = [asyncio.create_task(self._run_worker(task)) for task in batch.tasks]
        self.active.update(workers)
        try:
            results = await asyncio.gather(*workers)
        finally:
            for worker in workers:
                if not worker.done():
                    worker.cancel()
            await asyncio.gather(*workers, return_exceptions=True)
            self.active.difference_update(workers)
        return {
            "status": "partial" if any(r["status"] != "complete" for r in results) else "ok",
            "workers": results,
            "limitations": list(self.tools.research_gaps),
        }

    async def _run_worker(self, task: ResearchTask) -> dict[str, object]:
        started = time.monotonic()
        profile = self.profiles[task.profile]
        tools = self.tools.fork(
            profile.scope, f"w{uuid4().hex}-",
            self.settings.parallel.worker_max_tool_calls,
        )
        assignment = (
            profile.instructions + "\nYou are a worker, not a coordinator. "
            "Do not delegate or fulfill unrelated parts of the user's question. "
            "Load the relevant allowed skill. Return the Answer schema as your findings. "
            "Unknown facts and failed work belong in limitations.\n"
            + json.dumps(task.model_dump())
        )
        agent = ResearchAgent(
            self.settings, tools, self.root, shared_client=self.client, assignment=assignment,
        )
        result: dict[str, object] = {
            "task_id": task.task_id, "profile": task.profile, "status": "failed",
        }
        try:
            async with asyncio.timeout(self.settings.parallel.worker_timeout_seconds):
                async with agent:
                    result["research_started"] = time.monotonic()
                    try:
                        answer = await agent.ask(
                            task.question + "\nDeliverable: " + task.deliverable
                        )
                    finally:
                        result["research_finished"] = time.monotonic()
                validate_answer(answer, tools)
                if self.tools.evidence.keys() & tools.evidence.keys():
                    raise AppError("Worker evidence ID collision; result was not imported.")
                self.tools.evidence.update(tools.evidence)
                self.tools.report_lists.extend(tools.report_lists)
                self.tools.readable_report_ids.update(tools.readable_report_ids)
                self.tools.financial_results.update(tools.financial_results)
                if answer.status != "complete":
                    self.tools.research_gaps.append(
                        f"Worker {task.task_id} returned {answer.status}: "
                        + "; ".join(answer.limitations or ["Assigned research is incomplete."])
                    )
                elif answer.limitations:
                    self.tools.research_gaps.append(
                        f"Worker {task.task_id} limitations: " + "; ".join(answer.limitations)
                    )
                result.update({
                    "status": answer.status,
                    "findings": answer.model_dump(mode="json"),
                    "evidence": tools.evidence,
                })
        except (
            AppError, JsonRpcError, ValidationError, RuntimeError, OSError, ValueError,
            TimeoutError,
        ) as error:
            message = (
                str(error) if isinstance(error, AppError)
                else f"Worker failed ({type(error).__name__}); research is incomplete."
            )
            logger.warning("worker=%s failed: %s", task.task_id, message)
            self.tools.research_gaps.append(f"Worker {task.task_id}: {message}")
            result["error"] = message
        except asyncio.CancelledError:
            result["status"] = "cancelled"
            logger.warning("worker=%s cancelled", task.task_id)
            raise
        finally:
            self.tools.worker_records.append({
                **result,
                "started": started,
                "finished": time.monotonic(),
                "duration_ms": round((time.monotonic() - started) * 1000),
                "model": agent.actual_model or agent.model,
                "tool_records": tools.records,
                "evidence": tools.evidence,
                "validation_errors": agent.validation_errors,
            })
        return result
