from __future__ import annotations

import platform
import shutil
from dataclasses import dataclass


@dataclass(frozen=True)
class HardwareSummary:
    os_name: str
    os_version: str
    architecture: str
    memory_total_gb: float
    cpu_count: int
    gpu_info: str
    disk_free_gb: float


def detect_hardware() -> HardwareSummary:
    mem_bytes = shutil.disk_usage('/').total
    disk_free_gb = max(0.0, mem_bytes / (1024 ** 3))
    return HardwareSummary(
        os_name=platform.system(),
        os_version=platform.version(),
        architecture=platform.machine(),
        memory_total_gb=round((shutil.disk_usage('/').total) / (1024 ** 3), 2),
        cpu_count=__import__('os').cpu_count() or 1,
        gpu_info='Unknown on this bootstrap environment',
        disk_free_gb=round(disk_free_gb, 2),
    )
