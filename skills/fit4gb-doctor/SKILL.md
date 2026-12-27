---
name: fit4gb-doctor
description: "Use when an app must run on a low-RAM machine (4 GB laptop, old PC, small VPS), when the user asks how much RAM an app/model uses, wants a RAM budget enforced in CI, or wants concrete ways to cut memory use. Measures real peak RAM with Fit4GB and verifies every fix by re-running."
---

# Fit4GB Doctor

Goal: prove — with a measured number, never a guess — that an app runs
within a RAM budget (default 4 GB, the reference machine is a 13-year-old
Fujitsu laptop: Intel i5-3230M, 4 GB RAM, Intel HD Graphics 4000, no GPU),
and cut RAM until it does.

## Workflow

1. **Measure first.** Install/run Fit4GB (stdlib-only Python, no deps):
   - From a checkout: `python -m fit4gb check --budget 4GB -- <start command>`
   - Or `pip install fit4gb` then `fit4gb check --budget 4GB -- <cmd>`
   - Add `--json report.json` for machine-readable output and
     `--badge fit4gb-badge.svg` for a README badge.
   - Exit codes: `0` pass, `1` over budget (process tree is killed by
     default to protect the machine; `--no-kill` disables that),
     `2` command failed/timed out.
   - For a long-running server, wrap a bounded smoke run, e.g.
     `--timeout 30` with a command that starts, serves one request, exits.
2. **Static scan** when there is nothing runnable yet, or to explain a
   failing measurement: `fit4gb doctor <path>` flags Electron, Docker,
   torch/tensorflow, large model files (`.gguf`, `.safetensors`, `.onnx`),
   `node_modules`, and rates RAM risk low/medium/high with a lighter
   alternative per finding.
3. **Fix, one change at a time, then re-measure.** Never claim a saving
   you did not measure. Concrete levers, biggest first:
   - **Model**: quantize (GGUF Q4_K_M/Q5, ONNX int8), smaller model,
     mmap weights, cap context length / KV cache, batch size 1.
   - **Runtime**: drop Electron for Tauri/native/web UI; drop Docker
     Desktop for a portable binary; torch → ONNX Runtime / llama.cpp;
     import heavy libraries lazily.
   - **Workers/parallelism**: cap worker processes and threads
     (each worker duplicates RAM), stream instead of loading whole
     files/tables into memory, read in chunks.
   - **Caches**: bound every cache (size + TTL); free model/session
     objects between requests on small machines.
4. **Lock it in CI** so RAM cannot creep back:
   ```yaml
   - uses: moinul-dev/fit4gb@v1
     with:
       command: python app.py --smoke-test
       budget: 4GB
   ```
   The job fails when peak RAM exceeds the budget and writes a report
   table to the job summary. Outputs: `peak-bytes`, `pass`.
5. **Report honestly**: state the measured peak, budget, machine it was
   measured on, and polling limits (RSS is polled, so microsecond spikes
   can be missed; shared pages may be double-counted across processes).
   Never invent a number, and never claim a result was measured on
   hardware it was not measured on.

## Rules

- A fix is done only when a re-run of `fit4gb check` passes the budget.
- Prefer the smallest change that passes; do not rewrite the stack
  unless the measurement says you must.
- If the app cannot fit, say so plainly with the measured peak and the
  smallest budget that would pass.
