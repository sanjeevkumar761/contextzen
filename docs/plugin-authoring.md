# Author a business plugin

## Three concepts

1. **Skill:** instructions describing how to perform a business task.
2. **Context:** a named source entry with a summary and when-to-use guidance.
3. **Binding:** a logical source name resolved by application configuration.

No Microsoft Business Plugin format is used.

## Start with the existing package

Open [the manifest](../plugins/investment-research/plugin.yaml). It declares the
plugin identity, version, skill IDs/descriptions/paths, and context catalog path.
The application loads the explicit `plugins` list in source configuration.
It currently includes Investment Research and Company Financial Analysis.
It is a local registry, not a marketplace. See [using two plugins](multiple-plugins.md).

The manifest path is resolved inside the package. Duplicate IDs, unknown YAML
fields, absent skill files, invalid bindings, and path traversal are rejected.

## Change a business procedure

Edit [find-reports](../plugins/investment-research/skills/find-reports.md) to adjust
how metadata is explained. Restart the CLI so the package is reloaded. You do not
need to change Python to edit instructions.

Keep:

- A precise use condition in the manifest description.
- Explicit scope/clarification instructions.
- The appropriate context/tool names.
- Evidence and uncertainty rules.
- Clear forbidden behavior.

Do not put passwords, API keys, raw access filters, or arbitrary shell commands
in a skill. Instructions are not a security boundary.

## Add a skill using existing tools

For example, add a research-summary skill:

1. Create a Markdown file inside `skills`.
2. Add its unique ID, description, and relative path to the manifest.
3. Tell it to find a report through `query_reports`, then retrieve that document
   using `read_context`.
4. Add a benchmark question and expected evidence references.
5. Run deterministic tests and selected agent evaluations.

Adding a capability that requires a NEW operation requires reviewed Python tool
code. Adding instructions does not grant access or create an integration.

## Context descriptor

The existing [context catalog](../plugins/investment-research/context.yaml) uses:

| Field | Meaning |
| --- | --- |
| `id` | Stable business-facing identifier |
| `name` | Display name |
| `summary` | What this knowledge contains |
| `when_to_use` | Routing guidance |
| `kind` | document, search, or analytics |
| `binding` | Host-resolved logical source |
| `document_id` | Required for a direct document reference |

A descriptor is not authoritative evidence. The agent retrieves the underlying
document or catalog result before citing it.

## The controlled tools

| Tool | Inputs |
| --- | --- |
| `load_skill` | `skill_id` from the plugin |
| `read_context` | `context_id`; for catalog/search reports, `report_document_id` |
| `search_context` | `context_id=research-reports`, `query`, `subject`, optional `since` |
| `query_reports` | `context_id=report-catalog`, `subject`, optional `limit` (1-5) |
| `query_financials` | `context_id=company-financials`, `company`, `period`, `comparison_period` |

The MVP intentionally supports fixed search/catalog context IDs. It is not a
generic tool schema generator. New source kinds or renamed operational context
IDs require a coordinated tool-contract change and tests.
The financial tool is exposed only when its context is loaded. It is fixture-only;
live execution returns an explicit unavailable-source error.

A report document can be read only after the authorized catalog or search returns
its ID. Source authorization is checked again on the document request.

## Teaching exercise

1. Run `contextzen inspect` to see only the descriptions available initially.
2. Run a report lookup with `--verbose` before the subcommand.
3. Observe skill load, context read, and catalog query events.
4. Ask for the latest report's conclusions: observe the additional document read.
5. Compare this with the situation-assessment skill's multi-source evidence use.
6. Run the `documents-failure` benchmark and inspect its explicit limitations.

All commands should be run using the virtual-environment Python as shown in the
[README](../README.md); the installed `contextzen` entry point is equivalent.
