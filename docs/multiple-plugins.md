# Two plugins, one agent

The MVP has two separate business packages, both consumed by the same
Copilot SDK 2.0 agent by default. Opt-in [parallel research](parallel-research.md)
adds scoped worker sessions, not another plugin format or workflow engine.

```text
                         One Copilot SDK session
                         /                     \
                        v                       v
              Investment Research       Company Financial Analysis
              - find-reports            - compare-financials
              - assess-situation
              - review-company
                        \                       /
                         v                     v
                           Controlled Python tools
                           - load_skill / read_context
                           - search_context / query_reports
                           - query_financials
```

## What belongs to which plugin?

| Question | Plugin | Skill |
| --- | --- | --- |
| Last five Microsoft reports | Investment Research | find-reports |
| Middle East stabilization evidence | Investment Research | assess-situation |
| Company conclusions and counterevidence | Investment Research | review-company |
| Compare quarterly revenue, earnings, margins | Company Financial Analysis | compare-financials |
| Latest report AND quarterly financial comparison | Both | find-reports + compare-financials |

Microsoft is a subject both plugins can cover. A plugin packages a business
procedure, not just a company name.

## Local configuration, not a marketplace

[Source configuration](../config/sources.yaml) explicitly lists package paths:

```yaml
plugins:
  - plugins/investment-research
  - plugins/company-financial-analysis
financial_fixture_file: sample-data/financials.yaml
```

At startup the loader:

1. Validates each package with the existing manifest/context contracts.
2. Rejects duplicate plugin, skill, or context IDs.
3. Builds one lookup from skill ID to owning plugin.
4. Supplies each plugin's description, skill summaries, and contexts to the model.

The model selects a skill from these descriptions. The `load_skill` response now
includes `plugin_id`, making the selection observable in logs/evaluation traces.
There is no intent classifier or separate dynamic activation service.

Removing a package from the configured list removes its skills and contexts.
The finance tool is advertised only when `company-financials` is declared.
IDs remain short and globally unique in this MVP; namespacing can be introduced
later if independently authored packages need conflicting names.

The registry is not an entitlement system. Sources still enforce the configured
demo principal's access grants on each retrieval.

## The second package

[Company Financial Analysis](../plugins/company-financial-analysis/plugin.yaml)
contains one Markdown skill and two context references:

```text
company-financial-analysis
  plugin.yaml
  context.yaml
  skills/compare-financials.md

Contexts:
  financial-method  -> definitions document through operational-documents
  company-financials -> synthetic financial rows through company-financials binding
```

The plugin declares business guidance. It does not include credentials or execute
Python from its directory. A reviewed host tool implements financial arithmetic.

## An example request

> Compare Microsoft's revenue, net income, and net margins for calendar 2026-Q3
> versus 2026-Q2.

Expected execution:

1. Model selects `compare-financials`.
2. `read_context` retrieves `financial-method`.
3. `query_financials` receives the company and both explicit quarters.
4. The adapter filters by access grants and publication cutoff.
5. Python calculates the comparison with Decimal arithmetic.
6. Results receive a `query:` evidence ID.
7. The model explains results and copies the comparison into `financial_comparison`.
8. The host checks that this structured object exactly matches a cited tool result.

Synthetic example, in USD millions:

| Metric | Calendar Q2 | Calendar Q3 | Change |
| --- | --- | --- | --- |
| Revenue | 100,000.00 | 110,000.00 | +10,000.00 / +10.00% |
| Net income | 20,000.00 | 24,200.00 | +4,200.00 / +21.00% |
| Net margin | 20.00% | 22.00% | +2.00 percentage points |

**These are invented fixture figures, not actual Microsoft results or fiscal quarters.**

## Calculation rules

- Earnings means net income, not earnings per share, EBITDA, or operating income.
- Net margin = net income / revenue * 100.
- Growth = (current - comparison) / comparison * 100, only for a positive baseline.
- Zero or negative baselines produce undefined growth (`null`), not invented percentages.
- Zero revenue makes net margin undefined.
- Margin change is measured in percentage points, calculated from unrounded margins.
- Final amounts and ratios use two decimals with half-up rounding.
- Currency and units must match. Duplicate visible rows fail explicitly because
  no restatement selection policy is implemented.
- Current quarter must be later than comparison quarter.
- Missing, future-published, or unauthorized rows are not treated as zeros.

The model can explain an observed change but cannot establish its cause from
financial rows alone. That would require additional documentary evidence.

## Simulated sources and live limitations

Financial rows and the financial-method document live in
[financials.yaml](../sample-data/financials.yaml). The host reads that file in
fixture mode when the second plugin is enabled. Its definitions document is
combined with research documents behind the existing document adapter.

The finance adapter filters groups, collections, and publication dates just like
the research fixtures. The demo principal now has access to both collections.

There is no live financial adapter yet. In live mode `query_financials` returns
an explicit source-unavailable error, leading to a partial answer with limitations.
It never uses synthetic financials as a fallback for real data.

The structured `financial_comparison` field is nullable and is null for unrelated
research tasks. Exact value validation applies to that object; it is not a
semantic verifier of all figures written in free-form prose. Review those claims
using the human rubric.

## Try it

```powershell
& .\.venv\Scripts\python.exe -m contextzen inspect

& .\.venv\Scripts\python.exe -m contextzen --verbose ask `
  "Compare Microsoft's revenue, net income, and net margins for calendar 2026-Q3 versus 2026-Q2"

& .\.venv\Scripts\python.exe -m contextzen --verbose ask `
  "Show Microsoft's latest report and compare its calendar 2026-Q3 versus 2026-Q2 revenue, net income, and net margins"

& .\.venv\Scripts\python.exe -m contextzen evaluate `
  --case financial-microsoft --case financial-zero-baseline `
  --case cross-plugin-research-and-financials
```

No separate activation command is needed. The agent sees both configured packages.
The combined query demonstrates composition: report metadata still comes from
the research catalog, while financial calculations come from the second plugin.

## Evaluation

The six added cases check normal financial comparison, zero-baseline behavior,
missing periods, missing data, source failures, and use of both plugins together.
Expected numerical objects are independently specified in
[cases.yaml](../evaluations/cases.yaml), not taken from the agent's answer.

Offline tests cover duplicate IDs, configured-plugin removal, restricted/future
rows, currency/unit mismatches, negative baselines, final-only rounding, no live
fallback, altered financial outputs, and evaluator behavior.

See the [evaluation guide](evaluation.md) for the distinction between automated
checks and human approval.
