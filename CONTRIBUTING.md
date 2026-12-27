# Contributing to Fit4GB

Thanks for helping prove that good AI software can run on old hardware.

## Submit a leaderboard result

The leaderboard at https://fit4gb.moinulstudio.xyz lists real, measured
peak-RAM results. Honest numbers only — every entry must come from an
actual `fit4gb check` run on the machine you name.

1. Measure your app:
   ```bash
   fit4gb check --budget 4GB --json report.json -- <your start command>
   ```
   For a long-running server, measure a bounded smoke run
   (`--timeout 30` plus a command that starts, serves one request, exits)
   and say so in the entry's `notes`.
2. Add an entry to `data/results.json` (keep the same schema):
   ```json
   {
     "app": "your-app",
     "command": "python app.py --smoke-test",
     "budget_bytes": 4294967296,
     "peak_bytes": 1234567890,
     "peak_human": "1.15 GB",
     "status": "pass",
     "wall_seconds": 4.2,
     "machine": {
       "cpu": "Intel i5-3230M @ 2.60GHz",
       "ram": "4 GB",
       "os": "Windows 10 64-bit"
     },
     "seed": false,
     "date": "2026-12-28",
     "submitted_by": "your-github-username",
     "notes": ""
   }
   ```
   Copy `peak_bytes`, `peak_human`, `status` and `wall_seconds` from
   your `report.json` exactly — do not round them into nicer numbers.
3. Also add the same entry to the embedded `RESULTS` data in
   `site/index.html` (the site is a single static file with no external
   requests, so the data lives in both places).
4. Open a pull request. Entries measured on genuinely old/low-RAM
   hardware are especially welcome — that is the whole point.

## Code contributions

- Stdlib-only core: Fit4GB itself must stay lightweight enough for the
  machines it targets. No new required dependencies.
- Run the tests before opening a PR:
  ```bash
  python -m unittest discover -s tests -v
  ```
- Every number in the README/site must be measured and labelled with the
  machine it was measured on. Never invent a benchmark.
- Windows measurement code is best-effort (ctypes/psapi, or psutil if
  present) — Windows testers and fixes are very welcome.

## Licence

By contributing you agree your work is released under the MIT licence.
