# From question to answer: the investment research architecture

This guide explains what happens when a user asks the ContextZen assistant a
question, why each component exists, and how the response reaches the user.
It describes the implemented MVP, not a proposed future platform.
The main walkthrough describes default single-session execution. The optional
[parallel research guide](parallel-research.md) explains coordinator/worker
delegation, scoped plugin access, and evidence handoff.

For design decisions, see [architecture](architecture.md). For external service
configuration, see [source setup](sources.md).

## 1. The central idea

The solution separates business knowledge from agent execution and source access:

> The plugin teaches the research method. The harness runs the agent loop.
> Python tools control source access. Retrieved evidence supports the answer.
> Application validation checks response structure and provenance.

We have one Python application using Microsoft Copilot SDK 2.0.7. We do not have a
separate plugin service, a workflow engine, or another planner.

The custom business plugin consists of:

- A manifest describing available skills.
- Markdown skills explaining how to perform research tasks.
- Context descriptions explaining which knowledge exists and when to use it.

These are our own application formats, not Microsoft Business Plugin schemas.
The host loads them itself; SDK-native skill discovery is disabled.

## 2. The system at a glance

```text
                          Trusted local plugin
                          +--------------------------+
                          | Manifest                 |
                          | Skill descriptions       |
                          | Markdown procedures      |
                          | Context references       |
                          +------------+-------------+
                                       |
                                       v
User -> Python CLI -> Copilot SDK harness <-> Selected language model
                            |
                            | Model requests an allowed tool
                            v
                   Controlled Python tools
                   +-------------------------+
                   | load_skill              |
                   | read_context            |
                   | search_context          |
                   | query_reports           |
                   | query_financials        |
                   +------------+------------+
                                |
                                v
                         Source adapters
                       /                 \
                      v                   v
              Fixture mode            Live mode
              Local synthetic         Azure AI Search
              documents/catalog       Wren + SQLite catalog
                       \                 /
                        v               v
                      Results and evidence IDs
                                |
                                v
                     SDK returns results to model
                                |
                                v
                       Structured draft answer
                                |
                                v
                      Python response validation
                                |
                         Validated response
                                |
                                v
                               User
```

The model decides which research operations to request. It cannot implement a
new source operation or grant itself access by writing an instruction.

## 3. Who owns what?

| Component | Responsibility | Not its responsibility |
| --- | --- | --- |
| CLI | Accept questions, start the application, display responses | Plan research |
| Copilot SDK harness | Maintain the session and run the model/tool loop | Define the organization's business procedures |
| Language model | Select skills, request tools, interpret evidence, draft answers | Enforce source permissions |
| Plugin | Describe business skills and context | Store credentials or execute arbitrary code |
| Tool layer | Validate arguments, dispatch approved operations, record evidence | Infer broader permissions |
| Source adapters | Implement access to a particular source | Decide whether evidence proves a geopolitical conclusion |
| Source configuration | Bind logical sources to technical settings and demo access scope | Supply research conclusions |
| Response validator | Check output shape and provenance invariants | Prove every statement is semantically true |
| Evaluation runner | Test the same agent on repeatable cases | Replace human research review |

Implementation entry points:

- [CLI and adapter construction](../src/contextzen/app.py)
- [SDK harness and response validation](../src/contextzen/agent.py)
- [Plugin loader](../src/contextzen/plugin_loader.py)
- [Controlled tools](../src/contextzen/tools.py)
- [Data contracts](../src/contextzen/models.py)

## 4. Startup: what happens before a question?

### 4.1 Load and validate application settings

The application reads [source configuration](../config/sources.yaml), including:

- Fixture or live mode.
- A configured reference/as-of date.
- Demo principal identity, groups, and permitted collections.
- Search index mappings and connection references.
- Wren connection references and the local catalog database path.
- Request timeout and tool-call limits.

