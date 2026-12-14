# Source configuration and integration boundaries

## Keep meaning separate from plumbing

```text
Plugin context -> logical binding -> host configuration -> adapter -> source
```

Business meaning lives in the plugin. Technical details live in
[source configuration](../config/sources.yaml). Implementations live in
[adapters](../src/contextzen/adapters). Identity/secrets come from the host.

The logical document binding is currently named `operational-documents`; it is
an internal identifier used for research documents, not a Microsoft product.

## Fixture mode

This is the default and needs no external data services:

- The catalog filters [seed reports](../sample-data/research.yaml).
- Documents come from the same versioned fixture.
- Access is constrained by `principal.groups` and `principal.collections`.
- Future publications are excluded.
- The reference date is pinned for reproducible evaluations.

The fixture catalog and document collection are separate source concepts.
There are more Middle East documents than catalog rows deliberately; search
documents must not be used to pad a request for the latest catalog reports.

This mode tests the real SDK's behavior when `ask/chat/evaluate` is used.
`demo` only exercises the source tools.

### Second plugin's financial source

The configured `plugins` list also enables Company Financial Analysis.
`financial_fixture_file` points to [financials.yaml](../sample-data/financials.yaml).
In fixture mode, its method document joins the document adapter and its rows feed
the deterministic financial adapter. The demo principal has explicit collection
access to `company-financials` as well as `investment-research`.

This is not another Wren dataset or Search index. No live financial adapter exists:
`query_financials` reports unavailable in live mode, without a fixture fallback.
The existing `seed` and `seed-search` commands still seed the research demo only.
See [using two plugins](multiple-plugins.md) for formulas, units, and examples.

## Live Azure AI Search

The code uses direct Search SDK APIs, not IQ knowledge bases or managed agentic
retrieval. Confirm your organization permits those direct APIs under its current
product restrictions.

Configure:

1. `AZURE_SEARCH_ENDPOINT` in the process environment.
2. Index name and field mappings in source configuration.
3. Trusted principal groups/collections in the demo configuration.
4. A reviewed `reference_date` representing the intended query cutoff.

`DefaultAzureCredential` supplies the application identity. Assign a query role
such as Search Index Data Reader for normal retrieval. An application credential
is NOT the end user's document authorization.

### Required index fields

| Logical field | Azure type | Requirements |
| --- | --- | --- |
| id | Edm.String | key, filterable, sortable |
| title | Edm.String | searchable |
| content | Edm.String | searchable |
| source_url | Edm.String | retrievable |
| allowed_groups | Collection(Edm.String) | filterable; may be nonretrievable |
| collection | Edm.String | filterable |
| subject | Edm.String | filterable; canonical case, e.g. Microsoft / Middle East |
| published_at | Edm.DateTimeOffset | filterable, sortable |

Each document query applies a trusted group filter, collection filter, and
publication cutoff. Reading by ID uses a filtered query, not an unrestricted
document-get endpoint. Field names are validated; filter string values are escaped.
Group grants must come from an authoritative access-control process, not document
text or model-produced metadata.

Search is keyword-based and ordered by publication date for this MVP. It is not
hybrid/vector retrieval. A narrow query can miss counterevidence; evaluation and
skill guidance seek both positive and negative indicators.

### Optional synthetic index setup

This command intentionally creates/writes a NEW demo index; it is not an agent
tool. It refuses to overwrite an existing index. It needs administrative index
and data-write roles, unlike normal read-only retrieval. It may incur Azure cost.
No Azure provisioning command was executed as part of local verification.

```powershell
$env:AZURE_SEARCH_ENDPOINT = 'https://YOUR-SERVICE.search.windows.net'
& .\.venv\Scripts\python.exe -m contextzen seed-search
```

It uploads only the synthetic fixtures, including explicit test ACLs. Indexing
visibility can lag upload completion; verify queries before the live benchmark.

## Wren and the report database

The verified public integration contract is Wren Cloud's SQL-generation endpoint:

```text
POST https://cloud.getwren.ai/api/v1/generate_sql
Authorization: Bearer <secret>
JSON: { "projectId": <integer>, "question": <string> }
Response: { "sql": "...", ... }
```

Reference: <https://docs.getwren.ai/cp/guide/api-access/quick-start>.

This endpoint GENERATES SQL. Our code executes an accepted query locally; it does
not assume that Wren's own validation is an authorization boundary.
Self-hosted Wren OSS has different interfaces and is **not implemented** here.
Do not substitute an unverified endpoint and expect compatibility.

### Deliberately narrow MVP query

The two research questions do not require open-ended financial text-to-SQL.
For catalog lookup the host constructs an approved query containing:

- Exact eight-column projection over `approved_reports`.
- Subject, date, collection, and access-group predicates.
- Publication date descending, report ID ascending.
- A maximum of five rows.

The Wren request supplies this required shape. Generated SQL must match its
parsed/canonical representation; quoting/formatting normalization is supported,
but arbitrary equivalent rewrites are intentionally refused.

**This is an integration/connectivity proof, not a demonstration of general
natural-language SQL generation.** For these queries Wren is not technically
necessary. The default fixture path does not call it. If the eventual internal
catalog is queried with parameterized SQL directly, keep that simpler implementation
behind the same adapter contract.

### SQLite demo execution

```powershell
& .\.venv\Scripts\python.exe -m contextzen seed
```

This creates a NEW synthetic catalog database and an `approved_reports` view.
It refuses to overwrite an existing database.

Execution uses:

- Read-only SQLite connection and `query_only`.
- Parsed approved-query matching before execution.
- SQLite authorizer denying direct table reads, writes, and function calls.
- Five-second execution deadline and result-size limit.
- Host verification of returned access scope, publication cutoff, count, duplicates,
  and ordering.

SQLite is a local demonstration, not production database row-level security.
The `approved_reports` view alone is not an access boundary; scoped predicates and
the execution gate are required. Replace it with a restricted database identity,
approved views/RLS, and a dialect-appropriate adapter for your internal database.

### Run the configured live path

Configure a Wren project modeling the documented `approved_reports` schema.
Do not send confidential metadata or source content to an unapproved provider.

```powershell
$env:WREN_API_KEY = '<set securely>'
$env:WREN_PROJECT_ID = '<positive integer>'
& .\.venv\Scripts\python.exe -m contextzen --mode live ask `
  'Show me the last 5 reports about Microsoft'
& .\.venv\Scripts\python.exe -m contextzen --mode live evaluate `
  --case microsoft-latest-five --case middle-east-situation
```

Live mode never falls back to fixtures if a source fails. Both live adapters must
be configured at startup. The Wren project and local catalog must model the same
approved schema/data scope; deployment/migration of that model is not automated.

## Connect the user's internal sources next

Before calling this a proven internal investment-research assistant, obtain:

1. Approved example questions and answer owners.
2. Report metadata schema and a stable catalog-to-document ID relationship.
3. Canonical company/subject aliases, publication timezone, coverage, and freshness.
4. Document index mappings and authoritative ACL provenance.
5. Database platform and its approved read-only access strategy.
6. Approved model and Wren hosting/data-handling arrangements.
7. Independently reviewed benchmark answers from permitted data.

No internal schemas or credentials were supplied during this build. Actual-source
correctness and production authorization remain unverified.
