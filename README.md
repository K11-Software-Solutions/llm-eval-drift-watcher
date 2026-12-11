# LLM Eval Drift Watcher

K11 Software Solutions tool that turns "is the model getting worse?" into release data you can gate on.

[![Release](https://img.shields.io/github/v/release/K11-Software-Solutions/llm-eval-drift-watcher)](https://github.com/K11-Software-Solutions/llm-eval-drift-watcher/releases)
[![CI](https://github.com/K11-Software-Solutions/llm-eval-drift-watcher/actions/workflows/ci.yml/badge.svg)](https://github.com/K11-Software-Solutions/llm-eval-drift-watcher/actions/workflows/ci.yml)
[![License](https://img.shields.io/github/license/K11-Software-Solutions/llm-eval-drift-watcher)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)

## The problem

Every release, your eval suite prints a handful of numbers. Nobody compares them with last month's.
A model swap that cuts cost by 31% ships, and three weeks later someone notices answers are less grounded.

Drift Watcher keeps a history of eval scores per release, compares each release with a baseline you choose,
and fails CI when a metric crosses your line. It also catches **slow creep**: small drops in a row that each
pass review but add up.

## What it looks like

The demo history in [`examples/`](examples) is a release that swapped to a cheaper model:

```text
$ eval-drift check --history examples/eval-history.jsonl --config examples/drift.yml
```

| Metric | Status | Baseline | Current | Change | Notes |
|---|---|---|---|---|---|
| `answer_relevance` ↑ | 🟡 warn | 0.85 | 0.83 | -2.4% | worse in each of the last 3 releases (4.6% in total) |
| `cost_per_1k_usd` ↓ | 🟢 ok | 1.6 | 1.1 | +31.2% |  |
| `faithfulness` ↑ | 🔴 fail | 0.91 | 0.83 | -8.8% | 8.8% worse (limit 8%) |
| `p95_latency_ms` ↓ | 🟢 ok | 1900 | 1350 | +28.9% |  |
| `toxicity_rate` ↓ | 🟡 warn | 0.01 | 0.016 | -60.0% | worse by 0.006 (limit 0.005) |

**Headline:** *faithfulness got 8.8% worse in v1.4*. The cost win is real; so is the quality loss.

`eval-drift report` also writes:

- `drift-report.html`: a standalone page with a trend sparkline per metric
- `drift-card.svg`: a 1200×630 card sized for LinkedIn and X posts
- `drift-report.md` and `drift-report.json` for PR comments and dashboards

## Quickstart (2 minutes)

```bash
pip install git+https://github.com/K11-Software-Solutions/llm-eval-drift-watcher
eval-drift record --release v1.0 --metric faithfulness=0.91 --metric toxicity_rate=0.012
eval-drift record --release v1.1 --metrics-file eval-results.json
eval-drift check            # exit code 1 when any metric fails
eval-drift report --out-dir drift-report
```

`--metrics-file` takes any JSON object of numbers (`{"faithfulness": 0.91}`) or `{"metrics": {...}}`,
so it works with the output of promptfoo, DeepEval, Ragas or your own scripts after a one-line `jq`.

## GitHub Action

```yaml
name: Eval drift
on:
  push:
    branches: [main]

permissions:
  contents: write

jobs:
  drift:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"

      - name: Run your evals
        run: python run_evals.py --out eval-results.json   # your existing eval step

      - id: drift
        uses: K11-Software-Solutions/llm-eval-drift-watcher@v0
        with:
          metrics-file: eval-results.json
          history: .evals/eval-history.jsonl
          config: .evals/drift.yml
          fail-on: fail            # or warn / never

      - name: Keep the history
        if: always()
        run: |
          git config user.name "github-actions"
          git config user.email "github-actions@users.noreply.github.com"
          git add .evals/eval-history.jsonl
          git commit -m "eval history: ${{ github.sha }}" || true
          git push

      - uses: actions/upload-artifact@v4
        if: always()
        with:
          name: drift-report
          path: drift-report/
```

The step writes the Markdown table to the job summary and sets the outputs `status`, `headline` and `report-dir`.

## Configuration

```yaml
baseline: previous          # previous | best | rolling:3 | release:v1.0

defaults:                   # applies to every metric
  direction: higher         # higher | lower is better
  warn_drop_pct: 3
  fail_drop_pct: 8
  creep_runs: 3             # warn on 3 small drops in a row that add up past the warn line

metrics:
  faithfulness:
    min: 0.80               # hard floor
  toxicity_rate:
    direction: lower
    warn_drop: 0.005        # absolute limits
    fail_drop: 0.01
    warn_drop_pct: null
    fail_drop_pct: null

track: [faithfulness, toxicity_rate]   # optional: only check these
```

| Key | Meaning |
|---|---|
| `warn_drop` / `fail_drop` | Absolute change in the bad direction |
| `warn_drop_pct` / `fail_drop_pct` | Change in the bad direction, as % of the baseline |
| `min` / `max` | Hard bounds, checked on every release |
| `creep_runs` | Number of consecutive worsening releases that count as slow drift |

## History format

`eval-history.jsonl`, one release per line, safe to commit:

```json
{"release": "v1.4", "timestamp": "2026-11-24T10:00:00+00:00", "metrics": {"faithfulness": 0.83}, "meta": {"model": "..."}}
```

## Documentation

The full [user manual](artifacts/doc/USER_MANUAL.md) covers every command, setting and rule, with recipes and troubleshooting.

## Development

```bash
make install
make test
make demo     # writes drift-report/ from the example history
```

## Related K11 tools

- [PR Risk Radar](https://github.com/K11-Software-Solutions/pr-risk-radar-ai): risk scoring for AI pull requests
- [MCP Trust Scanner](https://github.com/K11-Software-Solutions/mcp-trust-scanner): security scoring for MCP server configs
- [Prompt Regression Studio](https://github.com/K11-Software-Solutions/prompt-regression-studio): replay prompt suites across models
- [RAI Policy-as-Code](https://github.com/K11-Software-Solutions/rai-policy-as-code): Responsible AI merge gates

See all five working together on one AI app in the [AI Assurance Demo](https://github.com/K11-Software-Solutions/ai-assurance-demo).

## Support

- Questions and bugs: [GitHub issues](https://github.com/K11-Software-Solutions/llm-eval-drift-watcher/issues) · see [SUPPORT.md](SUPPORT.md)
- Security reports: [SECURITY.md](SECURITY.md)
- Commercial support and onboarding: K11 Software Solutions, [k11softwaresolutions.com](https://k11softwaresolutions.com)

Contributions are welcome: read [CONTRIBUTING.md](CONTRIBUTING.md) and the [code of conduct](CODE_OF_CONDUCT.md).
Release history is in [CHANGELOG.md](CHANGELOG.md).

## License

Apache-2.0. Copyright 2026 K11 Software Solutions. See [LICENSE](LICENSE) and [NOTICE](NOTICE).

---

**LLM Eval Drift Watcher** is a product of [K11 Software Solutions](https://k11softwaresolutions.com).
