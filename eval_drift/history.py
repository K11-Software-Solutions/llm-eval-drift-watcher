"""Eval run history: an append-only JSONL file, one release per line."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


@dataclass
class Run:
    release: str
    metrics: dict[str, float]
    timestamp: str = ""
    meta: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"release": self.release, "timestamp": self.timestamp, "metrics": self.metrics}
        if self.meta:
            out["meta"] = self.meta
        return out


def _coerce_metrics(raw: dict[str, Any]) -> dict[str, float]:
    metrics: dict[str, float] = {}
    for key, value in raw.items():
        if isinstance(value, bool) or value is None:
            continue
        if isinstance(value, (int, float)):
            metrics[str(key)] = float(value)
        elif isinstance(value, dict) and isinstance(value.get("value"), (int, float)):
            metrics[str(key)] = float(value["value"])
    return metrics


def parse_metrics_file(path: str | Path) -> dict[str, float]:
    """Read eval results. Accepts a flat {"metric": 0.9} object or {"metrics": {...}}."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path}: expected a JSON object of metric values")
    if isinstance(data.get("metrics"), dict):
        data = data["metrics"]
    metrics = _coerce_metrics(data)
    if not metrics:
        raise ValueError(f"{path}: no numeric metrics found")
    return metrics


def load_history(path: str | Path) -> list[Run]:
    p = Path(path)
    if not p.exists():
        return []
    runs: list[Run] = []
    for lineno, line in enumerate(p.read_text(encoding="utf-8").splitlines(), start=1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{path}:{lineno}: invalid JSON ({exc.msg})") from exc
        if "release" not in obj or not isinstance(obj.get("metrics"), dict):
            raise ValueError(f"{path}:{lineno}: each run needs 'release' and 'metrics'")
        runs.append(
            Run(
                release=str(obj["release"]),
                metrics=_coerce_metrics(obj["metrics"]),
                timestamp=str(obj.get("timestamp", "")),
                meta=obj.get("meta") or {},
            )
        )
    return runs


def append_run(path: str | Path, run: Run, replace: bool = False) -> None:
    """Append a run. With replace=True an existing run for the same release is overwritten."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    if not run.timestamp:
        run.timestamp = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    runs = load_history(p)
    if any(r.release == run.release for r in runs):
        if not replace:
            raise ValueError(f"release '{run.release}' is already recorded (use --replace to overwrite)")
        runs = [r for r in runs if r.release != run.release]
    runs.append(run)
    p.write_text("".join(json.dumps(r.to_dict(), sort_keys=True) + "\n" for r in runs), encoding="utf-8")
