"""GitHub Action entry point. Reads INPUT_* env vars set by action.yml."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from .cli import _exit_code
from .detect import detect, load_config
from .history import Run, append_run, load_history, parse_metrics_file
from .report import to_card_svg, to_html, to_markdown


def _env(name: str, default: str = "") -> str:
    return os.environ.get(f"INPUT_{name}", default).strip()


def _set_output(name: str, value: str) -> None:
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(f"{name}={value}\n")


def main() -> int:
    history = _env("HISTORY", "eval-history.jsonl")
    config = _env("CONFIG")
    metrics_file = _env("METRICS_FILE")
    release = _env("RELEASE") or os.environ.get("GITHUB_SHA", "")[:7] or "current"
    out_dir = Path(_env("REPORT_DIR", "drift-report"))
    fail_on = _env("FAIL_ON", "fail")

    if metrics_file:
        append_run(
            history,
            Run(release=release, metrics=parse_metrics_file(metrics_file),
                meta={"commit": os.environ.get("GITHUB_SHA", "")}),
            replace=True,
        )

    report = detect(load_history(history), load_config(config or None))
    out_dir.mkdir(parents=True, exist_ok=True)
    md = to_markdown(report)
    (out_dir / "drift-report.md").write_text(md, encoding="utf-8")
    (out_dir / "drift-report.html").write_text(to_html(report), encoding="utf-8")
    (out_dir / "drift-report.json").write_text(json.dumps(report.to_dict(), indent=2), encoding="utf-8")
    (out_dir / "drift-card.svg").write_text(to_card_svg(report), encoding="utf-8")

    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as fh:
            fh.write(md)

    _set_output("status", report.status)
    _set_output("headline", report.headline.replace("\n", " "))
    _set_output("report-dir", str(out_dir))
    print(md)
    return _exit_code(report.status, fail_on)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError) as exc:
        print(f"::error::eval-drift: {exc}")
        sys.exit(2)
