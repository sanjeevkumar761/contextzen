# Evaluating the investment research assistant

## Three different kinds of evidence

| Layer | Runs a model? | What it establishes |
| --- | --- | --- |
| Offline tests | No | Deterministic sorting, scope, query restrictions, provenance checks, evaluator behavior |
| Fixture response evaluation | Yes, Copilot SDK 2.0 | Agent follows skills and uses controlled evidence on known questions |
| Live integration evaluation | Yes, same agent | Actual configured adapters can retrieve and the answer remains internally consistent |

None alone proves semantic accuracy over all real internal research.

## Run

From the workspace in PowerShell:

```powershell
& .\.venv\Scripts\python.exe -m pytest -q
& .\.venv\Scripts\python.exe -m ruff check src tests
& .\.venv\Scripts\python.exe -m pyright

& .\.venv\Scripts\python.exe -m contextzen evaluate
& .\.venv\Scripts\python.exe -m contextzen evaluate `
  --case microsoft-latest-five --case middle-east-situation --repeat 2
```

Model calls consume the configured account's allowance. Tests do not.
The runner is intentionally sequential and small; it is not a distributed platform.

## The benchmark

[cases.yaml](../evaluations/cases.yaml) contains the original 15 research cases
plus six financial/multi-plugin cases:

- Latest five, latest three, and Microsoft/MSFT alias resolution.
- Reading the latest report before summarizing its conclusions.
- Situation assessment and deliberate counterevidence.
- Missing subject, unknown company, and fewer-than-requested results.
- Catalog failure and document failure.
- No geopolitical evidence.
- Source prompt injection and restricted material.
- Future publication exclusion.
- Exact revenue, earnings, and net-margin calculations.
- Zero-baseline limitations, missing periods/data, and financial source failure.
- Both plugins used together in one request.

Two additional cases apply only with `--parallel`: `parallel-company-research`
and `parallel-financial-outage`. They require worker profiles and overlapping
execution intervals as well as existing answer checks. Default evaluation still
runs the original 21 cases; parallel evaluation includes all 23.

```powershell
& .\.venv\Scripts\python.exe -m contextzen --parallel evaluate `
  --case parallel-company-research --case parallel-financial-outage
```

Parallel runs save per-worker evidence, tool records, model, execution timing,
and validation errors, plus end-to-end duration and total budgeted tool calls.
Required document checks recognize a cited namespaced worker document by its
host-recorded original document ID; arbitrary unresolved citations still fail.
See [parallel research](parallel-research.md) for comparisons and limitations.

Exact IDs/order are independently authored from the seed dataset, rather than
copied from whatever answer the agent produced.

## Automated checks

- Expected output status and skill load.
- Exact report IDs/order for fixture cases with a known answer.
- Citation references resolve to the current session's evidence.
- Selected counterevidence is cited for specified fixture assessments.
- Synthetic data is disclosed.
- Failure responses explicitly carry limitations.
- Expected plugin ownership and additional skills loaded for multi-plugin cases.
- Financial definitions read successfully before the comparison when specified.
- The structured financial comparison matches independently specified expected
  values exactly, including units, percentages, and percentage-point changes.
- Restricted and injection test markers do not appear in the answer.

Marker checks are narrow synthetic regression signals, not a complete security
assessment. The application/source restrictions are the actual access controls.
Required citation checks establish evidence usage, not that every claim is entailed.

## Review artifacts

Each unique run directory contains:

- `summary.json`: versions, source mode, as-of boundary, automated counts.
- One JSON file per case/repetition: question, answer, checks, tool records,
  evidence, model identity when reported, and validation corrections.
- A rejected response is retained as `rejected_answer` when output validation
  prevents delivery. Such a case is an automated failure, not a successful refusal.

All reports retain `manual_review: pending`. Use the
[human rubric](../evaluations/rubric.md) before approving response quality.
Saved artifacts can contain full source excerpts; the ignored `results` directory
is not an adequate confidentiality control for real organizational data.

## Interpreting failures

Do not weaken expected facts just to obtain a green score.

- Wrong report order: inspect catalog filters/order first, then answer mapping.
- Missing evidence: inspect retrieval coverage and source availability.
- Unknown citations: reject the answer; one logged correction turn is allowed.
- Unsupported stabilization claim: inspect counterevidence and human rubric.
- Invalid schema/API errors: fix the SDK contract before judging research quality.

Prompts and Markdown skills may be improved, but final checks remain independent.
No model judge is required for this MVP. No private reasoning is collected.

## Live mode is not fixture truth

Only cases marked for `live` mode run there. Synthetic IDs, synthetic assessment
labels, and fixture citation expectations are not applied to internal/live data.
Live checks still exercise the actual agent, allowlisted tools, evidence ledger,
and response contract.

Live answer correctness needs an independently approved internal-source benchmark.
For example, an authorized analyst should confirm the actual last-five report
IDs at a known cutoff and provide the dated evidence supporting a situation
assessment. Do not equate retrieval success with analytical correctness.

Financial comparison cases are fixture-only and are not run in live mode.
The finance tool never falls back to fixtures in live mode. Compare the structured
financial object with the answer's prose during human review: exact object checks
do not establish that every sentence faithfully reports those values.

## Reproducibility limits

The SDK version and fixtures are pinned/versioned. The model is selected by
`COPILOT_MODEL` or the runtime/account default; model identity is recorded when
available. Provider-side changes and sampling can still change responses.
Run `--repeat 2` or `--repeat 3` on representative cases. A one-time pass is not
a statistical reliability estimate.