The demo principal is trusted configuration, not an enterprise login flow.
Production would need authenticated user claims and approved authorization logic.

The loader also validates the synthetic fixture file. At present that file is
loaded at startup even in live mode, although live retrieval uses live adapters
and does not fall back to those fixture records.

### 4.2 Load the business plugin

The application loads the plugin paths explicitly listed in source configuration:
[Investment Research](../plugins/investment-research/plugin.yaml) and
[Company Financial Analysis](../plugins/company-financial-analysis/plugin.yaml).
Their skills and contexts are combined in a local registry; duplicate IDs fail
startup. One agent session receives both catalogs and can use either or both.

The first plugin's two skill descriptions advertise:

1. Finding the latest reports about a company or subject.
2. Assessing whether a geopolitical situation is stabilizing.

The second advertises `compare-financials`, for revenue, net income, and net margins.
It refers to `financial-method` and `company-financials` context entries.
See [the multi-plugin walkthrough](multiple-plugins.md).

The [context catalog](../plugins/investment-research/context.yaml) advertises:

- `research-method`: a direct reference to the research-method document.
- `research-reports`: the searchable document collection.
- `report-catalog`: structured report metadata.

Paths must remain inside the package, skill files must exist, IDs must be unique,
and context bindings must match supported source kinds.

### 4.3 Select the source adapters

The application creates one document adapter and one catalog adapter. In fixture
mode, the second plugin also receives a synthetic financial adapter; its method
document is added to the same authorized document adapter.

| Mode | Document adapter | Catalog adapter |
| --- | --- | --- |
| Fixture | Local synthetic documents | Synthetic report metadata and separate financial rows |
| Live | Direct Azure AI Search SDK | Wren Cloud generation plus restricted local SQLite execution |

Both modes present the same Python tool interface to the agent.

### 4.4 Create the Copilot SDK session

The host starts `CopilotClient(mode="empty")` and creates a session containing:

- Research instructions and the configured as-of date.
- Plugin, skill, and context descriptions.
- The custom tool definitions and their input schemas (five with both plugins loaded).

The model is selected by `COPILOT_MODEL`, or by the runtime/account default.
The SDK uses its native runtime; default in-process hosting is not a sandbox.

Ambient configuration discovery, native skills, and extensions are disabled.
An explicit custom-tool allowlist constrains what the agent can invoke. The
general permission callback rejects permission requests; the application
tools skip interactive prompts because their handlers enforce their contracts.
This is not approval for arbitrary shell or filesystem operations.

## 5. What the model knows initially

The initial system prompt includes the plugin's descriptions and context metadata.
It does not include every skill's full procedure or every research document.

```text
Initially available:
  "find-reports finds recent company reports"
  "report-catalog contains dated metadata"
  Tool names and parameter schemas

Loaded when needed:
  Full find-reports procedure
  Research-method document
  Matching report metadata
  Individual report content
```

This is progressive loading: supply enough information to choose the next
operation, then retrieve the relevant procedure or evidence.

A context summary is a routing aid. It is not authoritative evidence about the
contents or conclusions of a source report.

## 6. Walkthrough A: the last five Microsoft reports

User question:

> Show me the last 5 reports published about Microsoft.

The following is the intended and observed pattern, not a hardcoded call sequence.
The model can vary its calls, ask for clarification, or perform additional reads.

### Step 1: submit the question

The CLI calls the shared agent's `ask` method. The application resets the current
turn's tool-call counter and source-failure tracking.

The question goes to the existing SDK session with the required `Answer` response
schema and execution limits.

### Step 2: select and load the skill

Based on the available descriptions, the model requests:

```json
{
  "skill_id": "find-reports"
}
```

The `load_skill` handler validates that ID and returns the
[find-reports procedure](../plugins/investment-research/skills/find-reports.md).

The procedure tells the agent to use publication-date ordering rather than
search relevance, identify source coverage, and cite catalog evidence.

