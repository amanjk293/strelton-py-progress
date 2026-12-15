# Security Policy

## Supported versions

Security fixes are provided for the latest published minor line.

| Version | Supported |
|---|---|
| 1.4.x | Yes |
| 1.3.x and older | No |

## Reporting a vulnerability

Please report vulnerabilities privately through GitHub Security Advisories:

https://github.com/strelton/py/security/advisories/new

Do not open a public issue, pull request or discussion for a suspected
vulnerability. Include the affected version, a reproduction or proof of
concept, the impact you observed and any suggested fix.

## What to expect

- We aim to acknowledge a report within five business days.
- We will validate the report, assess severity and agree a disclosure plan
  with the reporter.
- We will credit reporters who want attribution after a fix is available.
- Please give us a reasonable opportunity to release a fix before public
  disclosure.

## Scope

This policy covers the `strelton` package, its release artifacts, the
repository's CI and release workflows, and the documentation in this
repository.

Third-party packages instrumented by Strelton are outside this policy. Report
issues in those projects to their maintainers. If a Strelton adapter makes a
third-party issue worse, report that interaction here as well.

## Security expectations

- Never include real credentials, customer data or production DSNs in issues,
  commits, tests or fixtures.
- Redaction runs in-process before serialization and cannot be disabled.
- The core package has no runtime dependencies. Optional integrations must be
  explicitly enabled or loaded only when their library is already imported.
- Release artifacts are built from tagged commits and published with recorded
  checksums.
