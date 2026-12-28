"""Core measurement logic for Fit4GB (stdlib only)."""
from __future__ import annotations

import os
import platform
import re
import signal
import subprocess
import sys
import time
from dataclasses import asdict, dataclass

_UNITS = {
    "b": 1,
    "kb": 1024, "kib": 1024, "k": 1024,
    "mb": 1024 ** 2, "mib": 1024 ** 2, "m": 1024 ** 2,
    "gb": 1024 ** 3, "gib": 1024 ** 3, "g": 1024 ** 3,
    "tb": 1024 ** 4, "tib": 1024 ** 4, "t": 1024 ** 4,
}
_BUDGET_RE = re.compile(r"^\s*([0-9]+(?:\.[0-9]+)?)\s*([a-zA-Z]{0,3})\s*$")


def parse_budget(text) -> int:
    """Parse '512MB', '2GB', '4GiB', '1.5GB' or a plain byte count.

    KB/MB/GB are treated as binary units (1 GB = 1024**3 bytes), matching
    how RAM sizes are quoted. Raises ValueError on bad input.
    """
    if isinstance(text, (int, float)):
        if text <= 0:
            raise ValueError("budget must be positive")
        return int(text)
    m = _BUDGET_RE.match(str(text))
    if not m:
        raise ValueError(f"cannot parse budget: {text!r} (try 512MB, 2GB, 4GiB)")
    value = float(m.group(1))
    unit = m.group(2).lower() or "b"
    if unit not in _UNITS:
        raise ValueError(f"unknown budget unit in {text!r} (try MB, GB, GiB)")
    result = int(value * _UNITS[unit])
    if result <= 0:
        raise ValueError("budget must be positive")
    return result


def format_bytes(n: int) -> str:
    """Human-readable size, e.g. 512 MB, 1.80 GB, 23.4 MB."""
    n = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1024 or unit == "TB":
            if unit == "B":
                return f"{int(n)} B"
            if abs(n) >= 100:
                return f"{n:.0f} {unit}"
            if abs(n) >= 10:
                return f"{n:.1f} {unit}"
            return f"{n:.2f} {unit}"
        n /= 1024
    return f"{n:.2f} TB"  # pragma: no cover


# --------------------------------------------------------------------------
# Process-tree RSS
# --------------------------------------------------------------------------

def _linux_tree_rss(root_pid: int) -> int:
    """Sum VmRSS (bytes) of root_pid and all descendants via /proc."""
    ppid = {}
    try:
        entries = os.listdir("/proc")
    except OSError:
        return 0
    for name in entries:
        if not name.isdigit():
            continue
        try:
            with open(f"/proc/{name}/stat", "rb") as fh:
                data = fh.read()
            # comm is in parens and may contain spaces/parens; fields after
            # the last ')' are: state ppid ...
            rest = data[data.rfind(b")") + 2:].split()
            ppid[int(name)] = int(rest[1])
        except (OSError, ValueError, IndexError):
            continue
    children = {}
    for pid, parent in ppid.items():
        children.setdefault(parent, []).append(pid)
    total = 0
    stack = [root_pid]
    seen = set()
    while stack:
        pid = stack.pop()
        if pid in seen:
            continue
        seen.add(pid)
        stack.extend(children.get(pid, []))
        try:
            with open(f"/proc/{pid}/status") as fh:
                for line in fh:
                    if line.startswith("VmRSS:"):
                        total += int(line.split()[1]) * 1024
                        break
        except (OSError, ValueError, IndexError):
            continue
    return total


