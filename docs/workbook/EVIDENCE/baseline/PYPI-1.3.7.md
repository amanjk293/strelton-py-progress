# PyPI 1.3.7 — publication check

Run 2026-12-14 after the release gate passed with zero problems.

```
$ python3 -m twine upload --non-interactive dist/strelton-1.3.7-py3-none-any.whl dist/strelton-1.3.7.tar.gz
Uploading distributions to https://upload.pypi.org/legacy/
Uploading strelton-1.3.7-py3-none-any.whl
Uploading strelton-1.3.7.tar.gz
View at:
https://pypi.org/project/strelton/1.3.7/
```

```
$ curl -fsS https://pypi.org/pypi/strelton/1.3.7/json
strelton 1.3.7 >=3.9
['strelton-1.3.7-py3-none-any.whl', 'strelton-1.3.7.tar.gz']
```

Clean-venv install from PyPI:

```
$ uv venv /tmp/venv137pypi --python 3.13
$ uv pip install --python /tmp/venv137pypi/bin/python --no-cache strelton==1.3.7
$ /tmp/venv137pypi/bin/python -c "import strelton; print(strelton.__version__, strelton.__file__)"
1.3.7 /tmp/venv137pypi/lib/python3.13/site-packages/strelton/__init__.py
```

Smoke result: `init` returned true, `capture_message` returned a 32-character
event id, and the card value `4111 1111 1111 1111` arrived as `[Filtered]`.

Git: branch `pw9-1.2.0-1.3.7`, tag `v1.3.7`.
