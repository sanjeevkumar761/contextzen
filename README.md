# ContextZen

## Enterprise context management for AI agents

**Curate enterprise knowledge into reusable context packages, and make the right
context available to AI agents.**

ContextZen focuses on the context agents need to understand an enterprise:
domain definitions, source descriptions, knowledge references, interpretation
guidance, and evidence standards. It organizes that context into discoverable
plugins, separate from individual agents and the underlying data sources.

**A ContextZen plugin is a curated context package, not a business process.**
Skills explain how to find, interpret, and use that context. The agent harness
still owns planning and execution; ContextZen is not a workflow or business-process
automation engine.

**Investment research is the reference use case, not the boundary of ContextZen.**
This repository implements the first Python MVP with **Microsoft Copilot SDK
2.0.7**, two curated context plugins, controlled source tools, and response evaluations.
No IQ, Microsoft Business Plugins, or workflow engine is required.

**Status: experimental MVP, not production-ready or investment advice.**
This is an independent project, not an official Microsoft product. Service access
and dependency licenses are separate from this project's [MIT license](LICENSE).

## Why a curated context layer?

Connecting an agent to documents and databases does not give it a consistent
understanding of their meaning, scope, relationships, or limitations. An agent
needs to know what a metric means, which source is appropriate, what coverage is
available, and how retrieved evidence should be interpreted.

Instead of scattering that knowledge across agent prompts, ContextZen gives
curated enterprise context an explicit, reusable home:

| Need | ContextZen's role |
| --- | --- |
| Organize enterprise context | Package domain knowledge, definitions, source references, and usage guidance as plugins |
| Discover relevant context | Expose descriptions of available knowledge and when it is useful |
| Compose the right context | Bring together selected definitions, guidance, context references, and retrieved evidence |
| Access knowledge deliberately | Resolve logical source bindings through host-owned configuration and controlled tools |
| Preserve provenance | Record retrieved evidence and validate citations, catalog order, and structured financial results |
| Improve through evaluation | Exercise the same agent with independently specified cases and a human review rubric |

This is more than retrieving relevant text: curated context explains **what
knowledge means, when it applies, where it comes from, and its limitations**.
Skills help agents use that context; Python handlers enforce access and output
contracts. Plugin instructions alone are not access controls.

## How it fits together

```text
AI agent / harness
  Copilot SDK 2.0 today; other harness integrations are a future direction
        |
        v
ContextZen: enterprise context management layer
  Discover context -> compose relevant knowledge -> retrieve supporting evidence
        |
        +-- Curated context plugins
        |     Manifest + Markdown skills + context references
        |     Investment Research | Company Financial Analysis
        |
        +-- Host-owned services
              Local registry | context resolution | source access
              Evidence ledger | execution traces | response evaluation
        |
        v
Knowledge and data
  Documents | report metadata | search indexes | analytical rows
        |
        v
Agent synthesis -> provenance/output checks -> cited answer with limitations
```

The harness owns the model/tool loop and planning. ContextZen organizes the
enterprise context that informs those decisions and provides controlled access
to supporting knowledge. It does not replace the model, harness, or source systems.

### What a curated context plugin looks like

Each plugin groups related context and guidance in a small, trusted local package:

```text
plugins/
  investment-research/
    plugin.yaml                  # Identity, version, available skills
    context.yaml                 # Knowledge descriptions and logical bindings
    skills/
      find-reports.md            # Guidance for finding and using context
      assess-situation.md
      review-company.md
```

Source endpoints, credentials, adapters, and access grants belong to the host,
not the skill text. Context references describe available knowledge; they do not
copy an entire database or document collection into the model prompt.

The same plugin can serve a single agent or several scoped research workers.
**A plugin packages context; an agent consumes it.** See
[plugin authoring](docs/plugin-authoring.md) and
[parallel research](docs/parallel-research.md).

## Vision versus the implemented MVP

The architectural goal is reusable, curated enterprise context across agents
and applications.
The current implementation is intentionally narrower:

| Area | Implemented today | Not yet implemented or established |
| --- | --- | --- |
| Agent consumers | Python CLI with Copilot SDK 2.0.7; optional coordinator/workers | Direct GitHub Copilot, LangGraph, Azure AI Agent, or other harness integrations |
| Context plugin registry | Explicit local plugin list, versions, duplicate-ID checks | Hosted registry, marketplace, approval workflows, or version lifecycle management |
| Context composition | Model-selected skills, declared context lookup, tool-retrieved evidence | General-purpose context optimizer or harness-neutral activation API |
| Curated context packages | Investment Research and Company Financial Analysis | Additional enterprise knowledge domains |
| Sources | Synthetic documents/catalog/financial rows; Azure AI Search and Wren Cloud adapter paths | Verified internal/live integrations or a live financial adapter |
| Controls and evaluation | Configured demo grants, scoped workers, provenance checks, traces, regression cases | Production identity/ACL governance, comprehensive semantic validation, or enterprise-readiness certification |

