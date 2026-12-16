
from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Optional


@dataclass(frozen=True)
class DistributedContext:
    rank: int = 0
    local_rank: int = 0
    world_size: int = 1
    master_addr: str = ""
    backend: str = ""
    launcher: str = ""

    @property
    def is_distributed(self) -> bool:
        return self.world_size > 1 or self.rank > 0

    def as_dict(self) -> dict[str, Any]:
        return {
            "rank": self.rank,
            "local_rank": self.local_rank,
            "world_size": self.world_size,
            "master_addr": self.master_addr,
            "backend": self.backend,
            "launcher": self.launcher,
            "distributed": self.is_distributed,
        }


def detect(environ: Optional[Mapping[str, str]] = None) -> DistributedContext:
    env = os.environ if environ is None else environ

    def number(*names: str) -> int:
        for name in names:
            value = env.get(name)
            if value is not None and value.lstrip("-").isdigit():
                return int(value)
        return 0

    world_size = number("WORLD_SIZE", "OMPI_COMM_WORLD_SIZE", "PMI_SIZE") or 1
    rank = number("RANK", "OMPI_COMM_WORLD_RANK", "PMI_RANK")
    local_rank = number("LOCAL_RANK", "OMPI_COMM_WORLD_LOCAL_RANK")
    launcher = ""
    if "TORCHELASTIC_RUN_ID" in env or env.get("LOCAL_RANK") is not None:
        launcher = "torchrun"
    elif "OMPI_COMM_WORLD_SIZE" in env:
        launcher = "mpi"
    elif "SLURM_PROCID" in env:
        rank = number("SLURM_PROCID")
        world_size = number("SLURM_NTASKS") or world_size
        launcher = "slurm"
    return DistributedContext(
        rank=rank,
        local_rank=local_rank,
        world_size=world_size,
        master_addr=env.get("MASTER_ADDR", ""),
        backend=env.get("STRELTON_DISTRIBUTED_BACKEND", ""),
        launcher=launcher,
    )


def summarize(contexts: list[DistributedContext]) -> dict[str, Any]:
    ranks = sorted({item.rank for item in contexts})
    world_sizes = {item.world_size for item in contexts}
    return {
        "ranks_seen": ranks,
        "expected_ranks": max(world_sizes) if world_sizes else 1,
        "complete": len(ranks) == (max(world_sizes) if world_sizes else 1),
    }


__all__ = ["DistributedContext", "detect", "summarize"]
