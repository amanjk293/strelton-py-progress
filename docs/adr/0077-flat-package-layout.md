# 0077 — Flat package source under packages

## Context

The distribution lived at `packages/strelton` with package code at
`packages/strelton/src/strelton`. The duplicate `strelton` segment made paths
long and separated the project metadata from the package modules. The owner
asked for package code to live directly under `packages/strelton`.

## Decision

The package root is `packages/strelton`. It contains `__init__.py`,
`__main__.py`, `_facade.py`, `cli.py`, `py.typed` and the domain packages
`core`, `observability`, `runtime`, `integrations`, `ai`, `ops`, `_compat` and
`_remote`. The `src` directory is removed.

The wheel target maps the project root to `strelton/` with
`include = ["**/*.py", "py.typed"]` and `sources = {"" = "strelton"}`.
`force-include` was rejected: hatchling applies that map to editable builds
too, so `pip install -e` installed a snapshot that shadowed the source tree.
`dev-mode-dirs = [".."]` points editable installs at `packages/`, the parent
of the package directory, so `import strelton` resolves to the edited files.
The source distribution includes Python and typed marker files, the README and
the project file. Drill and gate commands use `PYTHONPATH=packages:tools` and
`mypy packages/strelton`.

## Consequences

- Imports remain `strelton.<domain>.<module>`.
- The wheel contains `strelton/` at its root and no project metadata inside it.
- Editable installs resolve to the source tree instead of a stale copy.
- Tools, evidence commands and repository memory use the shorter path.
- A future package split can add distributions under `packages/*` without
  moving the core package again.
