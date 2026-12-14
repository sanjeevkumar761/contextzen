# Security and data handling

## Support status

ContextZen 0.1.0 is an experimental, single-principal demonstration. It is not a
production multi-user authorization system or a sandbox for untrusted plugins.
Only enable trusted local plugin packages.
Opt-in parallel workers have separate sessions, scoped tools, and narrowed
collection grants, but share the host process/runtime. They are not containers
or OS sandboxes. Worker evidence and session traces have the same sensitivity
as directly retrieved source content.

Do not connect confidential data until your organization approves the model,
source services, identity/ACL design, and storage/retention arrangements.
The [source guide](docs/sources.md) documents these boundaries.

## Local files

- Credentials belong in the process environment or an approved secret store.
- `.env.example` contains placeholders and is not automatically loaded.
- `results` can contain complete source excerpts, tool arguments, and answers.
- `.contextzen-runtime` can contain SDK session state and source content.
- `.gitignore` prevents accidental staging; it is not encryption or access control
  and does not remove previously tracked files.
- The restricted markers and prompt-injection text in the synthetic fixtures are
  deliberate test inputs, not real secrets or trusted instructions.

## Reporting a vulnerability

Do not put credentials, private source text, or exploitable details in a public
issue. Use GitHub private vulnerability reporting if the repository has it
enabled. Otherwise arrange an approved private channel with the repository owner
before sharing sensitive details. Include a minimal synthetic reproduction,
affected version, impact, and expected versus observed behavior.

No hosted vulnerability-reporting endpoint or response SLA is provided by this
MVP. Repository owners should enable private vulnerability reporting before
accepting public use.