Plugin content is separate from SDK orchestration, but the running application
and some tool contracts are still specific to the reference use case. Supporting
another harness or domain requires integration work; it is not plug-and-play today.

## Reference implementation: investment research

Two plugins demonstrate the layer with three example questions:

1. **"Show me the last 5 reports published about Microsoft."**
   Find authorized catalog rows using publication-date ordering, not search relevance.
2. **"Is the Middle East war situation stabilizing?"**
   Examine dated source observations, seek counterevidence, and explain uncertainty.
3. **"Compare Microsoft's calendar 2026-Q3 versus 2026-Q2 revenue, net income,
   and net margins."** Use the second plugin and deterministic Python calculations.
   The figures and calendar quarters are synthetic, not actual Microsoft results.

**The included data is entirely synthetic.** It is neither actual Microsoft
research nor a live assessment of Middle East events. Internal documents, database
schemas, and credentials have not been supplied. They are the next integration
step, not something this demo claims to have tested.

## Quick start (PowerShell)

Clone or download this repository, open a terminal in its root directory, and run
the commands below. Python 3.11+ is required; the documented local verification
used Python 3.12 on Windows. The source checkout supplies configuration, plugins,
and fixtures; installing the application wheel alone does not supply a workspace.

```powershell
python -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -e '.[dev]'

# Keep the native SDK runtime cache isolated to this project.
$env:COPILOT_CLI_EXTRACT_DIR = Join-Path $PWD '.contextzen-runtime'
& .\.venv\Scripts\python.exe -m copilot download-runtime --in-process

& .\.venv\Scripts\python.exe -m contextzen doctor
& .\.venv\Scripts\python.exe -m contextzen demo
```

`doctor` validates local configuration; it does not test external connectivity.
`demo` demonstrates adapters without an LLM; **it is not an agent evaluation**.
Once the project-local runtime cache exists, the application selects it
automatically unless `COPILOT_CLI_EXTRACT_DIR` is already set.

### Ask the real agent

Copilot inference requires an authorized GitHub Copilot account/token supported
by the SDK. An existing Copilot login is used by default. Alternatively set
`COPILOT_GITHUB_TOKEN` securely in the process environment. Never commit tokens.
Installing the Python package does not itself grant model access.

```powershell
# Optional: choose a model available to your account.
# $env:COPILOT_MODEL = 'YOUR-AVAILABLE-MODEL'

& .\.venv\Scripts\python.exe -m contextzen --verbose ask `
  'Show me the last 5 reports published about Microsoft'

& .\.venv\Scripts\python.exe -m contextzen ask `
  'Is the Middle East war situation stabilizing based on the available reports?' --json

& .\.venv\Scripts\python.exe -m contextzen chat
```

For the second plugin:

```powershell
& .\.venv\Scripts\python.exe -m contextzen --verbose ask `
  "Compare Microsoft's revenue, net income, and net margins for calendar 2026-Q3 versus 2026-Q2"
```

Fixture mode changes **sources only**. `ask`, `chat`, and `evaluate` still execute
the real Copilot SDK agent. Model calls may consume your account's allowance.
`.env.example` is documentation; this application does not automatically load `.env`.

### Optional parallel research

Keep the default single-agent route for simple questions. Enable a coordinator
with up to three independent, scoped worker sessions for compound research:

```powershell
& .\.venv\Scripts\python.exe -m contextzen --parallel ask `
  "In parallel, show Microsoft's latest report, compare calendar 2026-Q3 versus 2026-Q2 revenue, net income, and net margins, and find company research counterevidence." --json
```

Workers reuse the existing plugins; they are not new plugins. Python controls
profiles, tool/context/source access, a shared budget, deadlines, cancellation,
and evidence validation. Worker sessions share a runtime, not an OS sandbox.
See [parallel research](docs/parallel-research.md) for the architecture and limits.
Additional sessions consume model usage; no speed or quality improvement is assumed.

## Reference implementation components

