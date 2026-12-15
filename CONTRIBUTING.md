# Contributing to Strelton

Thanks for helping improve Strelton. The SDK is MIT licensed and contributions
are accepted under the same terms.

## Before you start

- Open an issue before a large change so the wire contract, scope and
  compatibility impact can be reviewed.
- Keep the core package dependency-free. Optional integrations must remain
  lazy-loaded and must not be imported by the core runtime.
- Never include credentials, customer data or production DSNs in issues,
  commits, tests or fixtures.
- Follow the [Code of Conduct](CODE_OF_CONDUCT.md) in all project spaces.
- Report security vulnerabilities through the repository's private security
  advisory flow instead of a public issue. See [SECURITY.md](SECURITY.md).

## Development setup

Strelton supports Python 3.9 and newer. The verification gate uses
[`uv`](https://docs.astral.sh/uv/) to provide isolated tool environments.

```bash
git clone https://github.com/strelton/py.git
cd py
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e packages/strelton
```

The core package has no runtime dependencies. Install optional integrations
only when working on the matching adapter.

## Verification

Run the full gate before opening a pull request:

```bash
bash tools/verify.sh
```

The gate runs conformance checks, Ruff, mypy and the public test suite. Run the
relevant drills when changing runtime behavior:

```bash
PYTHONPATH=packages:tools python3 -m drillkit
```

Add or update tests in `tests/` for public API, metadata, README examples and
CLI behavior. Runtime code must not import the test suite.

## Code expectations

- Follow the repository rules in [`agent.md`](agent.md). In particular, the
  runtime stays dependency-free, redaction cannot be disabled, and failures
  must never escape into the host application.
- Keep commits focused and use the form `area: imperative summary`.
- Add a `CHANGELOG.md` entry for user-visible changes.
- Update reference documentation and ADRs when a public contract, wire field
  or operational behavior changes.
- Disclose AI-assisted contributions in the pull request description.

## Pull requests

A pull request should explain the problem, the chosen approach and the
verification performed. Include the commands you ran and any relevant evidence.
Maintainers may ask for a narrower change when a patch mixes unrelated
behavior.

By submitting a contribution, you confirm that you have the right to license it
under the MIT License and that it does not include code copied from a project
with incompatible terms.
