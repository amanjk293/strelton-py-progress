from __future__ import annotations

from strelton.plugins import load_plugins


class Plugin:
    def __init__(self) -> None:
        self.installed = False

    def install(self) -> None:
        self.installed = True


def test_plugins_install_from_factories_and_instances():
    created = Plugin()
    loaded = load_plugins([Plugin, created, object()])
    assert len(loaded) == 3
    assert created.installed
    assert any(getattr(item, "installed", False) for item in loaded)
