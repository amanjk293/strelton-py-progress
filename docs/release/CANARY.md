# Canary channel

Strelton uses pre-release versions as the canary channel. A canary is never
installed by a normal `pip install strelton`; users opt in explicitly.

## Install a canary

TestPyPI candidates:

```bash
python -m pip install \
  --pre \
  --index-url https://test.pypi.org/simple/ \
  --extra-index-url https://pypi.org/simple/ \
  "strelton==1.6.1rc1"
```

Stable-channel pre-releases, when published to PyPI:

```bash
python -m pip install --pre "strelton==1.6.1rc1"
```

Pin the exact version. Do not use a floating pre-release range in production.
The extra index is needed because TestPyPI does not host Strelton's runtime
dependencies.

## What canary users get

- The same code path as the stable release, with the candidate version string.
- A GitHub pre-release with wheel, sdist and checksums.
- No separate wire protocol and no separate DSN.

## Canary acceptance

Promote only when all of these hold for the canary window:

- Error, log, metric and trace delivery has no unexplained drop reasons.
- `strelton.stats()["balanced"]` is true at the end of representative runs.
- Flush and close complete within their configured deadlines.
- Import time and capture latency stay inside the benchmark gates.
- No new privacy or secret-scan finding is open.

## Exit

- Promote with `release-candidate` using `publish=pypi`.
- Or stop the canary and follow [ROLLBACK.md](ROLLBACK.md). Users return to the
  previous stable pin.
