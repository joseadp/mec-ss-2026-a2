"""Check the ZAP active scan results.

Vulnerable endpoints must be flagged (proves ZAP detects the attacks).
Secure endpoints must not be flagged (proves the fixes hold).
Usage: python3 check_results.py zap-results.json
"""
import json
import sys
from urllib.parse import urlparse

VULNERABLE = ['/part1_vulnerable', '/part2_vulnerable', '/part3_vulnerable', '/add_book_vulnerable']
SECURE = ['/part1_correct', '/part2_correct', '/part3_correct', '/add_book_correct']

# Attack alerts that prove an injection. DOM XSS is left out: ZAP reports it
# on the page, not the form, and every page also holds the vulnerable form.
ATTACKS = ('SQL Injection', 'Cross Site Scripting (Reflected)', 'Cross Site Scripting (Persistent)')


def findings(report):
    """Map endpoint path -> set of attack alert names found on it"""
    found = {}
    for site in report.get('site', []):
        for alert in site.get('alerts', []):
            name = alert.get('alert', '')
            if not name.startswith(ATTACKS):
                continue
            for inst in alert.get('instances', []):
                found.setdefault(urlparse(inst.get('uri', '')).path, set()).add(name)
    return found


def check(report):
    """Return the list of errors"""
    found = findings(report)
    errors = []
    for path in VULNERABLE:
        if found.get(path):
            print(f'OK   {path}: detected {", ".join(sorted(found[path]))}')
        else:
            errors.append(f'{path}: no SQL injection / XSS detected (expected, it is vulnerable on purpose)')
    for path in SECURE:
        for name in sorted(found.get(path, ())):
            errors.append(f'{path}: {name} found on a secure endpoint')
        if not found.get(path):
            print(f'OK   {path}: no SQL injection / XSS')
    return errors


def main():
    with open(sys.argv[1]) as f:
        errors = check(json.load(f))
    for e in errors:
        print(f'FAIL {e}')
    sys.exit(1 if errors else 0)


if __name__ == '__main__':
    main()
