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
    mem = psutil.virtual_memory()
    disk = shutil.disk_usage("C:\\")
    gb = 1024 ** 3
    return Snapshot(psutil.cpu_percent(interval=None), mem.percent, mem.used/gb, mem.total/gb,
                    disk.free/gb, disk.total/gb)
