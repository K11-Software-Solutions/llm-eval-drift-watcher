import json

import pytest

from eval_drift.cli import main
from eval_drift.detect import detect
from eval_drift.history import Run, append_run, load_history
from eval_drift.report import to_card_svg, to_html, to_markdown


def runs(*values, name="acc"):
    return [Run(release=f"v{i}", metrics={name: v}) for i, v in enumerate(values)]


def test_first_run_is_baselined_not_failed():
    report = detect(runs(0.9))
    assert report.status == "ok"
    assert report.metrics[0].status == "new"


def test_percent_thresholds_higher_is_better():
    cfg = {"defaults": {"warn_drop_pct": 3, "fail_drop_pct": 8}}
    assert detect(runs(0.90, 0.89), cfg).status == "ok"
    assert detect(runs(0.90, 0.86), cfg).status == "warn"
    assert detect(runs(0.90, 0.80), cfg).status == "fail"


def test_improvement_never_flags():
    assert detect(runs(0.80, 0.95)).status == "ok"


def test_lower_is_better_with_absolute_limits():
    cfg = {"metrics": {"tox": {"direction": "lower", "warn_drop": 0.005, "fail_drop": 0.01,
                               "warn_drop_pct": None, "fail_drop_pct": None}}}
    assert detect(runs(0.010, 0.012, name="tox"), cfg).status == "ok"
    assert detect(runs(0.010, 0.016, name="tox"), cfg).status == "warn"
    assert detect(runs(0.010, 0.021, name="tox"), cfg).status == "fail"
    assert detect(runs(0.020, 0.001, name="tox"), cfg).status == "ok"


def test_hard_floor_fails_even_without_drop():
    cfg = {"metrics": {"acc": {"min": 0.9}}}
    report = detect(runs(0.85, 0.85), cfg)
    assert report.status == "fail"
    assert "below minimum" in report.metrics[0].reasons[0]


def test_slow_creep_is_caught():
    cfg = {"defaults": {"warn_drop_pct": 3, "fail_drop_pct": 8, "creep_runs": 3}}
    # each step is ~1.1%, under the 3% line, but 3.3% in total
    report = detect(runs(0.900, 0.890, 0.880, 0.870), cfg)
    assert report.status == "warn"
    assert "each of the last 3" in report.metrics[0].reasons[0]


@pytest.mark.parametrize("mode,expected", [("previous", 0.80), ("best", 0.95), ("rolling:2", 0.875),
                                           ("release:v0", 0.90)])
def test_baseline_modes(mode, expected):
    report = detect(runs(0.90, 0.95, 0.80, 0.80), {"baseline": mode})
    assert report.metrics[0].baseline == pytest.approx(expected)


def test_history_roundtrip_and_duplicate_guard(tmp_path):
    path = tmp_path / "h.jsonl"
    append_run(path, Run("v1", {"acc": 0.9}))
    with pytest.raises(ValueError):
        append_run(path, Run("v1", {"acc": 0.8}))
    append_run(path, Run("v1", {"acc": 0.8}), replace=True)
    loaded = load_history(path)
    assert [r.metrics["acc"] for r in loaded] == [0.8]
    assert loaded[0].timestamp


def test_renderers_escape_and_include_metrics():
    report = detect(runs(0.9, 0.7, name="<script>"))
    html = to_html(report)
    assert "<script>" not in html.split("<body>")[1]
    assert "&lt;script&gt;" in html
    assert "fail" in to_markdown(report)
    assert to_card_svg(report).startswith("<svg")


def test_cli_record_check_report(tmp_path, capsys):
    hist = tmp_path / "h.jsonl"
    metrics = tmp_path / "m.json"
    metrics.write_text(json.dumps({"metrics": {"acc": 0.9, "label": "x"}}))
    assert main(["record", "--history", str(hist), "--release", "v1", "--metrics-file", str(metrics)]) == 0
    assert main(["record", "--history", str(hist), "--release", "v2", "--metric", "acc=0.5"]) == 0
    assert main(["check", "--history", str(hist), "--format", "json"]) == 1
    out = json.loads(capsys.readouterr().out.split("\n", 2)[2])
    assert out["status"] == "fail"
    assert main(["check", "--history", str(hist), "--fail-on", "never"]) == 0
    assert main(["report", "--history", str(hist), "--out-dir", str(tmp_path / "r"), "--fail-on", "never"]) == 0
    assert (tmp_path / "r" / "drift-card.svg").exists()


def test_cli_reports_bad_input_with_exit_2(tmp_path):
    assert main(["check", "--history", str(tmp_path / "missing.jsonl")]) == 2


def test_demo_history_tells_the_story():
    from pathlib import Path
    from eval_drift.detect import load_config
    root = Path(__file__).resolve().parents[1] / "examples"
    report = detect(load_history(root / "eval-history.jsonl"), load_config(root / "drift.yml"))
    by_name = {m.name: m for m in report.metrics}
    assert report.status == "fail"
    assert by_name["faithfulness"].status == "fail"
    assert by_name["cost_per_1k_usd"].status == "ok"
