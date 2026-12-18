from __future__ import annotations

from strelton.integrations.frameworks import SUPPORTED_FRAMEWORKS
from strelton.integrations.frameworks_auto import _INSTALLERS
from strelton.ops.verify import _AUTO_FRAMEWORKS


def test_every_supported_framework_has_an_auto_installer() -> None:
    assert set(SUPPORTED_FRAMEWORKS) <= set(_INSTALLERS)


def test_verify_knows_every_supported_framework() -> None:
    assert set(SUPPORTED_FRAMEWORKS) <= set(_AUTO_FRAMEWORKS)
