# CodeQL static analysis

Second static analysis tool for Assignment 2, exercise 2 (compared with the
Semgrep workflow in `security/semgrep/`). Findings are intentionally kept raw —
the "VULN" code must stay untouched so the TP/FP/FN analysis can be done on
real results. Nothing is suppressed or dismissed.

## Setup and query suite choice

- **Language**: `python` with `build-mode: none` — the app is interpreted
  Python with no build step, so the "none" build mode is the documented choice.
- **Query suite**: `security-extended` — GitHub's extended security suite.
  It includes the default security queries plus lower-severity/experimental
  ones, giving broader coverage for the comparison with Semgrep without
  going as noisy as `security-and-quality` (which is dominated by
  code-quality/maintainability alerts, not vulnerabilities).
- **Scope**: a custom CodeQL config file (`.github/codeql/codeql-config.yml`,
  passed to the init action via `config-file`) restricts analysis to `python/`.
  `paths` / `paths-ignore` in the config file are the documented way to scope
  CodeQL analysis; `readings/` is course material and is excluded.

## Where to find the results

- **Code scanning** (*Security* → *Code scanning*): the `analyze` step uploads
  SARIF automatically. On pull requests the findings appear on the PR's
  *Checks* → *Code scanning results* and as inline annotations in *Files
  changed*; alerts attach to the default branch once merged.
- **Workflow artifact**: each run saves the raw SARIF as the `codeql-sarif`
  artifact (Actions → run → Artifacts), or:
  `gh run download <run-id> -n codeql-sarif`.
- The job passes on findings (they are expected); only real CodeQL errors fail it.

## Reproducing locally

Requires the [CodeQL CLI](https://docs.github.com/en/code-security/code-scanning/using-the-codeql-cli-to-scan-your-code) (a pack download, not an account):

```sh
# 1. Get the CodeQL bundle (adjust version/path as needed)
gh release download --repo github/codeql-cli-binaries latest -p 'osx64.zip'
unzip osx64.zip && export PATH="$PWD/codeql:$PATH"

# 2. Create the database (Python needs no build)
codeql database create db --language=python --source-root=. python/

# 3. Run the same queries the workflow uses
codeql database analyze db \
  codeql/python-queries:codeql-suites/python-security-extended \
  --format=sarifv2.1.0 --output=codeql-results.sarif
```

(Not yet run locally in this environment — the CLI was not installed here;
see "Confirmed limits" for what the CI run still needs to show.)

## First CI run results (PR #11, main-state code)

The workflow's first run on PR #11 evaluated all 52 `security-extended` queries
on a full Python database (including `SqlInjection.ql`, CWE-089) and reported a
**single** result: `py/flask-debug` in `python/app/app.py:61`. The tainted SQL
query at `python/app/controllers/part1_controller.py:46` (user input
concatenated into a psycopg2 `cursor.execute` argument) — which Semgrep flags
with both `p/sql-injection` and `p/flask` — produced no CodeQL alert. This is
an empirical confirmation that CodeQL does not model that psycopg2 sink/flow
out of the box; it is one of the false negatives discussed in the report
(no custom queries/models were written to compensate, by design).

**Update (later runs on `main`).** After Parts 1.2, 1.3 and the Add Book feature
were merged, the `security-extended` suite reports the SQL injection too:
`py/sql-injection` at `part1_controller.py:51`, `part2_controller.py:64` and
`utils/book_search.py:174`, alongside `py/flask-debug` at `app.py:65`. The
psycopg2 SQL-injection false negative above applied only to the first run, when
most of the code did not yet exist; it is no longer a false negative. The
remaining false negatives (XSS/CSRF in templates, and the Add Book second-order
injection) are the ones discussed in the report.

## Confirmed limits (relevant for the TP/FP/FN analysis)

- **Jinja templates are not analyzed.** CodeQL's Python extraction covers
  Python source files; HTML/Jinja templates are not a supported target, so
  template-level issues (e.g. missing autoescaping, unescaped `|safe` output)
  are out of CodeQL's scope here. Semgrep's generic rules in `p/default` do
  reach the templates (confirmed: it produced a finding in
  `python/app/templates/part1.html`), which is a concrete difference to
  discuss in the comparison.
- **Data read back from the database is not tracked.** CodeQL's taint
  tracking models user input (request, files, environment) as sources; rows
  read back from PostgreSQL via psycopg2 are not sources, so second-order
  SQL injection (payload stored, re-read, then used in another query) is
  expected to be missed. Verify empirically against the CI results once
  parts 1.2/1.3 and Add Book are merged — those misses are the false
  negatives we discuss in the report.

The workflow lives at `.github/workflows/codeql.yml` and the config at
`.github/codeql/codeql-config.yml`.
