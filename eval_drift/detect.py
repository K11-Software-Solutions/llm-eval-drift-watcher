"""Drift detection: compare the latest release against a baseline, per metric."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from statistics import mean
from typing import Any

import yaml

from .history import Run

STATUS_ORDER = {"ok": 0, "new": 0, "warn": 1, "fail": 2}

DEFAULT_RULE: dict[str, Any] = {
    "direction": "higher",
    "warn_drop_pct": 3.0,
    "fail_drop_pct": 8.0,
}


@dataclass
class MetricResult:
    name: str
    status: str  # ok | warn | fail | new
    current: float
    baseline: float | None
    delta: float | None  # current - baseline (raw)
    degradation_pct: float | None  # >0 means worse, in percent of baseline
    direction: str
    reasons: list[str] = field(default_factory=list)
    series: list[tuple[str, float]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "status": self.status,
            "current": self.current,
            "baseline": self.baseline,
            "delta": self.delta,
            "degradation_pct": self.degradation_pct,
            "direction": self.direction,
            "reasons": self.reasons,
        }


@dataclass
class DriftReport:
    release: str
    baseline_label: str
    status: str
    metrics: list[MetricResult]
    headline: str
    releases: list[str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "release": self.release,
            "baseline": self.baseline_label,
            "status": self.status,
            "headline": self.headline,
            "releases": self.releases,
            "metrics": [m.to_dict() for m in self.metrics],
        }


def load_config(path: str | Path | None) -> dict[str, Any]:
    if not path:
        return {}
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        raise ValueError(f"{path}: config must be a mapping")
    return data


def _rule_for(name: str, config: dict[str, Any]) -> dict[str, Any]:
    rule = dict(DEFAULT_RULE)
    rule.update(config.get("defaults") or {})
    rule.update((config.get("metrics") or {}).get(name) or {})
    direction = str(rule.get("direction", "higher")).lower()
    if direction not in ("higher", "lower"):
        raise ValueError(f"metric '{name}': direction must be 'higher' or 'lower'")
    rule["direction"] = direction
    return rule


def _baseline_value(name: str, prior: list[Run], mode: str, direction: str) -> tuple[float | None, str]:
    values = [(r.release, r.metrics[name]) for r in prior if name in r.metrics]
    if not values:
        return None, "none"
    mode = (mode or "previous").strip()
    if mode == "previous":
        return values[-1][1], values[-1][0]
    if mode == "best":
        pick = max(values, key=lambda v: v[1]) if direction == "higher" else min(values, key=lambda v: v[1])
        return pick[1], f"best ({pick[0]})"
    if mode.startswith("rolling:"):
        n = int(mode.split(":", 1)[1])
        window = values[-n:]
        return mean(v for _, v in window), f"rolling mean of last {len(window)}"
    if mode.startswith("release:"):
        target = mode.split(":", 1)[1]
        for rel, val in values:
            if rel == target:
                return val, target
        return None, f"{target} (missing)"
    raise ValueError(f"unknown baseline mode '{mode}' (use previous, best, rolling:N or release:NAME)")


def _degradation(current: float, baseline: float, direction: str) -> tuple[float, float]:
    """Return (absolute degradation, percent degradation). Positive = worse."""
    raw = baseline - current if direction == "higher" else current - baseline
    pct = (raw / abs(baseline) * 100.0) if baseline else (0.0 if raw == 0 else float("inf"))
    return raw, pct


def _check_threshold(rule: dict[str, Any], level: str, abs_deg: float, pct_deg: float) -> str | None:
    abs_limit = rule.get(f"{level}_drop")
    pct_limit = rule.get(f"{level}_drop_pct")
    if abs_limit is not None and abs_deg >= float(abs_limit) and abs_deg > 0:
        return f"worse by {abs_deg:.4g} (limit {abs_limit})"
    if pct_limit is not None and pct_deg >= float(pct_limit) and pct_deg > 0:
        return f"{pct_deg:.1f}% worse (limit {pct_limit}%)"
    return None


def _creep(name: str, runs: list[Run], rule: dict[str, Any]) -> str | None:
    """Slow drift: N consecutive small degradations that add up past the warn line."""
    n = int(rule.get("creep_runs", 0) or 0)
    if n < 2:
        return None
    values = [r.metrics[name] for r in runs if name in r.metrics]
    if len(values) < n + 1:
        return None
    window = values[-(n + 1):]
    steps = [_degradation(b, a, rule["direction"])[0] for a, b in zip(window, window[1:])]
    if not all(s > 0 for s in steps):
        return None
    total_abs, total_pct = _degradation(window[-1], window[0], rule["direction"])
    if _check_threshold(rule, "warn", total_abs, total_pct):
        return f"worse in each of the last {n} releases ({total_pct:.1f}% in total)"
    return None


def detect(runs: list[Run], config: dict[str, Any] | None = None) -> DriftReport:
    if not runs:
        raise ValueError("history is empty: record at least one run first")
    config = config or {}
    latest, prior = runs[-1], runs[:-1]
    mode = str(config.get("baseline", "previous"))
    tracked = config.get("track")  # optional allow-list of metric names
    names = [n for n in latest.metrics if not tracked or n in tracked]
    results: list[MetricResult] = []
    baseline_label = "none"

    for name in sorted(names):
        rule = _rule_for(name, config)
        current = latest.metrics[name]
        base, label = _baseline_value(name, prior, mode, rule["direction"])
        if label != "none":
            baseline_label = label if mode == "previous" else mode
        series = [(r.release, r.metrics[name]) for r in runs if name in r.metrics]
        reasons: list[str] = []
        status = "new" if base is None else "ok"
        delta = abs_deg = pct_deg = None
        if base is not None:
            delta = current - base
            abs_deg, pct_deg = _degradation(current, base, rule["direction"])
            fail = _check_threshold(rule, "fail", abs_deg, pct_deg)
            warn = _check_threshold(rule, "warn", abs_deg, pct_deg)
            if fail:
                status, reasons = "fail", [fail]
            elif warn:
                status, reasons = "warn", [warn]
            creep = _creep(name, runs, rule)
            if creep and status == "ok":
                status = "warn"
            if creep:
                reasons.append(creep)
        floor, ceiling = rule.get("min"), rule.get("max")
        if floor is not None and current < float(floor):
            status, reasons = "fail", reasons + [f"below minimum {floor}"]
        if ceiling is not None and current > float(ceiling):
            status, reasons = "fail", reasons + [f"above maximum {ceiling}"]
        results.append(
            MetricResult(
                name=name,
                status=status,
                current=current,
                baseline=base,
                delta=delta,
                degradation_pct=pct_deg,
                direction=rule["direction"],
                reasons=reasons,
                series=series,
            )
        )

    overall = max((m.status for m in results), key=lambda s: STATUS_ORDER[s], default="ok")
    if overall == "new":
        overall = "ok"
    return DriftReport(
        release=latest.release,
        baseline_label=baseline_label,
        status=overall,
        metrics=results,
        headline=headline(latest.release, results),
        releases=[r.release for r in runs],
    )


def headline(release: str, results: list[MetricResult]) -> str:
    worst = [m for m in results if m.degradation_pct is not None]
    worst.sort(key=lambda m: (STATUS_ORDER[m.status], m.degradation_pct or 0), reverse=True)
    if not worst:
        return f"{release}: first recorded run, {len(results)} metrics baselined"
    top = worst[0]
    if top.status in ("warn", "fail") and (top.degradation_pct or 0) > 0:
        return f"{top.name} got {top.degradation_pct:.1f}% worse in {release}"
    best = min(worst, key=lambda m: m.degradation_pct or 0)
    if (best.degradation_pct or 0) < 0:
        return f"{release} holds steady: {best.name} improved {abs(best.degradation_pct):.1f}%"
    return f"{release} holds steady across {len(results)} metrics"