def _windows_tree_rss(root_pid: int) -> int:
    """Best-effort Windows process-tree working set.

    Uses psutil if installed, otherwise ctypes + Toolhelp32 snapshot and
    GetProcessMemoryInfo. NOTE: this path is untested on the reference
    laptop (see README honest limits).
    """
    try:
        import psutil  # type: ignore

        total = 0
        proc = psutil.Process(root_pid)
        for p in [proc] + proc.children(recursive=True):
            try:
                total += p.memory_info().rss
            except Exception:
                continue
        return total
    except Exception:
        pass
    try:
        import ctypes
        from ctypes import wintypes

        class PROCESSENTRY32W(ctypes.Structure):
            _fields_ = [
                ("dwSize", wintypes.DWORD),
                ("cntUsage", wintypes.DWORD),
                ("th32ProcessID", wintypes.DWORD),
                # ULONG_PTR: pointer-sized. c_ulong is 32-bit on Windows
                # and would shift every field after it, corrupting the
                # parent-PID map (found on the reference Fujitsu, where
                # a light demo measured 32 KB instead of ~30 MB).
                ("th32DefaultHeapID", ctypes.c_size_t),
                ("th32ModuleID", wintypes.DWORD),
                ("cntThreads", wintypes.DWORD),
                ("th32ParentProcessID", wintypes.DWORD),
                ("pcPriClassBase", ctypes.c_long),
                ("dwFlags", wintypes.DWORD),
                ("szExeFile", wintypes.WCHAR * 260),
            ]

        class PROCESS_MEMORY_COUNTERS_EX(ctypes.Structure):
            _fields_ = [
                ("cb", wintypes.DWORD),
                ("PageFaultCount", wintypes.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t),
                ("PrivateUsage", ctypes.c_size_t),
            ]

        kernel32 = ctypes.windll.kernel32
        psapi = ctypes.windll.psapi
        TH32CS_SNAPPROCESS = 0x00000002
        PROCESS_QUERY_INFORMATION = 0x0400
        PROCESS_VM_READ = 0x0010

        snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
        if snap == -1:
            return 0
        ppid = {}
        try:
            entry = PROCESSENTRY32W()
            entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
            ok = kernel32.Process32FirstW(snap, ctypes.byref(entry))
            while ok:
                ppid[int(entry.th32ProcessID)] = int(entry.th32ParentProcessID)
                ok = kernel32.Process32NextW(snap, ctypes.byref(entry))
        finally:
            kernel32.CloseHandle(snap)

        children = {}
        for pid, parent in ppid.items():
            children.setdefault(parent, []).append(pid)
        total = 0
        stack = [root_pid]
        seen = set()
        while stack:
            pid = stack.pop()
            if pid in seen:
                continue
            seen.add(pid)
            stack.extend(children.get(pid, []))
            handle = kernel32.OpenProcess(
                PROCESS_QUERY_INFORMATION | PROCESS_VM_READ, False, pid)
            if not handle:
                continue
            try:
                counters = PROCESS_MEMORY_COUNTERS_EX()
                counters.cb = ctypes.sizeof(PROCESS_MEMORY_COUNTERS_EX)
                if psapi.GetProcessMemoryInfo(
                        handle, ctypes.byref(counters), counters.cb):
                    # PeakWorkingSetSize is the process's lifetime peak:
                    # it catches spikes between polls and survives the
                    # working set being trimmed. Summing per-process
                    # peaks errs strict, like the shared-pages note.
                    total += max(int(counters.WorkingSetSize),
                                 int(counters.PeakWorkingSetSize))
            finally:
                kernel32.CloseHandle(handle)
        return total
    except Exception:
        return 0


def tree_rss(root_pid: int) -> int:
    if sys.platform.startswith("linux"):
        return _linux_tree_rss(root_pid)
    if sys.platform == "win32":
        return _windows_tree_rss(root_pid)
    # macOS / other: best effort via ps (RSS in KB, whole tree by ppid walk)
    try:
        out = subprocess.check_output(
            ["ps", "-axo", "pid=,ppid=,rss="], text=True, timeout=5)
    except Exception:
        return 0
    ppid, rss = {}, {}
    for line in out.splitlines():
        parts = line.split()
        if len(parts) == 3:
            try:
                pid, parent, kb = (int(x) for x in parts)
            except ValueError:
                continue
            ppid[pid] = parent
            rss[pid] = kb * 1024
    children = {}
    for pid, parent in ppid.items():
        children.setdefault(parent, []).append(pid)
    total, stack, seen = 0, [root_pid], set()
    while stack:
        pid = stack.pop()
        if pid in seen:
            continue
        seen.add(pid)
        total += rss.get(pid, 0)
        stack.extend(children.get(pid, []))
    return total


def _kill_tree(proc: subprocess.Popen) -> None:
    if proc.poll() is not None:
        return
    if sys.platform == "win32":
        try:
            subprocess.run(
                ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                timeout=10)
        except Exception:
            pass
        try:
            proc.kill()
        except Exception:
            pass
        return
    try:
        os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
    except Exception:
        try:
            proc.terminate()
        except Exception:
            pass
    try:
        proc.wait(timeout=2)
        return
    except Exception:
        pass
    try:
        os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


