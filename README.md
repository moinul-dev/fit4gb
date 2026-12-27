<p align="center">
  <img src="assets/banner.svg" alt="Fit4GB — Prove your AI app runs on a 4GB laptop" width="100%">
</p>

<p align="center">
  <a href="https://github.com/moinul-dev/fit4gb/actions/workflows/ci.yml"><img src="https://github.com/moinul-dev/fit4gb/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <img src="https://img.shields.io/badge/licence-MIT-a3e635" alt="MIT licence">
  <img src="https://img.shields.io/badge/python-3.9%2B-a3e635" alt="Python 3.9+">
  <img src="https://img.shields.io/badge/deps-zero-a3e635" alt="Zero dependencies">
</p>

# Fit4GB — Prove your AI app runs on a 4GB laptop

**Does your AI app run on a 4 GB laptop? Prove it.**

Fit4GB runs your app, measures the **real peak RAM of its whole process
tree**, checks it against a budget, and gives you a pass/fail report, a
README badge, and a CI gate — so "lightweight" stops being a claim and
becomes a measured number.

## The story

Fit4GB was built for one specific machine — the reference machine:

| | Reference machine |
|---|---|
| Laptop | Fujitsu, ~13 years old, in Bangladesh |
| CPU | Intel Core i5-3230M @ 2.60 GHz |
| RAM | **4 GB** (3.86 GB usable) |
| Graphics | Intel HD Graphics 4000 — **no GPU** |
| OS | 64-bit Windows |

Billions of students, freelancers and makers have a machine like this.
Most AI tools quietly assume 16–32 GB RAM and a GPU, then freeze or swap
to death on hardware like ours. Fit4GB exists so developers can prove —
in CI, with a number — that their app respects a 4 GB budget, and so
users on old laptops can trust the badge before they download.

> Honest status: v0.1.0 numbers below were measured on a Linux build VM
> (AMD EPYC, 7.81 GB RAM, Python 3.12.3), labelled as such. The run on
> the reference Fujitsu laptop itself is still pending — when it happens,
> its numbers will be added here, labelled with that machine.

## 30-second quickstart

No dependencies. Python 3.9+ standard library only.

```bash
git clone https://github.com/moinul-dev/fit4gb
cd fit4gb

# Measure any command against a 4 GB budget:
python -m fit4gb check --budget 4GB -- python your_app.py

# Try the demos:
python -m fit4gb check --budget 512MB -- python examples/light_demo.py   # passes
python -m fit4gb check --budget 256MB -- python examples/heavy_demo.py 600  # killed over budget
```

Real output from the light demo (measured on the Linux build VM above):

```
+--------------------------------------------------+
| Fit4GB check: PASS ✓                             |
+--------------------------------------------------+
  Command : python3 examples/light_demo.py
  Peak RAM: 30.0 MB of 512 MB budget  [##----------------------------]
  Headroom: 94.1%   Time: 0.72s   Result: within budget
```

And the heavy demo allocating 600 MB against a 256 MB budget — Fit4GB
kills the process tree the moment it crosses the budget, so a small
machine never freezes:

```
| Fit4GB check: FAIL ✗                             |
  Peak RAM: 260 MB of 256 MB budget  [##############################]
  Headroom: -1.7%   Time: 1.19s   Result: over budget (killed to protect the machine)
```

## Commands

### `fit4gb check` — measure peak RAM against a budget

```bash
fit4gb check --budget 4GB [--timeout SEC] [--json report.json] \
             [--badge fit4gb-badge.svg] [--no-kill] -- <command...>
```

- Polls RSS of the **whole process tree** (children included), tracks the peak.
- **Kills the tree when peak exceeds the budget** (default; `--no-kill` to
  only report) — a 4 GB laptop should never swap-freeze because of a test.
- Exit codes: `0` pass · `1` over budget · `2` command failed / timed out.
- Budgets: `512MB`, `2GB`, `4GiB`, `1.5GB`, or plain bytes.
- For a server, measure a bounded smoke run:
  `fit4gb check --budget 4GB --timeout 30 -- python app.py --smoke-test`