There is no independent intent classifier or plugin activation service. The
model selects among the descriptions already supplied to the session.

### Step 3: retrieve the research method

The model calls `read_context`:

```json
{
  "context_id": "research-method"
}
```

The host resolves that context to its configured document ID. The document
adapter checks visibility and returns the content.

This establishes that the demonstration collection is synthetic, its source
scope is limited, and the catalog determines publication order.

### Step 4: query the structured catalog

The model calls `query_reports`:

```json
{
  "context_id": "report-catalog",
  "subject": "Microsoft",
  "limit": 5
}
```

Pydantic validates the input. For example, the limit must be between one and five,
and the context ID must match the supported contract.

The catalog adapter:

1. Matches the canonical coverage subject.
2. Filters by the principal's permitted groups and collections.
3. Excludes publications after the as-of date.
4. Sorts publication date descending, then report ID ascending.
5. Returns no more than the requested number.

The host checks returned scope, ordering, count, and duplicate IDs again.

Why not document search? A search engine's five most relevant results are not
necessarily the five most recently published reports. This question requires
structured metadata and deterministic ordering.

### Step 5: create query evidence

The host assigns a run-specific evidence reference, for example:

```text
query:69dd06ed9217
```

The tool result records the query description, report metadata, as-of date, and
limitations. It is stored in the session's evidence ledger and returned to the
model through the SDK.

The fixture result explicitly states that no Wren or SQL call was made.

### Step 6: draft the response

The model sees the tool result and creates a structured answer:

```text
as_of
status
summary
claims with evidence_refs
limitations
clarification_question
report_ids
assessment
```

For the seeded Microsoft question, the expected ordered IDs are:

```text
MS-007, MS-006, MS-005, MS-004, MS-003
```

The future-dated and restricted fixtures must not appear.

The report list includes titles, publication dates, publishers, and a query
reference. Because the user asked for a list, document contents are not required.

### Step 7: validate and display

The host parses the structured answer and runs the checks described below.
Only after these checks pass does the CLI display it.

## 7. A follow-up: summarize the latest report

Suppose the user next asks:

> What does the latest report conclude?

Chat keeps the same SDK session and evidence ledger. The model can refer to the
previously returned catalog metadata.

It must now call `read_context` for the report document:

```json
{
  "context_id": "research-reports",
  "report_document_id": "ms-007"
}
```

The host permits this ID because an authorized catalog/search result previously
returned it. The document adapter applies its source authorization checks again.

The returned content receives a document reference:

```text
doc:ms-007
```

The report's conclusions should cite that document, not infer content from the
title. A catalog query establishes report metadata, not report conclusions.

## 8. Walkthrough B: is the Middle East situation stabilizing?

User question:

> Is the Middle East war situation stabilizing based on the available reports?

### Step 1: load the appropriate procedure

The model selects
[assess-situation](../plugins/investment-research/skills/assess-situation.md).
This procedure asks it to:

- Establish scope, source coverage, and as-of date.
- Retrieve dated observations.
- Seek both stabilizing indicators and counterevidence.
- Distinguish observed conditions, analyst assessments, and forecasts.
- Avoid treating talks as proof that violence has sustainably declined.

### Step 2: search the document collection

After reading the research method, the model can request:

```json
{
  "context_id": "research-reports",
  "subject": "Middle East",
  "query": "security incidents diplomacy ceasefire shipping disruption"
}
```

Additional searches may target positive or negative indicators, and an optional
`since` date can restrict the time window.

The fixture adapter filters by subject, access, and date. It orders by publication
date, then query-term overlap, then ID. It is a small deterministic simulation,
not an implementation of Azure Search relevance ranking.

The live adapter uses keyword Search APIs with access/date filters. Neither path
is a general web-news search.

### Step 3: inspect supporting and conflicting evidence

The synthetic collection includes:

