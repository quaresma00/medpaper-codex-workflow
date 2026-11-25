"""Bounded execution measurements, separate from scientific validation evidence."""
from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from time import perf_counter

from .readiness import atomic_json

REL = ".wf/last_check_timing.json"


class CheckTiming:
    def __init__(self, project, operation):
        self.project, self.operation = Path(project), operation
        self.started = perf_counter()
        self.rows = []

    def start(self, stage, check):
        print(f"Checking {stage}/{check}", file=sys.stderr, flush=True)
        return perf_counter()

    def end(self, stage, check, started, result, reused=False):
        self.rows.append({"stage": stage, "check": check, "seconds": round(perf_counter()-started, 6),
                          "ok": result.ok, "reused": reused})

    def save(self):
        atomic_json(self.project / REL, {"operation": self.operation,
                    "at": datetime.now(timezone.utc).isoformat(),
                    "seconds": round(perf_counter()-self.started, 6), "checks": self.rows})


def report(project, limit=10):
    """Read existing counters only. No source/data reads, reruns or status approvals."""
    project = Path(project)
    file = project / REL
    validation = json.loads(file.read_text(encoding="utf-8")) if file.is_file() else {}
    processes, incomplete = [], []
    directory = project / ".wf/processes"
    for file in directory.glob("*.json"):
        try:
            row = json.loads(file.read_text(encoding="utf-8"))
            item = {k: row.get(k) for k in ("job", "operation", "stage", "status", "duration_seconds", "started_at")}
            if isinstance(item["duration_seconds"], (int, float)):
                processes.append(item)
            else:
                incomplete.append(item)
        except (OSError, ValueError, TypeError, AttributeError):
            incomplete.append({"job": file.stem, "status": "unreadable measurement"})
    return {"last_validation": {k: v for k, v in validation.items() if k != "checks"},
            "slow_checks": sorted(validation.get("checks", []), key=lambda r: r["seconds"], reverse=True)[:limit],
            "slow_processes": sorted(processes, key=lambda r: r["duration_seconds"], reverse=True)[:limit],
            "pending_or_interrupted": incomplete[:limit], "unmeasured_count": len(incomplete),
            "note": "Measured local execution only; no estimate of model tokens or human review time. Running records may represent interrupted jobs; no process is killed."}
