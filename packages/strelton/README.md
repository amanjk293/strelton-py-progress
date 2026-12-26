<p align="center">
  <a href="https://pypi.org/project/strelton/" target="_blank">
    <picture>
      <source srcset="https://raw.githubusercontent.com/strelton/py/master/docs/assets/logo-dark.svg" media="(prefers-color-scheme: dark)" />
      <source srcset="https://raw.githubusercontent.com/strelton/py/master/docs/assets/logo-light.svg" media="(prefers-color-scheme: light), (prefers-color-scheme: no-preference)" />
      <img src="https://raw.githubusercontent.com/strelton/py/master/docs/assets/logo-light.svg" alt="Strelton" width="280">
    </picture>
  </a>
</p>

<p align="center">
  <em>Production breaks in quiet ways. Strelton is a pure-Python observability SDK that gives your apps, jobs and AI/ML
  workloads one typed way to tell you what happened, with nothing extra to install.</em>
</p>

<p align="center">
  <a href="https://pypi.org/project/strelton/"><img alt="PyPI version" src="https://img.shields.io/pypi/v/strelton?labelColor=0a0b09&color=b8ee10&logo=pypi&logoColor=b8ee10"></a>
  <a href="https://pypi.org/project/strelton/"><img alt="Python 3.9 to 3.15" src="https://img.shields.io/badge/python-3.9%20%7C%203.10%20%7C%203.11%20%7C%203.12%20%7C%203.13%20%7C%203.14%20%7C%203.15-b8ee10?labelColor=0a0b09&logo=python&logoColor=b8ee10"></a>
  <a href="#installation"><img alt="Zero runtime dependencies" src="https://img.shields.io/badge/runtime%20deps-0-b8ee10?labelColor=0a0b09"></a>
  <a href="https://peps.python.org/pep-0561/"><img alt="Typed" src="https://img.shields.io/badge/typing-py.typed-b8ee10?labelColor=0a0b09"></a>
  <a href="#supported-python-versions"><img alt="Free-threaded builds supported" src="https://img.shields.io/badge/free--threaded-supported-b8ee10?labelColor=0a0b09"></a>
</p>

# Strelton SDK for Python

<a href="docs/reference/API.md" target="_blank">
  <img src="https://raw.githubusercontent.com/strelton/py/master/docs/assets/hero.svg" alt="Strelton for Python" width="100%">
</a>

Strelton collects **errors, logs, traces, metrics, jobs, sessions, replays and AI/ML telemetry** behind **one typed
API**. The core has no runtime dependencies. Integrations are optional and load only when you enable them.

```python
import strelton

strelton.init(dsn="https://bra_pub_example@localhost/1", environment="production")
strelton.capture_message("hello")
```

## Links

