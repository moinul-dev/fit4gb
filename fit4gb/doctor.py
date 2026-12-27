"""Static RAM-risk scan of a repo/folder. Read-only, stdlib only."""
from __future__ import annotations

import json
import os

from .core import format_bytes

MODEL_EXTS = {".gguf", ".bin", ".safetensors", ".onnx", ".pt", ".pth",
              ".ckpt", ".h5", ".pb", ".tflite", ".mlmodel"}
SKIP_DIRS = {".git", "__pycache__", ".venv", "venv", ".mypy_cache",
             ".pytest_cache", "dist", "build", ".next", "target"}
HEAVY_PY = {
    "torch": ("PyTorch alone can use 1-2 GB RAM once imported.",
              "Use ONNX Runtime / llama.cpp / a quantized GGUF model, or "
              "import torch lazily only for the heavy path."),
    "tensorflow": ("TensorFlow is one of the heaviest Python runtimes.",
                   "Convert the model to TFLite or ONNX and drop TF at "
                   "runtime."),
    "jax": ("JAX pulls a large runtime and preallocates GPU/CPU memory.",
            "Export to ONNX, or cap XLA memory preallocation."),
    "transformers": ("transformers + a model easily exceeds 4 GB with "
                     "fp32 weights.",
                     "Use a quantized model (GGUF Q4 / ONNX int8) and a "
                     "small context window."),
    "diffusers": ("diffusion pipelines need several GB of RAM/VRAM.",
                  "Use a distilled/turbo model, lower resolution, or run "
                  "generation on a server."),
    "opencv-python": ("full OpenCV is heavy for simple image work.",
                      "opencv-python-headless, or Pillow for basic tasks."),
    "pandas": ("pandas loads whole tables into RAM.",
               "Read in chunks, use pyarrow/polars lazy mode, or the csv "
               "module for small jobs."),
}


def _finding(severity, title, detail, suggestion, points):
    return {"severity": severity, "title": title, "detail": detail,
            "suggestion": suggestion, "points": points}


def _dir_size_capped(path, cap_files=20000):
    total, count = 0, 0
    for root, dirs, files in os.walk(path):
        for name in files:
            count += 1
            if count > cap_files:
                return total, True
            try:
                total += os.path.getsize(os.path.join(root, name))
            except OSError:
                pass
    return total, False


