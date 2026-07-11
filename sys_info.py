#!/usr/bin/env python3
"""sys-info — single-command system snapshot for Linux."""

import argparse
import json
import os
import pathlib
import sys


def _read(path):
    return pathlib.Path(path).read_text()


def _cpu_info():
    lines = _read("/proc/cpuinfo").splitlines()
    model = "Unknown"
    physical_ids = set()
    core_counts = {}
    logical = 0
    for line in lines:
        if line.startswith("processor"):
            logical += 1
        elif line.startswith("model name") and model == "Unknown":
            model = line.split(":", 1)[1].strip()
        elif line.startswith("physical id"):
            pid = line.split(":", 1)[1].strip()
            physical_ids.add(pid)
        elif line.startswith("cpu cores"):
            # last physical id seen maps to this core count
            if physical_ids:
                pid = max(physical_ids)  # current block's physical id
                core_counts[pid] = int(line.split(":", 1)[1].strip())
    physical_cores = sum(core_counts.values()) if core_counts else logical
    return model, physical_cores, logical


def _load():
    parts = _read("/proc/loadavg").split()
    return float(parts[0]), float(parts[1]), float(parts[2])


def _memory():
    data = {}
    for line in _read("/proc/meminfo").splitlines():
        if ":" in line:
            key, val = line.split(":", 1)
            data[key.strip()] = int(val.strip().split()[0])  # kB
    total = data.get("MemTotal", 0) * 1024
    available = data.get("MemAvailable", 0) * 1024
    used = total - available
    swap_total = data.get("SwapTotal", 0) * 1024
    swap_free = data.get("SwapFree", 0) * 1024
    swap_used = swap_total - swap_free
    return total, used, swap_total, swap_used


def _uptime():
    secs = float(_read("/proc/uptime").split()[0])
    days = int(secs // 86400)
    secs %= 86400
    hours = int(secs // 3600)
    secs %= 3600
    mins = int(secs // 60)
    return days, hours, mins


_SKIP_FS = {
    "squashfs", "tmpfs", "devtmpfs", "devpts", "proc", "sysfs",
    "cgroup", "cgroup2", "pstore", "securityfs", "bpf", "tracefs",
    "debugfs", "configfs", "hugetlbfs", "mqueue", "fusectl", "autofs",
    "efivarfs", "overlay", "nsfs", "ramfs", "rpc_pipefs",
}


def _disks():
    disks = []
    seen_devices = set()
    for line in _read("/proc/mounts").splitlines():
        parts = line.split()
        if len(parts) < 3:
            continue
        device, mount, fstype = parts[0], parts[1], parts[2]
        if fstype in _SKIP_FS:
            continue
        if device.startswith("none") or device == "tmpfs":
            continue
        # deduplicate by device (multi-mount same device)
        if device in seen_devices:
            continue
        seen_devices.add(device)
        try:
            st = os.statvfs(mount)
        except (PermissionError, OSError):
            continue
        total = st.f_blocks * st.f_frsize
        free = st.f_bfree * st.f_frsize
        used = total - free
        if total == 0:
            continue
        disks.append({"mount": mount, "device": device, "total": total, "used": used})
    # sort: root first, then alphabetical
    disks.sort(key=lambda d: (d["mount"] != "/", d["mount"]))
    return disks


def _fmt_bytes(n):
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.1f} {unit}"
        n /= 1024


def _pct(used, total):
    if total == 0:
        return 0
    return int(used * 100 / total)


def collect():
    cpu_model, cpu_cores, cpu_logical = _cpu_info()
    load1, load5, load15 = _load()
    mem_total, mem_used, swap_total, swap_used = _memory()
    uptime_d, uptime_h, uptime_m = _uptime()
    u = os.uname()
    disks = _disks()

    uptime_str = ""
    if uptime_d:
        uptime_str += f"{uptime_d}d "
    uptime_str += f"{uptime_h}h {uptime_m}m"

    return {
        "host": u.nodename,
        "os": f"Linux {u.release} ({u.machine})",
        "uptime": uptime_str,
        "uptime_seconds": float(_read("/proc/uptime").split()[0]),
        "cpu": {
            "model": cpu_model,
            "cores": cpu_cores,
            "logical": cpu_logical,
        },
        "load": {"1m": load1, "5m": load5, "15m": load15},
        "memory": {
            "total": mem_total,
            "used": mem_used,
            "available": mem_total - mem_used,
        },
        "swap": {
            "total": swap_total,
            "used": swap_used,
        },
        "disks": disks,
    }


def render(data):
    W = 56
    sep = "─" * W

    def label(k, v):
        return f"  {k:<10} {v}"

    lines = [
        f"sys-info — {data['host']}",
        sep,
        label("Host:", data["host"]),
        label("OS:", data["os"]),
        label("Uptime:", data["uptime"]),
        "",
        label("CPU:", f"{data['cpu']['model']} ({data['cpu']['cores']} cores)"),
        label("Load:", (
            f"{data['load']['1m']:.2f} / {data['load']['5m']:.2f} / {data['load']['15m']:.2f}"
            "  (1m / 5m / 15m)"
        )),
        "",
    ]

    mem = data["memory"]
    mem_pct = _pct(mem["used"], mem["total"])
    lines.append(label("Memory:", (
        f"{_fmt_bytes(mem['used'])} used / {_fmt_bytes(mem['total'])} total ({mem_pct}%)"
    )))

    swap = data["swap"]
    if swap["total"] > 0:
        swap_pct = _pct(swap["used"], swap["total"])
        lines.append(label("Swap:", (
            f"{_fmt_bytes(swap['used'])} used / {_fmt_bytes(swap['total'])} total ({swap_pct}%)"
        )))

    if data["disks"]:
        lines.append("")
        lines.append("  Disks:")
        for d in data["disks"]:
            pct = _pct(d["used"], d["total"])
            bar_filled = int(pct / 5)
            bar = "█" * bar_filled + "░" * (20 - bar_filled)
            lines.append(
                f"    {d['mount']:<20} {_fmt_bytes(d['total']):>10}  "
                f"[{bar}] {pct:>3}%"
            )

    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(
        prog="sys-info",
        description="Single-command system snapshot (CPU, memory, disk, uptime, load).",
    )
    parser.add_argument("--json", action="store_true", help="Output as JSON")
    args = parser.parse_args()

    if not sys.platform.startswith("linux"):
        print("sys-info: Linux only.", file=sys.stderr)
        sys.exit(2)

    data = collect()

    if args.json:
        print(json.dumps(data, indent=2))
    else:
        print(render(data))


if __name__ == "__main__":
    main()