@dataclass
class CheckResult:
    command: list
    budget_bytes: int
    peak_bytes: int
    wall_seconds: float
    exit_code: object  # int or None if killed
    status: str  # pass | over_budget | command_failed | timeout
    killed_for_budget: bool
    headroom_percent: float
    platform: str

    def to_dict(self):
        d = asdict(self)
        d["budget_human"] = format_bytes(self.budget_bytes)
        d["peak_human"] = format_bytes(self.peak_bytes)
        d["wall_seconds"] = round(self.wall_seconds, 3)
        d["headroom_percent"] = round(self.headroom_percent, 1)
        return d

    @property
    def cli_exit_code(self) -> int:
        if self.status == "pass":
            return 0
        if self.status == "over_budget":
            return 1
        return 2


def run_check(command, budget_bytes, timeout=None, kill_on_over=True,
              poll_interval=0.05) -> CheckResult:
    """Run command, poll peak RSS of its whole process tree.

    If peak exceeds budget and kill_on_over is true, the process tree is
    killed immediately (protects a 4 GB laptop from freezing/swapping).
    """
    if not command:
        raise ValueError("no command given")
    kwargs = {}
    if sys.platform == "win32":
        kwargs["creationflags"] = getattr(
            subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    else:
        kwargs["start_new_session"] = True
    start = time.monotonic()
    proc = subprocess.Popen(command, **kwargs)
    peak = 0
    killed = False
    timed_out = False
    try:
        while True:
            rss = tree_rss(proc.pid)
            if rss > peak:
                peak = rss
            if kill_on_over and peak > budget_bytes and proc.poll() is None:
                killed = True
                _kill_tree(proc)
                break
            if proc.poll() is not None:
                # One last sample in case children outlive the parent briefly.
                rss = tree_rss(proc.pid)
                peak = max(peak, rss)
                break
            if timeout is not None and (time.monotonic() - start) > timeout:
                timed_out = True
                _kill_tree(proc)
                break
            time.sleep(poll_interval)
    finally:
        try:
            exit_code = proc.wait(timeout=10)
        except Exception:
            _kill_tree(proc)
            exit_code = proc.wait()
    wall = time.monotonic() - start
    if killed or peak > budget_bytes:
        status = "over_budget"
    elif timed_out:
        status = "timeout"
    elif exit_code != 0:
        status = "command_failed"
    else:
        status = "pass"
    headroom = (100.0 * (budget_bytes - peak) / budget_bytes
                if budget_bytes else 0.0)
    return CheckResult(
        command=list(command),
        budget_bytes=int(budget_bytes),
        peak_bytes=int(peak),
        wall_seconds=wall,
        exit_code=None if killed else exit_code,
        status=status,
        killed_for_budget=killed,
        headroom_percent=headroom,
        platform=platform.platform(),
    )


# --------------------------------------------------------------------------
# Machine info
# --------------------------------------------------------------------------

def total_ram_bytes() -> int:
    if sys.platform.startswith("linux"):
        try:
            with open("/proc/meminfo") as fh:
                for line in fh:
                    if line.startswith("MemTotal:"):
                        return int(line.split()[1]) * 1024
        except Exception:
            pass
    if sys.platform == "win32":
        try:
            import ctypes

            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            stat = MEMORYSTATUSEX()
            stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat))
            return int(stat.ullTotalPhys)
        except Exception:
            pass
    try:
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    except Exception:
        return 0


def cpu_name() -> str:
    if sys.platform.startswith("linux"):
        try:
            with open("/proc/cpuinfo") as fh:
                for line in fh:
                    if line.startswith("model name"):
                        return line.split(":", 1)[1].strip()
        except Exception:
            pass
    if sys.platform == "win32":
        try:
            import winreg

            with winreg.OpenKey(
                    winreg.HKEY_LOCAL_MACHINE,
                    r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
                name, _ = winreg.QueryValueEx(key, "ProcessorNameString")
                if name and name.strip():
                    return name.strip()
        except Exception:
            pass
    return (os.environ.get("PROCESSOR_IDENTIFIER")
            or platform.processor() or platform.machine() or "unknown")


def machine_info() -> dict:
    ram = total_ram_bytes()
    budgets = []
    for label in ("512MB", "1GB", "2GB", "4GB", "8GB"):
        b = parse_budget(label)
        budgets.append({
            "budget": label,
            "bytes": b,
            "fits_this_machine": bool(ram and b <= ram),
            "note": ("comfortable" if ram and b <= ram * 0.5 else
                     "tight: OS + browser also need RAM"
                     if ram and b <= ram else
                     "more than this machine has"),
        })
    return {
        "os": platform.platform(),
        "python": platform.python_version(),
        "cpu": cpu_name(),
        "cpu_count": os.cpu_count(),
        "total_ram_bytes": ram,
        "total_ram_human": format_bytes(ram) if ram else "unknown",
        "budgets": budgets,
    }