def scan(path: str) -> dict:
    path = os.path.abspath(path)
    findings = []
    model_files = []
    large_files = []
    heavy_deps = set()
    electron = False
    docker = False
    node_modules = []

    for root, dirs, files in os.walk(path):
        rel_root = os.path.relpath(root, path)
        keep = []
        for d in dirs:
            if d in SKIP_DIRS:
                continue
            if d == "node_modules":
                node_modules.append(os.path.join(root, d))
                continue
            keep.append(d)
        dirs[:] = keep
        for name in files:
            fpath = os.path.join(root, name)
            rel = os.path.normpath(os.path.join(rel_root, name))
            lower = name.lower()
            ext = os.path.splitext(lower)[1]
            try:
                size = os.path.getsize(fpath)
            except OSError:
                size = 0
            if ext in MODEL_EXTS and size > 1024 * 1024:
                model_files.append((rel, size))
            elif size > 100 * 1024 * 1024:
                large_files.append((rel, size))
            if lower == "package.json":
                try:
                    with open(fpath, encoding="utf-8", errors="ignore") as fh:
                        pkg = json.load(fh)
                    deps = {}
                    for key in ("dependencies", "devDependencies"):
                        if isinstance(pkg.get(key), dict):
                            deps.update(pkg[key])
                    if "electron" in deps:
                        electron = True
                except Exception:
                    pass
            elif lower in ("dockerfile", "docker-compose.yml",
                           "docker-compose.yaml", "compose.yml",
                           "compose.yaml") or lower.startswith("dockerfile."):
                docker = True
            elif lower.startswith("requirements") and lower.endswith(".txt"):
                try:
                    with open(fpath, encoding="utf-8", errors="ignore") as fh:
                        for line in fh:
                            dep = line.strip().lower()
                            for heavy in HEAVY_PY:
                                if dep.startswith(heavy):
                                    heavy_deps.add(heavy)
                except OSError:
                    pass
            elif lower == "pyproject.toml":
                try:
                    with open(fpath, encoding="utf-8", errors="ignore") as fh:
                        text = fh.read().lower()
                    for heavy in HEAVY_PY:
                        if heavy in text:
                            heavy_deps.add(heavy)
                except OSError:
                    pass

    if electron:
        findings.append(_finding(
            "high", "Electron app",
            "Electron ships a whole Chromium browser; idle RAM is "
            "typically 200-500 MB before your code does anything.",
            "Consider Tauri, a native UI, or a plain web app served "
            "locally — often 10-50x lighter.", 3))
    if docker:
        findings.append(_finding(
            "medium", "Docker required",
            "Docker Desktop on Windows/macOS runs a Linux VM that "
            "reserves RAM even when idle — painful on a 4 GB laptop.",
            "Offer a no-Docker install path (single binary / pip / "
            "portable zip) for low-RAM users.", 2))
    for dep in sorted(heavy_deps):
        detail, suggestion = HEAVY_PY[dep]
        findings.append(_finding(
            "high" if dep in ("torch", "tensorflow") else "medium",
            f"Heavy Python dependency: {dep}", detail, suggestion,
            3 if dep in ("torch", "tensorflow") else 2))
    for rel, size in sorted(model_files, key=lambda x: -x[1]):
        if size > 2 * 1024 ** 3:
            sev, pts = "high", 4
        elif size > 500 * 1024 ** 2:
            sev, pts = "medium", 2
        else:
            sev, pts = "low", 1
        findings.append(_finding(
            sev, f"Model file: {rel} ({format_bytes(size)})",
            "Model weights must fit in RAM (plus KV cache / activations "
            "on top) on a 4 GB machine.",
            "Ship a Q4/Q5 quantized version, mmap the weights, and cap "
            "context length; document the minimum RAM honestly.", pts))
    for nm in node_modules:
        size, capped = _dir_size_capped(nm)
        findings.append(_finding(
            "low", f"node_modules present ({format_bytes(size)}"
                   f"{'+' if capped else ''} on disk)",
            "Large dependency trees slow installs and updates on old "
            "laptops and slow internet.",
            "Prune unused deps; ship a built release so users do not "
            "need npm install at all.", 1))
    for rel, size in sorted(large_files, key=lambda x: -x[1])[:5]:
        findings.append(_finding(
            "low", f"Large file: {rel} ({format_bytes(size)})",
            "Large bundled files hurt download size and disk on old "
            "machines.",
            "Download on first run (resumable), or compress/split it.", 1))

    score = sum(f["points"] for f in findings)
    risk = "high" if score >= 6 else "medium" if score >= 3 else "low"
    return {"path": path, "risk": risk, "score": score,
            "findings": findings}


def format_report(result: dict) -> str:
    lines = [f"Fit4GB doctor — {result['path']}",
             f"RAM risk: {result['risk'].upper()} "
             f"(score {result['score']})", ""]
    if not result["findings"]:
        lines.append("No heavy patterns found. This project looks "
                     "lightweight — prove it with:")
        lines.append("  fit4gb check --budget 4GB -- <your start command>")
    for f in result["findings"]:
        lines.append(f"[{f['severity'].upper()}] {f['title']}")
        lines.append(f"  {f['detail']}")
        lines.append(f"  Fix: {f['suggestion']}")
        lines.append("")
    lines.append("Static scan only — real proof is a measured run:")
    lines.append("  fit4gb check --budget 4GB -- <your start command>")
    return "\n".join(lines)
