"""Command line: eval-drift record | check | report."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .detect import STATUS_ORDER, detect, load_config
from .history import Run, append_run, load_history, parse_metrics_file
from .report import to_card_svg, to_html, to_markdown


def _parse_inline(pairs: list[str]) -> dict[str, float]:
    out: dict[str, float] = {}
    for pair in pairs:
        if "=" not in pair:
            raise ValueError(f"--metric expects name=value, got '{pair}'")
        k, v = pair.split("=", 1)
        out[k.strip()] = float(v)
    return out


def cmd_record(args: argparse.Namespace) -> int:
    metrics: dict[str, float] = {}
    if args.metrics_file:
        metrics.update(parse_metrics_file(args.metrics_file))
    metrics.update(_parse_inline(args.metric or []))
    if not metrics:
        raise ValueError("give --metrics-file and/or --metric name=value")
    meta = {k: v for k, v in (("commit", args.commit), ("model", args.model)) if v}
    append_run(args.history, Run(release=args.release, metrics=metrics, meta=meta), replace=args.replace)
    print(f"recorded {len(metrics)} metrics for {args.release} in {args.history}")
    return 0


def _exit_code(status: str, fail_on: str) -> int:
    if fail_on == "never":
        return 0
    return 1 if STATUS_ORDER[status] >= STATUS_ORDER[fail_on] else 0


def cmd_check(args: argparse.Namespace) -> int:
    report = detect(load_history(args.history), load_config(args.config))
    if args.format == "json":
        print(json.dumps(report.to_dict(), indent=2))
    else:
        print(to_markdown(report))
    return _exit_code(report.status, args.fail_on)


def cmd_report(args: argparse.Namespace) -> int:
    report = detect(load_history(args.history), load_config(args.config))
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "drift-report.html").write_text(to_html(report), encoding="utf-8")
    (out / "drift-report.md").write_text(to_markdown(report), encoding="utf-8")
    (out / "drift-report.json").write_text(json.dumps(report.to_dict(), indent=2), encoding="utf-8")
    (out / "drift-card.svg").write_text(to_card_svg(report), encoding="utf-8")
    print(f"{report.status.upper()}: {report.headline}")
    print(f"wrote drift-report.html, drift-report.md, drift-report.json, drift-card.svg to {out}")
    return _exit_code(report.status, args.fail_on)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="eval-drift", description="Track LLM eval quality drift across releases.")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    r = sub.add_parser("record", help="append one release's eval metrics to the history file")
    r.add_argument("--history", default="eval-history.jsonl")
    r.add_argument("--release", required=True, help="release name, tag or commit")
    r.add_argument("--metrics-file", help='JSON file: {"accuracy": 0.91, ...}')
    r.add_argument("--metric", action="append", metavar="NAME=VALUE", help="inline metric, repeatable")
    r.add_argument("--commit")
    r.add_argument("--model", help="model id the eval ran against")
    r.add_argument("--replace", action="store_true", help="overwrite an existing run for this release")
    r.set_defaults(func=cmd_record)

    for name, func, helptext in (
        ("check", cmd_check, "compare the latest release to its baseline and print the result"),
        ("report", cmd_report, "write HTML, Markdown, JSON and a shareable SVG card"),
    ):
        c = sub.add_parser(name, help=helptext)
        c.add_argument("--history", default="eval-history.jsonl")
        c.add_argument("--config", help="drift.yml with thresholds per metric")
        c.add_argument("--fail-on", choices=["fail", "warn", "never"], default="fail")
        if name == "check":
            c.add_argument("--format", choices=["markdown", "json"], default="markdown")
        else:
            c.add_argument("--out-dir", default="drift-report")
        c.set_defaults(func=func)
    return p


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (ValueError, OSError) as exc:
        print(f"eval-drift: error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
