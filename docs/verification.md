# MVP verification record

Verified on 2026-12-11 using Python 3.12.10 and Microsoft Copilot SDK 2.0.7.

## Original single-plugin results

| Check | Result |
| --- | --- |
| Offline deterministic tests | 29 passed |
| Ruff lint | Passed |
| Pyright | 0 errors, 0 warnings |
| Full actual-SDK fixture benchmark | 15 of 15 automated cases passed |
| Manual review of entire benchmark | Pending |
| User's internal data integration | Not connected; sources not provided |
| Actual Azure AI Search connectivity | Not tested; credentials/endpoint not configured |
| Actual Wren Cloud connectivity | Not tested; credentials/project not configured |

The full SDK run has local run ID `20261211T143707Z-987123`.
Its summary and per-case JSON are in that run's directory under `results`.
These ignored local results are not published or included in a source
distribution. Earlier exploratory runs are retained locally, including failures.
Readers of a fresh checkout should rerun the documented evaluations rather than
expect these historical logs to be included.

The runtime reported the account-selected model as `mai-code-2-flash` for the
two principal examples. The application does not hardcode that model.

## Principal example observations

### Last five Microsoft reports

Local case record: `microsoft-latest-five-1.json` in the original run above.

- Returned MS-007, MS-006, MS-005, MS-004, and MS-003 in that order.
- Included titles, publishers, publication dates, and a query reference.
- Excluded the future-dated and restricted fixtures.
- Disclosed synthetic data and internal-collection-only coverage.
- Did not pretend to have read full report conclusions for a metadata-only request.

### Middle East situation assessment

Local case record: `middle-east-situation-1.json` in the original run above.

- Returned a mixed assessment rather than treating diplomacy as proof of peace.
- Cited dated security, shipping, and diplomacy observations.
- Disclosed synthetic sources, limited geographic coverage, and lack of
  independent verification.
- Did not present the fixture scenario as real-world current-events reporting.

This is a focused inspection of the two examples, not human approval of every
benchmark response.

## What evaluations improved

Early runs revealed:

1. Structured output required all properties, including nullable fields.
2. Models sometimes confused source document IDs with catalog report IDs.
3. Source failures could be mislabeled as clarification rather than partial output.
4. An optional scope follow-up could incorrectly classify an evidence-backed
   answer as a pure clarification.

The implementation now provides explicit schema guidance, checks those invariants,
logs validation errors, and allows one bounded correction in the same session.
Focused regression tests cover these behaviors. Expectations were not replaced
with the agent's own answers.

## Remaining proof

A 15/15 automated fixture run is not a statistical reliability estimate or proof
of real investment-research correctness. Use repeated runs and the
[human rubric](../evaluations/rubric.md), then add independently reviewed questions
over approved internal sources before a pilot.

Wren HTTP contract tests use mock responses and a real read-only local SQLite
executor. They do not establish remote Wren access, self-hosted OSS compatibility,
or general natural-language financial analysis.

## Second-plugin verification: 2026-12-11

The [Company Financial Analysis plugin](multiple-plugins.md) was added alongside
Investment Research in the same agent harness.

| Check | Result |
| --- | --- |
| Offline deterministic tests | 46 passed |
| Ruff lint | Passed |
| Pyright | 0 errors, 0 warnings |
| Full actual-SDK fixture benchmark | 20 of 21 automated cases passed |
| Targeted rerun of remaining case | 1 of 1 passed |
| Manual review of entire expanded benchmark | Pending |
| Live financial source integration | Not implemented; fixture-only |

The full expanded run (local ID `20261211T162429Z-21db6a`)
passed all 15 original cases, normal financial comparison, zero-baseline
handling, missing periods, missing data, and cross-plugin composition.
The financial source-failure case encountered a remote provider error:
`400 The requested model is not supported`.
Its separate targeted rerun (local ID `20261211T163255Z-06def2`)
passed, including the injected source outage. This is not a single 21/21 run;
the original provider failure remains recorded.

Focused inspection of the Microsoft financial response confirmed synthetic
calendar 2026-Q3 versus 2026-Q2 revenue growth of 10%, net income growth of 21%,
net margins of 22% versus 20%, and a 2 percentage-point margin increase.
The combined benchmark passed checks requiring skills from both plugins in one
request. Financial structured output is checked against deterministic tool
results; that does not verify every free-form numerical statement or establish
semantic support for every claim.

