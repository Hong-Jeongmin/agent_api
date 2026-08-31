"""7.6 Local Runtime 연결 상태. This single-process demo runs Hub and the
Local Runtime together, so we report on this same process/host rather than a
separate WebSocket-connected runtime — the fields match the design doc's
mockup so the future split-process version is a drop-in swap."""

from __future__ import annotations

import shutil
from datetime import datetime, timezone

import psutil
from fastapi import APIRouter

from backend.app.core.config import get_settings
from backend.app.tools.base import TOOL_REGISTRY

router = APIRouter(prefix="/runtime", tags=["runtime"])

APP_VERSION = "0.1.0"
_START_TIME = datetime.now(timezone.utc)


@router.get("/status")
def runtime_status() -> dict:
    settings = get_settings()
    mem = psutil.virtual_memory()
    disk = shutil.disk_usage(settings.simulation_dir)
    local_tools = [name for name, spec in TOOL_REGISTRY.items() if spec.location == "LOCAL"]

    return {
        "runtime_id": settings.local_runtime_id,
        "connected": True,
        "last_connected_at": datetime.now(timezone.utc).isoformat(),
        "started_at": _START_TIME.isoformat(),
        "version": APP_VERSION,
        "memory_available_gb": round(mem.available / (1024**3), 2),
        "memory_total_gb": round(mem.total / (1024**3), 2),
        "memory_used_pct": mem.percent,
        "disk_available_gb": round(disk.free / (1024**3), 2),
        "disk_total_gb": round(disk.total / (1024**3), 2),
        "registered_tool_count": len(local_tools),
        "registered_tools": local_tools,
    }