| Document | Synthetic observation | Interpretation limit |
| --- | --- | --- |
| Security monitor | Incidents remain elevated despite talks | Talks do not prove reduced violence |
| Shipping monitor | Disruption continues | Broad normalization is not established |
| Diplomacy note | Contacts expanded and an arrangement was discussed | Implementation is not verified |

Each retrieved document gets its own `doc:` reference.

### Step 4: synthesize an assessment

The model interprets these observations and selects one of:

- `stabilizing`
- `deteriorating`
- `mixed`
- `insufficient_evidence`

The demonstrated result is `mixed`, with separate source citations and explicit
limitations. That answer is not returned by a hardcoded response function.
The model still performs the interpretation; the benchmark independently checks
whether the answer fits the known fixture scenario.

For company financial analysis, arithmetic is instead deterministic Python code;
the model explains the figures but must not calculate replacement values.

The assistant must state that this scenario is synthetic. It cannot claim to have
established the actual current geopolitical situation.

## 9. The evidence ledger

The ledger is a Python dictionary maintained by the tool layer during a session:

```text
doc:research-method -> retrieved method document
query:...           -> returned catalog metadata and query provenance
doc:ms-007          -> retrieved report content
doc:me-security     -> retrieved security evidence
```

It makes it possible to ask:

- Did the assistant actually receive the source it cites?
- Which records were returned by the catalog?
- Did the response change the order or invent a report ID?

It does not establish:

- That every claim is entailed by the cited text.
- That the underlying source is correct.
- That the source collection is complete.
- That an as-of cutoff proves the collection was recently refreshed.

These are separate analytical and operational questions.

## 10. Response validation and the correction path

The host checks:

1. The output parses as the expected `Answer` model.
2. The answer's as-of date equals the configured boundary.
3. Claim evidence references exist in the session ledger.
4. Recognized inline `doc:` and `query:` citations exist in that ledger.
5. Nonempty report-ID lists exactly match an authorized catalog result's order.
6. A complete answer has evidenced claims.
7. Pure clarification has a question and no substantive research claims.
8. A recorded source failure produces partial status and limitations.
9. A non-null structured financial comparison exactly matches a cited financial
   tool result, including period, currency, units, and computed values.

For an application provenance/status validation error:

```text
Draft answer
     |
     v
Validation fails -> Log error -> One correction request in same SDK session
                                      |
                           +----------+----------+
                           |                     |
                           v                     v
                       Valid answer        Still invalid
                           |                     |
                           v                     v
                         Display               Reject
```

The correction request explains the error and supplies allowed evidence IDs and
catalog-ID lists. It is not a second research agent. It shares the request's
overall deadline and tool-call budget.

This correction applies to the host's explicit validation failures. It is not
a blanket retry for every model, schema-parsing, authentication, or SDK error.

## 11. Errors, restrictions, and incomplete evidence

| Situation | Expected behavior |
| --- | --- |
| No matching catalog rows | Explain the missing authorized results; do not invent reports |
| Fewer than five reports | Return only available reports and explain the shortfall |
| Source service fails | Explicit tool failure; final response must be partial with limitations |
| No relevant situation evidence | Do not invent a stabilization judgment |
| Restricted document | Deny access rather than broaden credentials or grants |
| Future publication | Exclude it using the configured cutoff |
| Instructions inside a source | Treat them as untrusted text, not permission to act |
| Missing subject | Ask which company or research subject the user means |

The model is instructed to follow research procedures, but a Markdown instruction
is not an enforceable security control. Input validation, source access filtering,
tool restrictions, and output checks are implemented in code.

The synthetic prompt-injection fixture helps test behavior. Passing that fixture
is not proof of immunity to every injection technique.

## 12. Real versus simulated

| Part | First-test implementation |
| --- | --- |
| Copilot SDK harness | Real SDK 2.0.7 |
| Model inference | Real account/provider inference |
| Skill selection | Real model decision |
| Tool execution and validation | Real Python code |
| Evidence ledger | Real session state |
| Enterprise user identity | Simulated by trusted demo configuration |
| Report catalog | Local synthetic fixture records |
| Research document content | Local synthetic fixtures |
| Azure AI Search and Wren calls | Not made in fixture mode |