| Part | Why it exists |
| --- | --- |
| [Research context plugin](plugins/investment-research/plugin.yaml) | Packages research context and usage guidance without binding them to an SDK or endpoint |
| [Financial analysis plugin](plugins/company-financial-analysis/plugin.yaml) | Curates financial definitions, source references, and interpretation guidance |
| [Skills](plugins/investment-research/skills) | Guide the agent in finding, interpreting, and using curated context |
| [Context catalog](plugins/investment-research/context.yaml) | Explains what knowledge exists and when to use it |
| [Source configuration](config/sources.yaml) | Separates technical bindings and trusted demo grants from business instructions |
| [SDK harness adapter](src/contextzen/agent.py) | Runs the conversation and tool-calling loop; validates final provenance |
| [Controlled tools](src/contextzen/tools.py) | Apply contracts and collect an evidence ledger |
| [Source adapters](src/contextzen/adapters) | Support fixture data, direct Azure AI Search, and Wren Cloud generation |
| [Synthetic dataset](sample-data/research.yaml) | Makes expected report ordering and research judgments reproducible |
| [Response evaluations](evaluations/cases.yaml) | Exercise the same agent used in chat, not a second answer generator |

```text
Question -> Copilot SDK 2.0 harness
                 |
                 +-> load_skill
                 +-> read_context
                 +-> search_context -> fixture documents / Azure AI Search
                 +-> query_reports  -> fixture catalog / Wren + restricted SQLite
                 +-> query_financials -> synthetic financial rows + Decimal calculations
                 |
           Evidence ledger -> validated, cited response
```

## Evaluate responses

```powershell
# Offline deterministic tests: no model calls or credentials.
& .\.venv\Scripts\python.exe -m pytest -q
& .\.venv\Scripts\python.exe -m ruff check src tests
& .\.venv\Scripts\python.exe -m pyright

# Actual agent evaluations: one fresh SDK session per case.
& .\.venv\Scripts\python.exe -m contextzen evaluate
& .\.venv\Scripts\python.exe -m contextzen evaluate `
  --case microsoft-latest-five --case middle-east-situation --repeat 2
```

Results go into a unique directory under `results`. They include the answer,
checks, evidence, tool records, model, and version metadata. Tool records may
contain source content: treat them with the same confidentiality as the sources.
Console diagnostics do not print tool arguments or document text.

**Automated PASS is not a quality certification.** Use the
[review rubric](evaluations/rubric.md) to check semantic support, balance, and
freshness. See the [evaluation guide](docs/evaluation.md) for what each layer proves.
The [verification record](docs/verification.md) documents the completed checks,
observed sample answers, and unverified integration boundaries.

## Connect actual sources

The integration boundary is implemented, but no internal/live source has been
connected or verified. The current live path expects the documented demo schemas:

- Direct Azure AI Search index/query APIs, with trusted grants and field mappings.
- Wren **Cloud SQL generation**, not an assumed self-hosted OSS endpoint.
- A local, read-only SQLite report catalog for the narrow query execution proof.

For last-five report lookup, deterministic SQL is sufficient. Wren is included
as an optional architectural integration path exercised in `live` mode, not
evidence that arbitrary natural-language financial analysis is solved.
Its generated query must match an approved query shape; it cannot invent SQL scope.

Follow [source setup](docs/sources.md). Do not point the demo at confidential data
or an external Wren/model provider without your organization's approval.
Azure's current documentation may use IQ branding for Search; confirm that direct
Search APIs are within your permitted product boundary.

## Teaching and extending

1. Read [architecture and design decisions](docs/architecture.md).
   Follow the [request-to-response walkthrough](docs/request-response-walkthrough.md)
   for a detailed explanation of what happens during each user request.
2. Follow the [plugin authoring walkthrough](docs/plugin-authoring.md).
3. Configure [data sources](docs/sources.md).
4. Read [using two plugins](docs/multiple-plugins.md) for registry, routing, and financial examples.
5. Run and review [evaluations](docs/evaluation.md).
6. Explore opt-in [coordinator/worker research](docs/parallel-research.md).

For contributions, see [Contributing](CONTRIBUTING.md). Before connecting data,
read the [security and data-handling guidance](SECURITY.md).
Maintainers can follow the [GitHub publication checklist](docs/publishing.md).

The original [specification](spec.md) is preserved as design background, not a
statement that every proposed feature exists. Its sales examples and the current
investment-research demo illustrate domains the context-management layer can serve.

## Deliberate limits

- Two explicitly configured trusted local plugins, one demo principal, no multi-user auth UI.
- Company Financial Analysis is fixture-only; live mode reports it unavailable,
  never substitutes synthetic numbers for live results.
- No web browsing, live news feed, trading, portfolio allocation, or source writes
  from the agent.
- No marketplace, arbitrary plugin code, recursive worker delegation, MCP server, or workflow DSL.
- Publication dates are day-level UTC boundaries, not intraday ordering.
- The reference date is pinned in configuration for reproducibility; it is not
  proof that an index was refreshed on that date.
- Source collection access is application-managed. Production requires approved
  authentication, authoritative ACL ingestion, revocation handling, and operational review.
