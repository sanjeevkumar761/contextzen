# Contributing

ContextZen is a small, experimental Python MVP, not a production research or
investment-advice service. Please keep contributions focused and explain what
behavior changes and why.

## Local checks

Follow the [README setup](README.md#quick-start-powershell), then run from the
repository root:

```powershell
& .\.venv\Scripts\python.exe -m pytest -q
& .\.venv\Scripts\python.exe -m ruff check src tests
& .\.venv\Scripts\python.exe -m pyright
& .\.venv\Scripts\python.exe -m contextzen doctor
& .\.venv\Scripts\python.exe -m contextzen demo
& .\.venv\Scripts\python.exe -m build
```

These commands require neither credentials nor model calls. The SDK native
runtime download is needed for agent use, not for these offline checks.
CI runs the offline checks on Windows with Python 3.11 and 3.12.

## Pull requests

- Describe the problem, the change, and the checks you ran.
- Add focused tests for new or corrected behavior, using synthetic data.
- Update directly affected teaching documentation.
- Keep technical credentials/endpoints in host configuration, not plugin skills.
- Preserve access filters, evidence validation, and explicit source failures.
- Never weaken evaluation expectations just to make a run pass.
- Do not commit credentials, organizational documents, runtime state, generated
  databases, or raw evaluation/session logs.

Agent evaluations are separate, opt-in checks. They use a real Copilot account
and may incur usage; they must not run automatically for untrusted pull requests.
See the [evaluation guide](docs/evaluation.md) and
[security guidance](SECURITY.md) before connecting data.

## Licensing

The project is distributed under the [MIT license](LICENSE). Only contribute
material you have the right to submit under that license. Dependencies retain
their own licenses and service terms; this project does not grant Copilot,
Azure, or Wren service access.
