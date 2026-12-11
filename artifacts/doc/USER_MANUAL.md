# LLM Eval Drift Watcher — User Manual

Version 0.1.0 · K11 Software Solutions

## Contents

1. [What it does](#1-what-it-does)
2. [Installation](#2-installation)
3. [Key ideas](#3-key-ideas)
4. [Getting started in five minutes](#4-getting-started-in-five-minutes)
5. [Command reference](#5-command-reference)
6. [Configuration file (`drift.yml`)](#6-configuration-file-driftyml)
7. [How drift is decided](#7-how-drift-is-decided)
8. [Reports and outputs](#8-reports-and-outputs)
9. [GitHub Action](#9-github-action)
10. [Recipes](#10-recipes)
11. [Troubleshooting](#11-troubleshooting)
12. [FAQ](#12-faq)

---

## 1. What it does

Drift Watcher keeps a history of your evaluation scores, one entry per release. For each new release it
compares every metric with a **baseline** (by default, the release before) and decides whether the metric is
**ok**, **warn** or **fail** according to limits you set. It can:

- stop a CI pipeline when quality drops past your limit,
- spot **slow creep**: small drops in a row that each look harmless but add up,
- write an HTML report with a trend line per metric,
- write a ready-to-post image (`drift-card.svg`, 1200×630) for LinkedIn or X.

It does not run your evals. Run them with any tool you like (promptfoo, DeepEval, Ragas, your own script) and
hand Drift Watcher the resulting numbers.

## 2. Installation

Requires Python 3.10 or newer.

```bash
pip install git+https://github.com/K11-Software-Solutions/llm-eval-drift-watcher
eval-drift --version
```

From a clone:

```bash
git clone https://github.com/K11-Software-Solutions/llm-eval-drift-watcher
cd llm-eval-drift-watcher
pip install -r requirements.txt
python -m eval_drift --version
```

`python -m eval_drift` and `eval-drift` are the same program.

## 3. Key ideas

| Term | Meaning |
|---|---|
| **Run** | One release's eval results: a release name plus a set of numeric metrics. |
| **History** | A JSONL file of runs, oldest first. Default name `eval-history.jsonl`. Commit it to your repo. |
| **Latest run** | The last line of the history. This is the release being judged. |
| **Baseline** | The value the latest run is compared with (previous release, best ever, rolling mean, or a named release). |
| **Direction** | Whether higher or lower is better for a metric. `toxicity_rate` and `p95_latency_ms` are lower-is-better. |
| **Degradation** | How much worse a metric got, in the bad direction. Improvements never raise a warning. |

## 4. Getting started in five minutes

```bash
# 1. Record two releases
eval-drift record --release v1.0 --metric faithfulness=0.91 --metric toxicity_rate=0.012
eval-drift record --release v1.1 --metric faithfulness=0.84 --metric toxicity_rate=0.0115

# 2. Check the latest release (v1.1) against v1.0
eval-drift check
```

With no config file every metric is treated as higher-is-better, with warn at 3% worse and fail at 8% worse.
Faithfulness dropped 7.7%, so it shows **warn**. `toxicity_rate` went down, which the default reads as worse
(4.2% → warn). Fix that with a config file:

```yaml
# drift.yml
metrics:
  toxicity_rate:
    direction: lower
```

```bash
eval-drift check --config drift.yml
eval-drift report --config drift.yml --out-dir drift-report
```

Open `drift-report/drift-report.html` in a browser.

To try the bundled demo (a cheaper model that cut cost but lost faithfulness):

```bash
eval-drift report --history examples/eval-history.jsonl --config examples/drift.yml --fail-on never
```

## 5. Command reference

Every command returns an exit code:

| Code | Meaning |
|---|---|
| `0` | Success, and the status is below the `--fail-on` level |
| `1` | The drift status reached the `--fail-on` level |
| `2` | Bad input: missing or invalid file, empty history, bad config, unknown baseline mode |

### 5.1 `eval-drift record`

Adds one release to the history file.

```bash
eval-drift record --release v1.4 --metrics-file results.json [options]
```

| Option | Default | Description |
|---|---|---|
| `--release NAME` | required | Release name, tag or commit. Must be unique in the history. |
| `--history PATH` | `eval-history.jsonl` | History file. Created if missing (folders too). |
| `--metrics-file PATH` | — | JSON file with the metrics (see below). |
| `--metric NAME=VALUE` | — | One metric inline. Repeat for more. Overrides the same name from `--metrics-file`. |
| `--commit SHA` | — | Stored in the run's `meta` for reference. |
| `--model ID` | — | Model id the eval ran against, stored in `meta`. |
| `--replace` | off | Overwrite an existing run with the same release name. Without it, a duplicate is an error. |

At least one of `--metrics-file` or `--metric` is required. The run is stamped with the current UTC time.

**Accepted metrics file shapes:**

```json
{"faithfulness": 0.91, "toxicity_rate": 0.012}
```

```json
{"metrics": {"faithfulness": 0.91, "toxicity_rate": 0.012}, "run_id": "abc"}
```

```json
{"faithfulness": {"value": 0.91, "stderr": 0.01}}
```

Non-numeric values (strings, booleans, nulls) are skipped. Converting other tools' output is usually one
`jq` line, for example `jq '.results.stats' promptfoo-output.json > results.json`.

### 5.2 `eval-drift check`

Compares the latest run with its baseline and prints the result.

```bash
eval-drift check [--history PATH] [--config drift.yml] [--fail-on fail|warn|never] [--format markdown|json]
```

| Option | Default | Description |
|---|---|---|
| `--history PATH` | `eval-history.jsonl` | History file. |
| `--config PATH` | none | Thresholds file (section 6). Without it, defaults apply. |
| `--fail-on LEVEL` | `fail` | `fail`: exit 1 on fail. `warn`: exit 1 on warn or fail. `never`: always exit 0. |
| `--format` | `markdown` | `markdown` prints a table; `json` prints the full result (section 8.3). |

### 5.3 `eval-drift report`

Same decision as `check`, written to files.

```bash
eval-drift report [--history PATH] [--config drift.yml] [--fail-on LEVEL] [--out-dir drift-report]
```

Writes `drift-report.html`, `drift-report.md`, `drift-report.json` and `drift-card.svg` to `--out-dir`
(default `drift-report`), then prints the status and headline.

## 6. Configuration file (`drift.yml`)

All keys are optional.

```yaml
baseline: previous           # what to compare against (6.1)

defaults:                    # applied to every metric (6.2)
  direction: higher
  warn_drop_pct: 3
  fail_drop_pct: 8
  creep_runs: 3

metrics:                     # per-metric overrides, merged over defaults
  faithfulness:
    min: 0.80
  toxicity_rate:
    direction: lower
    warn_drop: 0.005
    fail_drop: 0.01
    warn_drop_pct: null      # null turns the inherited % limit off
    fail_drop_pct: null

track: [faithfulness, toxicity_rate]   # only check these metrics (6.3)
```

### 6.1 `baseline`

| Value | Compares the latest run with |
|---|---|
| `previous` (default) | The run before it that has this metric |
| `best` | The best value ever recorded (highest, or lowest for lower-is-better) |
| `rolling:N` | The mean of the last N earlier values, e.g. `rolling:3` |
| `release:NAME` | The value from that release, e.g. `release:v1.0` (a fixed reference point) |

If a metric has no earlier value it is marked **new** and never fails, except for `min`/`max` bounds.

### 6.2 Metric rule keys

| Key | Type | Meaning |
|---|---|---|
| `direction` | `higher` \| `lower` | Which way is better. Default `higher`. |
| `warn_drop` | number | Warn when the metric got this much worse, in the metric's own units. |
| `fail_drop` | number | Fail when it got this much worse. |
| `warn_drop_pct` | number | Warn when it got this many percent worse, relative to the baseline. Default `3`. |
| `fail_drop_pct` | number | Fail at this many percent worse. Default `8`. |
| `min` | number | Fail whenever the value is below this, whatever the baseline. |
| `max` | number | Fail whenever the value is above this. |
| `creep_runs` | integer ≥ 2 | Turn on slow-creep detection over this many releases (section 7.3). `0` or unset = off. |

Rule order of precedence: built-in defaults → `defaults:` → `metrics.<name>:`. Setting a key to `null`
removes an inherited limit.

### 6.3 `track`

A list of metric names. When present, other metrics in the history are ignored.

## 7. How drift is decided

### 7.1 Per metric

1. Find the baseline (6.1).
2. Work out how much worse the metric got:
   - higher-is-better: `baseline − current`
   - lower-is-better: `current − baseline`
   - percent: that amount ÷ |baseline| × 100
3. If either the absolute or the percent amount reaches a **fail** limit → `fail`.
   Otherwise, if either reaches a **warn** limit → `warn`. Otherwise `ok`.
4. If slow creep is found and the status is `ok`, it becomes `warn`.
5. If `min` or `max` is broken → `fail`, regardless of the above.

A metric that improved is never flagged by the drop limits.

### 7.2 Overall status

The worst metric status: `fail` > `warn` > `ok`. (`new` counts as `ok`.)

### 7.3 Slow creep

With `creep_runs: 3`, Drift Watcher looks at the last 4 values (3 steps). If the metric got worse at **every**
step and the total change from the first to the last value reaches the **warn** limit, the metric is flagged:
*"worse in each of the last 3 releases (4.6% in total)"*. This catches a 1%-per-release slide that
release-to-release checks miss.

### 7.4 Headline

The one-line summary names the worst-affected metric, e.g. *"faithfulness got 8.8% worse in v1.4"*. When
nothing is flagged it names the biggest improvement or says the release *"holds steady"*.

## 8. Reports and outputs

### 8.1 Markdown (`check`, `drift-report.md`, job summary)

A table with metric, direction (↑/↓), status, baseline, current, change and notes. **Change is positive when
the metric improved**, whichever direction is better.

### 8.2 HTML (`drift-report.html`)

A standalone page (no external files) with the same table plus a trend sparkline per metric. The last point is
coloured by status. Safe to upload as a CI artifact or host anywhere.

### 8.3 JSON (`--format json`, `drift-report.json`)

```json
{
  "release": "v1.4",
  "baseline": "v1.3",
  "status": "fail",
  "headline": "faithfulness got 8.8% worse in v1.4",
  "releases": ["v1.0", "v1.1", "v1.2", "v1.3", "v1.4"],
  "metrics": [
    {"name": "faithfulness", "status": "fail", "current": 0.83, "baseline": 0.91,
     "delta": -0.08, "degradation_pct": 8.79, "direction": "higher",
     "reasons": ["8.8% worse (limit 8%)"]}
  ]
}
```

`degradation_pct` is positive when the metric got worse.

### 8.4 Social card (`drift-card.svg`)

A 1200×630 image with the headline and up to four metrics (flagged metrics first). Most social sites need PNG
or JPG: open the SVG in a browser and take a screenshot, or convert it with any SVG tool
(e.g. `rsvg-convert drift-card.svg -o drift-card.png`).

### 8.5 History file format

One JSON object per line:

```json
{"release": "v1.4", "timestamp": "2026-11-24T10:00:00+00:00", "metrics": {"faithfulness": 0.83}, "meta": {"model": "..."}}
```

Lines starting with `#` and blank lines are ignored. You may edit the file by hand, e.g. to delete a bad run.

## 9. GitHub Action

```yaml
- uses: K11-Software-Solutions/llm-eval-drift-watcher@v0
  with:
    metrics-file: eval-results.json
    history: .evals/eval-history.jsonl
    config: .evals/drift.yml
```

The workflow must set up Python (`actions/setup-python`) before this step.

### 9.1 Inputs

| Input | Default | Description |
|---|---|---|
| `history` | `eval-history.jsonl` | History file. |
| `metrics-file` | `""` | If set, this run's metrics are recorded before checking. A run with the same release name is replaced. |
| `release` | short commit SHA | Release name for the recorded run. |
| `config` | `""` | `drift.yml` path. |
| `report-dir` | `drift-report` | Output folder. |
| `fail-on` | `fail` | `fail`, `warn` or `never`. |

### 9.2 Outputs

| Output | Example |
|---|---|
| `status` | `fail` |
| `headline` | `faithfulness got 8.8% worse in v1.4` |
| `report-dir` | `drift-report` |

The Markdown table is added to the job summary.

### 9.3 Keeping the history between runs

Each CI job starts from a fresh checkout, so the updated history must be saved. Two common options:

- **Commit it back** on `main` (shown in the README). Needs `permissions: contents: write`.
- **Store it outside the repo**, e.g. download it from an artifact or object storage before the step and
  upload it after.

On pull requests, use the history from `main` without saving it, so unmerged branches do not pollute it.

## 10. Recipes

**Gate a pull request against main, without recording it:**

```yaml
- uses: K11-Software-Solutions/llm-eval-drift-watcher@v0
  with:
    metrics-file: eval-results.json
    release: pr-${{ github.event.number }}
    history: .evals/eval-history.jsonl     # committed on main, not pushed back from PRs
    fail-on: fail
```

**Compare every release with a fixed, signed-off baseline:** set `baseline: release:v2.0` in `drift.yml`.

**Only warn, never block (rollout week):** `--fail-on never` (CLI) or `fail-on: never` (Action), and watch the
job summary.

**Post the headline to Slack:** use the `headline` output in your Slack step:
`text: "Eval drift: ${{ steps.drift.outputs.headline }}"`.

**Latency and cost metrics:** set `direction: lower` and wider limits, e.g. `warn_drop_pct: 15`,
`fail_drop_pct: 30`, since these vary more between runs.

## 11. Troubleshooting

| Message | Cause and fix |
|---|---|
| `history is empty: record at least one run first` | The history file is missing or has no runs. Check `--history`. |
| `release 'v1.4' is already recorded (use --replace to overwrite)` | Release names must be unique. Use `--replace` or a new name. |
| `no numeric metrics found` | The metrics file has no numbers at the top level or under `metrics`. |
| `each run needs 'release' and 'metrics'` | A history line was edited by hand and is missing a key. |
| `unknown baseline mode` | `baseline` must be `previous`, `best`, `rolling:N` or `release:NAME`. |
| `direction must be 'higher' or 'lower'` | Typo in `direction`. |
| A lower-is-better metric shows as worse when it fell | Add `direction: lower` for it. |
| Every metric is `new` | Only one run is recorded, or the metric names changed between runs. |
| Emojis look garbled in a Windows terminal | Display only; files are written in UTF-8. Use `chcp 65001` or Windows Terminal. |

## 12. FAQ

**Which eval tools does it work with?** Any tool that can write numbers to JSON.

**Can metrics be added or removed over time?** Yes. A new metric starts as `new`. A metric missing from the
latest run is simply not checked.

**How noisy are LLM evals; won't this flap?** Use percent limits wider than your run-to-run noise, compare
against `rolling:3` to smooth single bad runs, and rely on `creep_runs` for slow trends.

**Does it send data anywhere?** No. It reads and writes local files only.
