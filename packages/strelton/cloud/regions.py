from __future__ import annotations

from dataclasses import dataclass

from .errors import UnknownRegionError


@dataclass(frozen=True)
class Region:
    code: str
    name: str
    ingest_host: str
    data_zone: str
    retention_days: int

    def to_dict(self) -> dict[str, object]:
        return {
            "code": self.code,
            "name": self.name,
            "ingest_host": self.ingest_host,
            "data_zone": self.data_zone,
            "retention_days": self.retention_days,
        }


_REGIONS = {
    "us": Region(
        code="us",
        name="United States",
        ingest_host="ingest.us.strelton.io",
        data_zone="us",
        retention_days=30,
    ),
    "eu": Region(
        code="eu",
        name="European Union",
        ingest_host="ingest.eu.strelton.io",
        data_zone="eu",
        retention_days=30,
    ),
}

_ALIASES = {
    "us": "us",
    "usa": "us",
    "na": "us",
    "north-america": "us",
    "us-east": "us",
    "us-east-1": "us",
    "us-west": "us",
    "us-west-2": "us",
    "eu": "eu",
    "europe": "eu",
    "emea": "eu",
    "eu-west": "eu",
    "eu-west-1": "eu",
    "eu-central": "eu",
    "eu-central-1": "eu",
}


def normalize_region(code: str) -> str:
    value = code.strip().lower()
    normalized = _ALIASES.get(value)
    if normalized is None:
        raise UnknownRegionError(f"unknown region {code!r}")
    return normalized


def get_region(code: str) -> Region:
    return _REGIONS[normalize_region(code)]


def all_regions() -> tuple[Region, ...]:
    return tuple(_REGIONS[key] for key in sorted(_REGIONS))


def region_from_host(host: str) -> Region:
    value = host.strip().lower().split(":", 1)[0]
    for region in _REGIONS.values():
        if value == region.ingest_host:
            return region
        if value.endswith(f".{region.code}.strelton.io"):
            return region
    raise UnknownRegionError(f"unknown ingest host {host!r}")


__all__ = [
    "Region",
    "all_regions",
    "get_region",
    "normalize_region",
    "region_from_host",
]
