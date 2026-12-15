# Examples

Run the examples from the repository root:

```bash
PYTHONPATH=packages python examples/quickstart.py
PYTHONPATH=packages python examples/tracing.py
PYTHONPATH=packages python examples/jobs.py
```

`configuration.py` reads `STRELTON_DSN`, `STRELTON_ENVIRONMENT` and
`STRELTON_RELEASE` from the environment:

```bash
export STRELTON_DSN="https://bra_live_your_key@strelton.io/42"
export STRELTON_ENVIRONMENT="production"
export STRELTON_RELEASE="$(git rev-parse --short HEAD)"
PYTHONPATH=packages python examples/configuration.py
```

The quickstart, tracing and jobs examples use `dry_run=True` and an in-process
handler, so they do not send data over the network.
