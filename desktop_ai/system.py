from __future__ import annotations

import shutil
from dataclasses import dataclass

import psutil


@dataclass(frozen=True)
class Snapshot:
    cpu: float
    ram_percent: float
    ram_used: float
    ram_total: float
    disk_free: float
    disk_total: float


def snapshot() -> Snapshot:
    memory = psutil.virtual_memory()
    disk = shutil.disk_usage("C:\\")
    gb = 1024**3
    return Snapshot(
        cpu=psutil.cpu_percent(interval=None),
        ram_percent=memory.percent,
        ram_used=memory.used / gb,
        ram_total=memory.total / gb,
        disk_free=disk.free / gb,
        disk_total=disk.total / gb,
    )