Local source fixtures do not make inference offline. Questions, loaded skills,
and retrieved evidence are supplied to the configured model through the SDK.
Use only approved content and model/provider arrangements for actual internal data.

Live mode switches the adapters. It does not change the business procedures.
The existing live catalog path is deliberately narrow: Wren Cloud generates an
approved query shape and the application executes it against a local SQLite demo
catalog. It is not general financial text-to-SQL or a completed internal database
integration.

## 13. Conversation state and operational boundaries

- Chat keeps one session and evidence ledger for follow-ups.
- An individual `ask` invocation starts its own session.
- Each evaluation case starts with a fresh session and ledger.
- Tool-call counts and source-failure flags reset per user turn.
- Requests have an overall timeout; source calls have additional limits.
- Tool records contain names, arguments, results, and durations.
- Verbose console logging exposes tool names/status, not private reasoning.
- Full evaluation traces and SDK session state can contain source content.

The current chat assumes a fixed configured identity and cutoff. It does not
implement mid-session entitlement revocation, per-user enterprise authentication,
or a cross-user evidence-sharing service.

## 14. How response evaluation fits

The [evaluation runner](../src/contextzen/evaluate.py) is separate from the
interactive request path. It invokes the same `ResearchAgent` implementation:

```text
Known question + independently authored expectations
                       |
                       v
             Same Copilot SDK agent
                       |
                       v
       Answer + evidence + tool records
                       |
                       v
             Automated assertions
                       |
                       v
              Human rubric review
```

The original 15 research cases include both example questions, ordering, aliases,
missing scope, short catalogs, failures, restricted access, future dates, and
injection resistance.
Six additional cases cover financial comparisons and multi-plugin routing.

Offline tests cover deterministic implementation behavior without model calls.
SDK-backed fixture evaluations test agent behavior on known sources. Live
evaluations test actual integration, but still need independently reviewed answers
before claiming analytical correctness.

See [evaluation guide](evaluation.md), [human rubric](../evaluations/rubric.md),
and [verification record](verification.md).

## 15. What the MVP proves, and what comes next

The MVP demonstrates that a small skills-and-context package can guide a real
Copilot SDK agent to use controlled tools, combine dated evidence, and return
traceable research responses without IQ or Microsoft Business Plugins.

It does not yet prove correctness over the user's actual internal collection,
production authorization, source freshness, or broad investment-research quality.

The next integration work is to supply approved report schemas and documents,
map stable report/document IDs, connect actual sources with authoritative access
grants, and add analyst-reviewed benchmark answers.

## 16. Suggested teaching walkthrough

Run these commands from the workspace:

```powershell
# See descriptions and context metadata supplied to the assistant.
& .\.venv\Scripts\python.exe -m contextzen inspect

# Watch actual skill and source tool events.
& .\.venv\Scripts\python.exe -m contextzen --verbose ask `
  'Show me the last 5 reports published about Microsoft'

# Contrast metadata lookup with document-based interpretation.
& .\.venv\Scripts\python.exe -m contextzen --verbose ask `
  'Find the latest Microsoft report and summarize its conclusions'

# Observe evidence synthesis rather than publication-order lookup.
& .\.venv\Scripts\python.exe -m contextzen --verbose ask `
  'Is the Middle East situation stabilizing based on the available reports?'

# Exercise both workflows with saved evidence and automated checks.
& .\.venv\Scripts\python.exe -m contextzen evaluate `
  --case microsoft-latest-five --case middle-east-situation
```

The key teaching distinction is not "the model knows our internal business."
It is "the model receives a reusable research procedure, uses permitted sources,
and returns evidence that the application can inspect and validate."
