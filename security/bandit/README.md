# Bandit static analysis

Extra static analysis tool (Bandit, the Python security linter) for
Assignment 2, Exercise 2 (additional tools for groups). Findings are kept raw:
the intentional "VULN" code must stay unfixed so the TP/FP/FN analysis in the
report can be done on real results.

## Why Bandit

| Reason | Detail |
| --- | --- |
| Made for Python | It parses each `.py` file into an AST and runs security checks on it (SQL built from strings, hardcoded passwords, Flask debug mode, ...). |
| Different approach from Semgrep and CodeQL | No data-flow analysis: it flags code patterns only. Comparing it with CodeQL (data flow) and Semgrep (pattern rules) shows what each approach catches and misses. |
| Simple and fast | No account, no build, no running app; a scan takes seconds. |

Only `python/app` is scanned. Bandit reads Python files only, so the Jinja
templates (and the `|safe` XSS sinks in them) are out of its reach.

## Reproduce locally

From the repository root, with Python 3 (no Docker needed):

```sh
python3 -m venv /tmp/bandit
/tmp/bandit/bin/pip install "bandit[sarif]==1.9.4"
/tmp/bandit/bin/bandit -r python/app
```

The last command prints the findings in the terminal. To get the same files as
CI, add `-f json -o bandit-results.json` (or `-f sarif -o bandit-results.sarif`).

Or with Docker, without installing anything:

```sh
docker run --rm -v "$PWD:/src" -w /src python:3.12-slim \
  sh -c 'pip install --quiet bandit==1.9.4 && bandit -r python/app'
```

Bandit exits with code 1 when it has findings; that is expected here. CI uses
`--exit-zero`, so only real errors fail the job.

## Where to find the results

- **Workflow runs**: GitHub → repository → *Actions* → "Bandit static analysis".
  Findings do **not** fail the job; real Bandit errors do.
- **Artifacts**: each run uploads `bandit-results.json` and
  `bandit-results.sarif` as the workflow artifact `bandit-results`.
- **Code scanning**: the SARIF is also uploaded to *Security* → *Code scanning*
  (tool "Bandit"), next to the Semgrep and CodeQL alerts.

The workflow itself lives at `.github/workflows/bandit.yml`.
