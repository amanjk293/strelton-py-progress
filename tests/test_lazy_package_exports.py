"""Package re-exports resolve on demand so init does not import what a process may never use.

`ai/__init__.py` and `ops/__init__.py` already worked this way; `observability/__init__.py` imported
`remote_profile` eagerly, which put its 2.2 ms of module and its typing/ssl imports on every init.
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest

import strelton.observability as observability
from strelton.observability import remote_profile, session_replay


def test_observability_exports_resolve_to_the_submodule_objects():
    assert observability.RemoteProfiler is remote_profile.RemoteProfiler
    assert observability.remote_profile_event is remote_profile.remote_profile_event
    assert observability.ReplayRecorder is session_replay.ReplayRecorder
    assert set(observability.__all__) == {
        "RemoteProfileRequest",
        "RemoteProfileResult",
        "RemoteProfileSample",
        "RemoteProfiler",
        "ReplayRecorder",
        "remote_profile_event",
    }


def test_unknown_observability_export_raises_attribute_error():
    with pytest.raises(AttributeError, match="NotAnExport"):
        _missing = observability.NotAnExport


def test_init_does_not_import_the_observability_package_exports(tmp_path):
    root = Path(__file__).resolve().parents[1]
    env = {**os.environ, "PYTHONPATH": f"{root}{os.pathsep}{root / 'packages'}"}
    script = "\n".join(
        (
            "import sys",
            "import strelton",
            "strelton.init(dsn='http://bra_test_' + 'f' * 24 + '@127.0.0.1:9/1', dry_run=True)",
            "print('remote_profile:', 'strelton.observability.remote_profile' in sys.modules)",
            "strelton.close(0.2)",
        )
    )
    result = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        timeout=180,
        env=env,
        cwd=str(tmp_path),
    )
    assert result.returncode == 0, result.stderr[-2000:]
    assert result.stdout.strip().splitlines()[-1] == "remote_profile: False"
