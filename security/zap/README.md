# OWASP ZAP dynamic scan

Dynamic analysis (OWASP ZAP Community Edition, active scan) for Assignment 2,
Part 2.1/2.2. ZAP is the *testing-based* detector required by Part 2.1
(complementing the static analysis tools Semgrep and CodeQL, which have their
own PRs and pipelines). Findings are intentionally kept raw — the intentional
"VULN" code must stay unfixed so the TP/FP/FN analysis in the report can be
done on real results.

## Scan type and why

| Choice | Why |
| --- | --- |
| **Full scan** (`zap-full-scan.py`) | Spider (logged in, see below) plus **active scan**: every form field the spider finds is attacked with SQL injection and XSS payloads, so the intentional "VULN" code is actually detected. Covers all pages of Exercise 1: `/`, `/sign_in` (login forms), `/vulnerable_form`, `/part3.html`, `/add_book` (extra feature), `/sign_up`. |
| **Container runs on the compose network** | ZAP is dynamic, so it needs a live target. The workflow starts the app with the same `docker-compose-python-psql.yml` used locally and attaches the ZAP container to the compose network, targeting `http://web:5000` directly. |
| **Reports: JSON + HTML + Markdown** | JSON feeds the TP/FP classification table; HTML is browsable; Markdown is diffable in PRs. |
| **Vulnerable vs secure check** | `check_results.py` reads `zap-results.json` and fails the job unless SQL injection or XSS is found on every vulnerable endpoint (`/part1_vulnerable`, `/part2_vulnerable`, `/part3_vulnerable`, `/add_book_vulnerable`) and on none of the secure ones (`/part1_correct`, `/part2_correct`, `/part3_correct`, `/add_book_correct`). |
| **Exit codes** | 0 (clean), 1 (FAILs) and 2 (WARNs) mean the scan ran; the check above decides. Exit code >= 3 means ZAP itself failed (invalid options, target unreachable) and fails the job. |

The check counts SQL injection and reflected/stored XSS alerts. DOM-based XSS
is left out: ZAP reports it on the page it started from, and every Part 1.3
page also holds the vulnerable form, so it can show up on `/part3_correct` too.

Part 1.2 shows only the output box of the form that was submitted (like Part
1.3), so the response to the secure form never contains the vulnerable box.
When both boxes were shown, a script sent through the secure form ran in the
vulnerable one and ZAP flagged `/part2_correct` for XSS. Add Book works the
same way: the response to the secure form shows only the correct catalog
summary (opening `/add_book` shows the vulnerable one, the second-order sink).

Also reported (passive rules): missing Content Security Policy and other
security headers, missing anti-CSRF tokens on sign up, and sensitive
information in the URL (the vulnerable login sends the password with GET).

Authentication: Part 1.2 and 1.3 are behind login. Before the scan, the
workflow signs up a `zapuser` account, logs in through the GET login form and
passes the session cookie to ZAP with a `replacer` rule, so every request ZAP
sends is logged in and the protected pages are scanned too. `/logout` is
excluded (`globalexcludeurl`): otherwise the spider submits the logout form and
ZAP switches to the logged-out cookie the app sends back.

Input values (Part 2.2): by default ZAP fills every field with the text `ZAP`.
In the Part 1.3 search that breaks the query (`price >= ZAP`), so the page only
shows a database error and ZAP misses the reflected XSS. The `formhandler`
rules give the price and year fields valid numbers, so the search runs and the
XSS is detected. The Add Book price fields get a number too, otherwise the
insert fails and the stored category never reaches the second-order sink.

These options live in [`zap-options.prop`](zap-options.prop), loaded with
`-configfile`; only the session cookie value, which changes every run, is
passed on the command line.

## Reproduce locally

From the repository root (Docker, no account or token needed):

```sh
# 1. Start the app (creates .env from the example if needed)
cp -n .env.example .env || true
python3 -c "import secrets; open('.env','a').write('FLASK_SECRET_KEY=' + secrets.token_hex(32) + '\n')"
docker compose -f docker-compose-python-psql.yml -p ss2 up -d --build

# 2. Log in a scan user and keep its session cookie
curl -s -c cookies.txt --form-string 'username=zapuser' \
  --form-string 'password=zapScan!2026' --form-string 'confirm_password=zapScan!2026' \
  http://localhost:8080/sign_up >/dev/null
curl -s -c cookies.txt \
  'http://localhost:8080/part1_vulnerable?v_username=zapuser&v_password=zapScan%212026' >/dev/null
SESSION=$(awk '$6=="session"{print $7}' cookies.txt)

# 3. Run ZAP on the compose network, same command as CI
mkdir -p zap-results && chmod 777 zap-results
docker run --rm --network ss2_default \
  -v "$PWD/zap-results:/zap/wrk:rw" \
  -v "$PWD/security/zap/zap-options.prop:/zap/zap-options.prop:ro" \
  zaproxy/zap-stable:latest \
  zap-full-scan.py -t http://web:5000 \
  -J zap-results.json -r zap-report.html -w zap-report.md -a \
  -z "-configfile /zap/zap-options.prop -config replacer.full_list(0).replacement=session=${SESSION}"
```

If the app is already running (`docker ps` shows `web` and `db`), step 1 fails
because the container names `db` and `web` are taken. Skip step 1, run step 2
as is, and run step 3 on the running app's network instead:

```sh
mkdir -p zap-results && chmod 777 zap-results
docker run --rm --network secure_software_assignment2_default \
  -v "$PWD/zap-results:/zap/wrk:rw" \
  -v "$PWD/security/zap/zap-options.prop:/zap/zap-options.prop:ro" \
  zaproxy/zap-stable:latest \
  zap-full-scan.py -t http://web:5000 \
  -J zap-results.json -r zap-report.html -w zap-report.md -a \
  -z "-configfile /zap/zap-options.prop -config replacer.full_list(0).replacement=session=${SESSION}"
```

`secure_software_assignment2_default` is the network when the app was started
from this folder without `-p`; `docker inspect web` shows it.

The full scan takes several minutes. Then run the same check as CI:

```sh
python3 security/zap/check_results.py zap-results/zap-results.json
```

The active scan stores its attack payloads in the local database (Part 1.2
messages); that is expected.

All pages of the app are scanned; `readings/` and the PostgreSQL container are
not targets (only the `web` service is exposed to ZAP).

## Where to find the results

- **Workflow runs**: GitHub → repository → *Actions* → "OWASP ZAP dynamic scan".
  The job fails if the vulnerable/secure check fails or ZAP itself fails
  (exit code >= 3). The check prints one OK/FAIL line per endpoint.
  Each run also prints the alert summary in the job log.
- **Artifacts**: each run uploads the artifact `zap-results` with
  `zap-results.json`, `zap-report.html` and `zap-report.md`.
- GitHub Issues are disabled (`allow_issue_writing` is not set), to keep the
  raw alerts for the report instead of filing one issue per alert.

The workflow itself lives at `.github/workflows/zap.yml`.
