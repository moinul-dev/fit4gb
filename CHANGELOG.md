# Changelog

## v0.1.0 — 2026-12-28

First release.

- `fit4gb check` — run any command, measure peak RAM of its whole
  process tree against a budget (default 4 GB), kill the tree if it goes
  over budget (protects a 4 GB laptop from freezing), pretty report card,
  optional JSON report and SVG badge. Exit codes: 0 pass, 1 over budget,
  2 command failed/timed out.
- `fit4gb badge` — shields-style SVG badge, green pass / red fail.
- `fit4gb doctor` — static RAM-risk scan (Electron, Docker,
  torch/tensorflow, large model files, node_modules) with concrete
  lighter alternatives.
- `fit4gb info` — this machine's CPU/RAM/OS and which budgets make sense.
- GitHub Action (`uses: moinul-dev/fit4gb@v1`) — RAM budget gate in CI
  with a job-summary report table and `peak-bytes` / `pass` outputs.
- Agent skill `skills/fit4gb-doctor` for Claude Code / Codex.
- Leaderboard site + `data/results.json` with measured seed entries.
- Stdlib-only Python, zero required dependencies.