- [![API reference](https://img.shields.io/badge/api%20reference-every%20call-b8ee10?labelColor=0a0b09)](docs/reference/API.md)
- [![Integration support](https://img.shields.io/badge/integrations-test%20evidence-b8ee10?labelColor=0a0b09)](CLAIMS.md)
- [![Changelog](https://img.shields.io/badge/changelog-release%20notes-b8ee10?labelColor=0a0b09)](CHANGELOG.md)
- [![PyPI](https://img.shields.io/badge/pypi-strelton-b8ee10?labelColor=0a0b09&logo=pypi&logoColor=b8ee10)](https://pypi.org/project/strelton/)

## Contents

- [Why Strelton](#why-strelton)
- [Supported Python Versions](#supported-python-versions)
- [Installation](#installation)
- [Quick Start](#quick-start)
- [Signals](#signals)
- [Privacy and Redaction](#privacy-and-redaction)
- [Delivery Guarantees](#delivery-guarantees)
- [Integrations](#integrations)
- [Contributing](#contributing)
- [Need Help](#need-help)
- [Resources](#resources)
- [License](#license)

## Why Strelton

|                                      |                                                                          |
| ------------------------------------ | ------------------------------------------------------------------------ |
| **Pure Python, zero runtime deps**   | Nothing extra lands in your environment. Install it and go.              |
| **One API for every signal**         | Stop stitching several SDKs together. One `init`, one set of calls.      |
| **Optional integrations**            | Add them with `strelton[all]`. They load only when you enable them.      |
| **Delivery you choose**              | From best effort to fsync-durable disk spooling, with one or two settings. |
| **Modern Python**                    | 3.9 through 3.15, including free-threaded builds.                        |
| **Fully typed**                      | Ships `py.typed`, so editors and type checkers just work.                |

## Supported Python Versions

Strelton runs on **Python 3.9, 3.10, 3.11, 3.12, 3.13, 3.14 and 3.15**, including **free-threaded builds**, and ships
`py.typed`.

## Installation

```sh
python -m pip install --upgrade strelton
```

Want the optional integrations as well?

```sh
python -m pip install "strelton[all]"
```

## Quick Start

This example runs fully local. With `dry_run=True` nothing is sent over the network, and every event lands in a list you
can inspect:

```python
import strelton

events = []
strelton.init(
    dsn="https://bra_pub_example@localhost/1",
    environment="development",
    dry_run=True,
    mode="inline",
    handler=events.append,
)
try:
    1 / 0
except ZeroDivisionError:
    strelton.capture_exception()
strelton.capture_message("hello")
strelton.close()
```

`capture_exception()` records the error with its traceback, `capture_message()` records a message, and `close()` shuts
the client down cleanly.

> [!TIP]
> Start with `dry_run=True` and a local `handler` to see exactly what Strelton would send. When you are ready for real
> delivery, drop both and pick a [delivery guarantee](#delivery-guarantees).

## Signals

One API covers all of it:

| Signal             | What it is for                           |
| ------------------ | ---------------------------------------- |
| 🐞 **Errors**      | Exceptions, captured with context        |
| 📜 **Logs**        | Messages you want to find later          |
| 🧵 **Traces**      | Following work across a request or a job |
| 📈 **Metrics**     | Numbers that change over time            |
| ⏱️ **Jobs**        | Background and scheduled work            |
| 👤 **Sessions**    | Who did what, and when                   |
| 🎞️ **Replays**     | Seeing what happened                     |
| 🧠 **AI / ML**     | Telemetry for model and ML workloads     |

## Privacy and Redaction

Strelton redacts secrets before an event leaves the process. Redaction is on by
default and applies to messages, exception values, tags, headers, breadcrumbs
and nested payloads, plus the `key=value` / `key: value` forms common in log
lines.

Covered by default, including:

- **Provider tokens**, matched by prefix: GitHub (`ghp_`, `github_pat_`), GitLab
  (`glpat-`, `glptt-`), Slack (`xox?-`), Stripe (`sk_`/`rk_`/`pk_`), Google
  (`AIza`), Anthropic (`sk-ant-`), OpenAI, npm (`npm_`), SendGrid (`SG.`),
  Hugging Face (`hf_`), Shopify (`shpat_` and peers), Linear (`lin_api_`),
  Vault (`hvs.`), Doppler (`dp.st.`), Postman (`PMAK-`), PlanetScale
  (`pscale_tkn_`), Supabase (`sbp_`), DigitalOcean (`dop_v1_`), Terraform
  (`atlasv1.`), Pulumi (`pul-`), Mailgun (`key-`), Twilio (`SK…`), AWS (`AKIA…`),
  Telegram bot tokens and JWTs.
- **Webhook URLs** for Discord and Slack, whose path tokens act as credentials.
- **Credentials and PII**: passwords, API keys, bearer/basic tokens, private
  keys, credit cards, SSNs, Aadhaar, PAN, emails, phone numbers, IBAN and UPI.
- **IP addresses** truncated to their network, and long strings capped: the
  `message` you pass is cut at 1024 characters and other string values at 4096,
  both marked `...[truncated]`.

Sensitive keys are matched by name, secret-looking values are caught by entropy,
and truncated prefixes such as `monkey-` or `sbp_short` are left alone so
ordinary words are not mangled. Tune behaviour with `RedactionPolicy`.

## Delivery Guarantees

You choose how hard Strelton works to get an event out the door:

```mermaid
flowchart LR
    A([capture_*]) --> B{queue_dir set?}
    B -- no --> C[Best effort]
    B -- yes --> D{spool_fsync=True?}
    D -- no --> E[At-least-once<br/>disk spooling]
    D -- yes --> F[Durable across<br/>process and OS crashes]
```

| Configuration                    | Guarantee                                 |
| -------------------------------- | ----------------------------------------- |
| No `queue_dir`                   | **Best effort**                           |
| `queue_dir` set                  | **At-least-once** disk spooling           |
| `queue_dir` + `spool_fsync=True` | **Durable** across process and OS crashes |

For events you cannot afford to lose (the path is just an example):

```python
strelton.init(
    dsn="https://bra_pub_example@localhost/1",
    queue_dir="/var/spool/strelton",
    spool_fsync=True,
)
```

> [!IMPORTANT]
> Delivery can replay after a crash. **Deduplicate by `event_id`.**

## Integrations

Integrations are optional. They are installed with `strelton[all]` and load only when enabled, so the core stays
dependency-free. For exactly what is supported, and the test evidence behind it, see
[Integration support and test evidence](CLAIMS.md).

## Contributing

Bug fixes, new integrations and sharper docs are all welcome. Please read the [contribution guide](CONTRIBUTING.md)
to get started.

## Need Help

Stuck on setup, or think you have found a bug? Open an issue on the repository with what you ran, what you expected
and what happened. Including your Python version and your `strelton` version helps a lot.

## Resources

- [PyPI](https://pypi.org/project/strelton/): install and release history.
- [API reference](docs/reference/API.md): every call and option.
- [Integration support and test evidence](CLAIMS.md): what is supported, with proof.
- [Changelog](CHANGELOG.md): what changed, release by release.
- [Contributing](CONTRIBUTING.md): how to help.

## License

See the [LICENSE](LICENSE) file for the terms.
