# Semgrep static analysis

Static analysis (Semgrep Community Edition) for Assignment 2, Part 2.1.
Findings are intentionally kept raw — the intentional "VULN" code must stay
unfixed so the TP/FP/FN analysis in the report can be done on real results.

## Rulesets and why

| Ruleset | Why |
| --- | --- |
| `p/python` | Core Python rules; base coverage for the app itself. |
| `p/default` | Broad default set; adds cross-language and generic rules, which is what makes the Jinja HTML templates get scanned. |
| `p/flask` | Flask-specific audit rules (e.g. `app.run` debug mode, `render_template_string`). |
| `p/sql-injection` | Tainted SQL string detection — the core vulnerability class in this app (psycopg2 query building). |
| `p/xss` | Cross-site scripting rules, including raw/`|safe` output. |
| `p/secrets` | Hardcoded credentials/tokens — relevant since the app handles DB credentials. |

All six rulesets resolve and run under Semgrep CE (verified locally with
1.189.0, 342 rules, no errors).

## Reproduce locally

From the repository root (Docker, no account or token needed):

```sh
docker run --rm -v "$PWD:/src" -w /src semgrep/semgrep:1.189.0 \
  semgrep scan \
  --config p/python \
  --config p/default \
  --config p/flask \
  --config p/sql-injection \
  --config p/xss \
  --config p/secrets \
  --metrics=off \
  --json --output semgrep-results.json \
  python/
```

Only `python/` is scanned; `readings/` is deliberately excluded. The Jinja
templates under `python/app/templates/` are included via the generic rules in
`p/default` (confirmed: `paths.scanned` in the JSON output lists them).

## Where to find the results

- **Workflow runs**: GitHub → repository → *Actions* → "Semgrep static analysis".
  Findings do **not** fail the job; real Semgrep errors (exit code >= 2) do.
- **Artifacts**: each run uploads `semgrep-results.json` and
  `semgrep-results.sarif` as the workflow artifact `semgrep-results`.
- **Code scanning**: the SARIF is also uploaded to *Security* → *Code scanning*,
  where the findings are browsable per commit (repo is public, so this is free).

The workflow itself lives at `.github/workflows/semgrep.yml`.
