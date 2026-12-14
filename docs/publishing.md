# Preparing the GitHub publication

ContextZen is a source-checkout MVP. Publishing the repository does not deploy a
service, publish to PyPI, connect internal sources, or grant access to Copilot.
The Python wheel contains the application code; configuration, plugins, and
fixtures live in the checkout (also included in the source distribution).
Run commands from that workspace or pass `--root` with its path.

## Before the first push

1. Confirm you have permission to publish the code, original
   [design specification](../spec.md), and all documentation. The chosen
   [MIT license](../LICENSE) does not establish ownership or employer approval.
2. Confirm all sample data remains invented. The
   [research fixtures](../sample-data/research.yaml) contain intentional
   prompt-injection text and a restricted synthetic marker for evaluations.
   The dates are pinned to 2026-12-11, not dynamically current.
3. Run the commands in [Contributing](../CONTRIBUTING.md), including the package
   build. Inspect both archives before uploading them.
4. Review the exact staging list, not just `.gitignore`. Exclude `.venv`,
   `.contextzen-runtime`, `results`, credentials, generated databases, caches,
   and any real organizational material. Never use `git add -f` for these files.
5. Follow the [human evaluation rubric](../evaluations/rubric.md) before claiming
   answer quality. [Recorded checks](verification.md) are not certification.
6. Choose the GitHub owner/repository and intended visibility. Set up branch
   protection, enable secret scanning/push protection where available, and
   enable private vulnerability reporting. No repository has been created or
   pushed by the preparation work.

## Suggested initial staging

Run only after approving publication. These commands create local Git state,
not a remote repository:

```powershell
git init -b main
git add .gitignore .env.example pyproject.toml README.md LICENSE CONTRIBUTING.md SECURITY.md spec.md
git add .github config docs evaluations plugins src tests
git add sample-data/research.yaml sample-data/financials.yaml
git --no-pager diff --cached --stat
git --no-pager diff --cached --check
git --no-pager diff --cached
git status --short --untracked-files=all
```

Inspect the staged contents for credentials and material not approved for public
release before committing. Do not copy raw evaluation logs into the repository.
Create the remote and push only after this review and your own approval.

## Release description

Describe 0.1.0 as an **experimental investment-research MVP** with:

- One Copilot SDK 2.0.7 harness and two trusted local business plugins.
- Optional bounded coordinator/worker research using the same plugins, without
  worker shell access or recursive delegation.
- Synthetic research retrieval and deterministic financial comparisons.
- Offline tests and opt-in real-agent evaluations.
- Azure AI Search and Wren Cloud integration paths that have not been verified
  against actual organizational services.
- No live financial adapter, production multi-user authentication, web/news
  feed, trading, or personalized investment recommendations.

The offline GitHub Actions workflow requires no repository secrets. Its first
hosted run is still required; local success does not prove hosted CI success.
Hosted model evaluations remain manual because they require credentials,
provider availability, usage allowance, and human review.
