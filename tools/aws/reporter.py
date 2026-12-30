from __future__ import annotations
import json
from datetime import datetime as dt, timezone
from pathlib import Path
from typing import Any

class Reporter:
    def __init__(self) -> None:
        self.results: list[dict[str, Any]] = []
    
    def add(self, resource: str, status: str, message: str, details: dict[str, Any] | None = None) -> None:
        self.results.append({"resource": resource, "status": status, "message": message, "details": details or {}})
    
    @property
    def summary(self) -> str:
        if any(item["status"] == "error" for item in self.results):
            return "failure"
        if any(item["status"] in {"drift", "changed", "warning"} for item in self.results):
            return "partial_success"
        return "success"
    
    def document(self, project: str, environment: str, mode: str) -> dict[str, Any]:
        return {"timestamp": dt.now(timezone.utc).isoformat(), "project": project,
                "environment": environment, "mode": mode, "status": self.summary, 
                "results": self.results}
    
    def write(self, path: str | Path, project: str, environment: str, mode: str) -> None:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(self.document(project, environment, mode), indent=2), encoding="utf-8")