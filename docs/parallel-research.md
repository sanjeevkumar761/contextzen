# Parallel research with the existing business plugins

## What changed

The default remains one agent session. With `--parallel`, that session becomes a
coordinator able to request one batch of two or three independent worker sessions.
Simple requests can still use source tools directly, without workers.

The SDK supplies session/model loops; Python supplies the delegation tool,
concurrency, profiles, source restrictions, evidence handoff, and lifecycle.
There is no second planner service, queue, workflow DSL, or plugin service.

```text
User question
      |
Coordinator SDK session
      |
run_parallel_research(tasks)
      |
Host validates batch and starts concurrent SDK sessions
      |
      +-- research worker ------> research plugin / catalog / documents
      +-- financials worker ----> finance plugin / deterministic financial tool
      +-- counterevidence worker -> research plugin / document search
      |
Host validates worker answers and imports verified source evidence
      |
Coordinator synthesizes one Answer
      |
Existing answer validation + explicit worker-gap checks
```

The implementation adapts the coordinator/worker pattern described in
[Microsoft's SDK 2.0 article](https://commandline.microsoft.com/microsoft-copilot-sdk-2-0-github/).
Unlike its sandboxed-worker example, these workers are read-only `mode="empty"`
sessions in one shared client/runtime. **Session separation is not OS sandboxing.**
Do not add untrusted code execution without a real isolation design.

## Plugins describe procedures; workers execute assignments

Plugin manifests and context schemas are unchanged. Each plugin still contains
Markdown skills and references to business context. No credentials, worker counts,
or SDK-specific orchestration are added to the plugin.

The research package now includes `review-company`, a small procedure for reading
company research, finding counterevidence, and reporting gaps. `assess-situation`
remains geopolitical; it is not silently repurposed for financial risk analysis.

Worker profiles are trusted Python policy in
[parallel.py](../src/contextzen/parallel.py), not model-generated permissions:

| Profile | Skills | Source tools | Collections |
| --- | --- | --- | --- |
| research | find-reports, assess-situation, review-company | read_context, search_context, query_reports | investment-research |
| financials | compare-financials | read_context, query_financials | company-financials |
| counterevidence | review-company, assess-situation | read_context, search_context | investment-research |

All workers also receive `load_skill`. Profiles are advertised only when their
required skills, contexts, and principal collection grants exist.

One plugin can serve multiple workers. A profile could later combine skills from
both plugins, but the initial profiles intentionally separate responsibilities.
Independent workers do not receive each other's conversation, findings, or ledger.
They receive their assignment, scoped catalog, and source tools.

## Walk through a request

> In parallel, show Microsoft's latest report, compare calendar 2026-Q3 versus
> 2026-Q2 revenue, net income, and net margins, and find research challenging a
> positive company outlook.

1. The coordinator sees the plugin catalog and host-approved worker profiles.
2. It calls `run_parallel_research` with two or three tasks. Each task contains
   `task_id`, `profile`, `question`, and `deliverable`. Arbitrary tools, credentials,
   endpoints, and runtime settings are not accepted.
3. Python validates the complete batch before starting workers: unique task IDs,
   available profiles, worker count, and one batch per user turn.
4. `asyncio` starts all workers concurrently. Each uses a separate SDK session,
   a scoped tools instance and a separate ledger. `COPILOT_MODEL`, when set,
   applies to all sessions; otherwise the runtime chooses each session's model.
   Actual reported model identities are recorded per worker.
5. Workers load the appropriate skills and resolve context through the existing
   logical binding -> host configuration -> adapter path.
6. Tool handlers enforce allowed tool names, skill IDs, and context IDs even if
   called directly. Adapters receive narrowed collection grants; original group
   grants and the publication cutoff remain in effect. Retrieved document and
   catalog collections are checked again at the tool boundary.
7. Each worker returns the existing structured `Answer` as its findings. Python
   checks its citations, catalog order, financial object, and source failures.
8. Only validated worker evidence is imported. Worker references have unique
   namespaces, and a collision rejects the import rather than overwriting data.
   The coordinator also receives validated catalog lists, financial results,
   and document-read grants.
9. The coordinator synthesizes from underlying document/query evidence.
   **Worker prose is interpretation, not a new authoritative source.**
10. Final validation rejects complete output if worker gaps require partial
    status and limitations. Exact financial-object checks remain in force.

This still does not prove that a cited source entails every sentence. Free-form
numerical statements, balance, and causal reasoning need human review.

## Limits, failures, and cancellation

[Source configuration](../config/sources.yaml) contains:

```yaml
parallel:
  enabled: false
  max_workers: 3
  max_total_tool_calls: 40
  worker_timeout_seconds: 60
  worker_max_tool_calls: 10
```

- `--parallel` enables the feature for the invocation. No flag preserves the
  configured value; the shipped configuration is disabled.
- One batch per turn, no worker-to-worker delegation, no automatic worker retry.
- The coordinator retains its existing 16-call limit. All sessions share the
  request-wide 40-call budget, including the delegation call and invalid attempts
  until the budget is exhausted. This is not a monetary/token spending cap.
- The original 120-second request deadline includes coordinator inference,
  delegation, and synthesis. Each worker has a shorter deadline.
- Model/schema errors, timeouts, source outages, or invalid citations become
  explicit failed worker results. Other workers continue independently.
- Valid partial findings can be imported, but their incomplete status and
  limitations propagate to the coordinator. Even complete workers' stated
  limitations are preserved as research gaps requiring partial synthesis.
- Timed-out/cancelled SDK waits explicitly call `session.abort`; cancellation
  drains active workers and disconnects their sessions. Workers never stop the
  shared client. The coordinator owns client shutdown in normal CLI usage.
- Cleanup/abort may take time beyond the inference deadline. Abort errors are
  logged, not presented as successful cancellation.
- Already-running synchronous Azure/SQLite operations in threads cannot be
  forcibly stopped by cancelling an await; adapter network/query limits still
  bound them. Sessions share the host process and approved underlying clients,
  not an OS security boundary.

Worker sessions are disconnected, not deleted. SDK state may persist under
`.contextzen-runtime`; apply appropriate access and retention controls.
The host cannot guarantee remote work stopped if the runtime is unreachable.

## Try it

Run from the workspace with the SDK runtime and authorized Copilot account:

```powershell
& .\.venv\Scripts\python.exe -m contextzen --parallel --verbose ask `
  "In parallel, show Microsoft's latest report, compare calendar 2026-Q3 versus 2026-Q2 revenue, net income, and net margins, and find company research counterevidence." --json

& .\.venv\Scripts\python.exe -m contextzen --parallel chat

& .\.venv\Scripts\python.exe -m contextzen --parallel evaluate `
  --case parallel-company-research --case parallel-financial-outage
```

Financial rows and all research documents remain synthetic. There is still no
live financial adapter or web/news retrieval.

## Evaluate whether parallelism helps

Existing benchmark cases can run in either single or parallel mode. Two additional
cases require parallel mode: three-worker company research and an injected
financial outage with an independent successful research assignment.

Saved evaluation records include worker profiles, separate tool traces, source
evidence, models, validation errors, execution intervals, total tool calls, and
end-to-end duration. Checks require the requested profiles and overlapping
research intervals (around each worker's agent call), not just overlapping session
startup/cleanup or eventual completion of sequential tasks.

Offline tests additionally use synchronization barriers to prove concurrent
progress, and cover direct out-of-scope calls, narrowed source grants, shared
budgets, invalid batches, cancellation/abort, failures, evidence collisions,
financial validation, and opt-in behavior.

Compare identical questions in both modes, review the [human rubric](../evaluations/rubric.md),
and measure latency, source coverage, failure behavior, and usage in your approved
provider telemetry. We do not currently collect exact token/cost totals.
More agents are not automatically faster or more accurate; the tiny fixtures
are particularly unlikely to justify a general performance claim.