### `fit4gb badge` — README proof

```bash
fit4gb badge --peak 1.8GB --budget 4GB -o fit4gb-badge.svg
```

Generates a shields-style SVG: green `Fit4GB ✓ 1.80 GB / 4.00 GB` on
pass, red with ✗ when over. Commit it and add to your README:

```markdown
![Fit4GB](fit4gb-badge.svg)
```

### `fit4gb doctor` — static RAM-risk scan

```bash
fit4gb doctor path/to/your/repo
```

Flags Electron, Docker, torch/tensorflow and other heavy dependencies,
large model files (`.gguf`, `.bin`, `.safetensors`, `.onnx`) with sizes,
and `node_modules` — rates overall RAM risk low/medium/high and gives a
concrete lighter alternative per finding. Read-only, skips `.git`.

Real output on this repo itself (same build VM):

```
RAM risk: LOW (score 0)

No heavy patterns found. This project looks lightweight — prove it with:
  fit4gb check --budget 4GB -- <your start command>
```

### `fit4gb info` — this machine

Shows CPU / RAM / OS and which budgets make sense on the machine you are
standing on.

## GitHub Action — enforce the budget in CI

```yaml
- uses: moinul-dev/fit4gb@v1
  with:
    command: python app.py --smoke-test
    budget: 4GB
```

Inputs: `command` (required), `budget` (default `4GB`), `timeout`,
`python-version`. Outputs: `peak-bytes`, `pass`. The job **fails when
peak RAM exceeds the budget** and writes a report table to the job
summary, so RAM creep is caught in the PR that introduces it.

## Leaderboard

Measured results live at **https://fit4gb.moinulstudio.xyz** and in
[`data/results.json`](data/results.json). Every entry is a real measured
run labelled with the machine it was measured on. Seed entries (the two
demos above, measured on the Linux build VM) are marked `seed`.

Submit your app's result by pull request — see
[CONTRIBUTING.md](CONTRIBUTING.md). Results measured on genuinely old,
low-RAM hardware are especially welcome.

## Agent skill

[`skills/fit4gb-doctor/SKILL.md`](skills/fit4gb-doctor/SKILL.md) teaches
Claude Code / Codex to measure first, fix RAM hotspots (quantize, smaller
model, drop Electron/Docker, cap workers/context), and re-run to verify —
never inventing a measurement.

## Honest limits

- **Polling:** RSS is sampled every 50 ms. A spike shorter than that can
  be missed; the reported peak is a floor, not a mathematical maximum.
- **Shared pages:** RSS summed over a process tree can double-count
  shared library pages. Fit4GB errs on the strict side.
- **Windows:** the measurement path (ctypes/psapi, or psutil if present)
  is implemented but **not yet tested on the reference Fujitsu laptop**.
  The full test suite and self-check demo pass on GitHub's
  windows-latest runners in CI; the Fujitsu run is still pending.
- **RAM only:** Fit4GB measures memory, not CPU, disk, or battery. An app
  can fit in 4 GB and still be slow on a 3rd-gen i5 — measure that too.
- A pass means the measured run fit the budget. Different inputs (longer
  context, bigger files) can use more. Measure your worst realistic case.

## Roadmap

- [ ] Reference-laptop (Fujitsu 4 GB) measured results in the leaderboard
- [ ] Windows measurement verified on real low-RAM hardware
- [ ] `pip install fit4gb` on PyPI
- [ ] Per-process breakdown in the report (who ate the RAM?)
- [ ] Budget presets: `student-laptop` (4 GB), `old-phone` (2 GB),
      `tiny-vps` (512 MB)
- [ ] Leaderboard submissions from real AI tools

## Licence

MIT — see [LICENSE](LICENSE).

---

Built by **Moinul Islam**, [Moinul Studio](https://moinulstudio.xyz) —
from a 4 GB laptop in Bangladesh, for everyone still building on one.