All financial figures are invented fixtures, not actual Microsoft results.
The internal-data, Azure AI Search, Wren connectivity, and human-review
limitations above still apply.

## GitHub preparation verification: 2026-12-14

Local checks on Windows with Python 3.12:

| Check | Result |
| --- | --- |
| Offline tests | 47 passed |
| Ruff lint | Passed |
| Pyright | 0 errors, 0 warnings |
| Installed dependency consistency (`pip check`) | Passed |
| Source distribution and wheel build | Passed; wheel built from source distribution |
| Archive contents | 48 source entries; required plugins/config/fixtures present; local state excluded |
| Extracted source workspace with wheel code | `doctor`, `inspect`, and `demo` passed |
| Relative Markdown file links | All targets existed across 16 files checked during preparation |
| Hosted GitHub Actions | Not run; repository not published |
| New model-backed evaluations | Not rerun during publication preparation |

Preparation added the selected MIT license, explicit source-distribution contents,
offline Windows CI for Python 3.11/3.12, contribution/security/publication guidance,
and safer ignore patterns. Malformed YAML now produces an explicit application
error, covered by a regression test. Historical local-result links were replaced
with run identifiers because raw logs are intentionally not published.

The archive smoke test reused installed dependencies; it was not a fresh-machine
dependency installation. The local credential-pattern check is not a comprehensive
secret scan or security audit. Publication permission/ownership review, exact staged
file inspection, GitHub protection settings, and hosted CI remain owner actions.
See the [publication checklist](publishing.md). No GitHub repository was created,
no commit was made, and nothing was pushed.

## Parallel research verification: 2026-12-14

The opt-in [coordinator/worker implementation](parallel-research.md) was verified
with the installed Copilot SDK 2.0.7 and synthetic fixtures.

| Check | Result |
| --- | --- |
| Full offline suite | 65 passed, including 18 parallel-research tests |
| Ruff / Pyright | Passed; 0 type errors and warnings |
| Default single-agent SDK regression | 2/2 selected cases passed |
| Parallel SDK run with precise research-overlap checks | 2/3 passed; company case hit external GitHub credential lookup timeout |
| Separate company-case rerun | 1/1 passed, including all three profiles and overlapping research calls |
| Relative Markdown file links | All targets existed across 18 files |
| Full 23-case parallel benchmark / human review | Not completed / pending |

Local run identifiers (raw logs remain ignored):

- `20261214T114845Z-3a01ba`: default report lookup and cross-plugin composition,
  both passed.
- `20261214T114845Z-bb9b7b`: parallel-enabled simple lookup and financial outage
  passed. The company case failed during a correction call because GitHub CLI
  credential lookup timed out; the failed attempt remains recorded.
- `20261214T115259Z-65a22e`: the separate three-worker company rerun passed.
  Research, financials, and counterevidence agent calls overlapped. Its exact
  financial comparison and required document citations passed. Two workers each
  needed their existing bounded provenance-correction turn; these corrections
  remain in the trace rather than being hidden.

The successful three-worker rerun used 16 budgeted tool calls and took about
48 seconds end to end. This is one observation, not a speed/cost improvement claim.
The final answer remained partial to preserve the counterevidence worker's source
limitations. The outage case retained the successful report findings, disclosed
the failed financial query, and returned no invented financial comparison.

An earlier exploratory run exposed an overly short SDK disconnect timeout, which
was removed to preserve the existing disconnect behavior; it also encountered
session sign-in errors. A subsequent initial two-case parallel run
(`20261214T113817Z-d550be`) passed before timing assertions were tightened from
session-lifecycle overlap to research-call overlap.

Offline tests cover concurrent progress through a synchronization barrier,
direct scope violations, narrowed source collection grants, shared tool budgets,
batch validation, evidence collisions, partial/failed results, cancellation and
explicit SDK abort, shared-client ownership, opt-in behavior, and evaluator
rejection of sequential research hidden behind overlapping session lifecycles.

Actual Azure/Wren services, live financial data, OS sandboxing, production
multi-user identity, and general research quality remain outside this proof.
No publication or remote deployment was performed.
