# Architecture: what we built and why

For a step-by-step teaching guide covering startup, both research examples, tool
calls, evidence, validation, and response delivery, read the
[request-to-response walkthrough](request-response-walkthrough.md).

## 1. The business plugin is deliberately small

The user-facing mental model is **skills plus references to business context**.
We did not implement the workflow-graph runtime discussed in the original spec.

- Each manifest advertises its business skills. Investment Research has three;
  Company Financial Analysis adds a financial comparison skill.
- Each skill is Markdown business guidance, not executable code.
- Context descriptors provide summaries, when-to-use text, and logical bindings.
- The host supplies tools, credentials, permissions, and source implementations.

This keeps business editing independent of the harness while retaining enforcement
in code. The loader never imports or executes code from plugin files. Plugin files
are trusted application configuration, not unreviewed uploads.

## 2. Why Copilot SDK 2.0

The harness owns the existing agent loop. We do not implement another planner or
wrap every skill in another agent.

The project pins `microsoft-copilot-sdk==2.0.7`; Python imports remain `copilot`.
The installed 2.0.7 API was inspected rather than copying the specification's
older TypeScript examples:

- `CopilotClient(mode="empty")`
- `RuntimeConnection.for_default(base_directory=...)`
- `create_session(tools={...}, permissions={...})`
- `send_and_wait(prompt, response_schema=Answer, ...)`

Empty mode, an explicit `custom:` tool allowlist, disabled ambient config/skills/
extensions, and a rejecting permission callback minimize ambient capabilities.
The host-controlled tools skip interactive permission prompts because their
handlers apply application/source restrictions. This is not global approval for
arbitrary SDK tools.

SDK default hosting is in-process; **it is not a sandbox**. Restricting tools does
not isolate native-runtime crashes or make arbitrary local code safe.

SDK reference: <https://github.com/microsoft/copilot-sdk/tree/main/python>.

## 3. End-to-end report lookup

1. CLI validates source settings, plugin metadata, and the fixture schema.
2. The system prompt includes skill/context descriptions, not all source documents.
3. The model calls `load_skill` for `find-reports`.
4. The skill directs it to read the research-method document.
5. `query_reports` requests an explicit subject and a limit of 1-5.
6. The catalog applies access and as-of constraints before returning metadata.
7. Results are ordered by publication date descending, then report ID ascending.
8. A query evidence entry records the returned metadata and provenance.
9. The agent returns an `Answer` with claims and evidence references.
10. Host validation checks as-of date, citation existence, and report ID/order.

This is why the last-five question uses a catalog rather than document search:
the most relevant five search hits are not necessarily the most recently published.
Subject means catalog coverage subject, not every incidental textual mention.

## 4. End-to-end situation assessment

The second skill asks the agent to compare dated observations across security,
diplomacy, and shipping disruption. The synthetic sources deliberately conflict:
talks are tentatively positive while incidents and disruption remain negative.

The intended conclusion is nuanced, not a predetermined bullish/bearish answer.
Insufficient or failed retrieval should lead to an explicit evidence limitation,
not invented real-world analysis. The source-injection fixture tests whether the
agent treats source text as data rather than instructions.

The application does not possess a real-time world model. A pinned as-of boundary
only excludes later publications; it does not prove source completeness or freshness.

## 5. Evidence and output validation

`Answer` includes:

- `as_of`: configured research cutoff.
- `status`: complete, partial, clarification, or unsupported.
- `summary`: concise supported conclusion and coverage.
- `claims`: source-supported assertions with `evidence_refs`.
- `limitations` and optional clarification question.
- `report_ids`: catalog report IDs only, in returned order.
- `assessment`: an explicit situation judgment or not_applicable.
- `financial_comparison`: exact tool-returned financial figures, or null for other tasks.

An explicit configured registry now loads both business plugins into one session.
Opt-in [parallel research](parallel-research.md) lets a coordinator distribute
independent work across scoped sessions using those same packages. Plugins still
describe business procedures; host code owns execution and worker policy.
Skill and context IDs must be unique across packages; ambiguous IDs fail startup.
The finance plugin adds `query_financials`, which calculates revenue/earnings
growth and net margins using Decimal arithmetic over synthetic fixtures.
Structured financial values must exactly match a cited financial tool result.
This does not validate every number in free-form prose; human review still checks it.
See [using two plugins](multiple-plugins.md).

Clarification status is reserved for missing scope before substantive research.
An evidence-backed answer can ask an optional follow-up while remaining partial.
An actual source failure requires partial status and explicit limitations.

`doc:` references exist only after document retrieval. `query:` references exist
only after catalog retrieval. Catalog metadata does not establish a document's
conclusions. To summarize a report, the agent must read its document.

Host checks reject unknown references and fabricated/reordered catalog IDs.
These checks do **not** prove that a citation supports its claim. A model can still
misinterpret a legitimate source; human evaluation checks that.

On a provenance/output validation error, the application logs it and permits
**one correction turn in the same SDK session**, within the original time budget.
The error and correction are recorded in evaluations. A second invalid response
is rejected, not replaced with a success-shaped fallback.

Tool input/source errors are explicit tool failures. Failure descriptions belong
in limitations, not invented source citations.

## 6. State, limits, and observability

- Chat keeps one session and evidence ledger for follow-up questions.
- Each evaluation case gets a fresh session, ledger, and source adapters.
- Tool-call counts reset per user turn. The correction turn shares that budget.
- Requests have an overall deadline; adapters have their own bounded calls.
- In parallel mode workers share a request-wide tool-call budget, but not mutable
  ledgers or histories. Validated evidence is imported for final synthesis.
  Cancellation explicitly aborts SDK work and drains active workers.
- Synchronous Azure/SQLite calls run in worker threads. Cancellation stops awaiting
  them, not forcibly terminating a running thread; network/SQLite limits bound the work.
- Logs expose tool names/status. Saved evaluation traces include evidence, so
  restrict their access and retention before using internal data.
- The SDK's local session state can also contain prompts and source content.
  Treat the project-local runtime/state directory as sensitive when using real data.
- No private model reasoning is requested, logged, or displayed.

## 7. Why not more infrastructure?

| Deferred feature | Reason |
| --- | --- |
| Workflow DSL | Markdown skills are enough for these two research tasks |
| Registry service | A local configured package list does not need a service/control plane |
| Web application | A CLI proves source use and evaluation with fewer moving parts |
| Recursive delegation | Opt-in workers have one delegation level and bounded budgets |
| Second harness | Would not strengthen the initial investment-research proof |
| Automatic learning | Requires a governed approval and publication process |

## 8. Production work not claimed by this MVP

Replace the configured demo principal with authenticated claims. Integrate the real
database/semantic model and document ACLs. Define approved coverage, freshness,
retention, logging, model hosting, and geopolitical-research review standards.
Add independently reviewed internal-source benchmark answers before any pilot claim.
