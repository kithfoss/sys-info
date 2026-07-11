# NOTES.md — sys-info build log

## 2026-06-30 — Initial build

**Scope:** Week 21 tool. Single-command system snapshot; Linux only, stdlib only.

**Design choices:**

- Reads `/proc` directly rather than shelling out to `free`, `df`, `uptime` etc. — faster, no subprocess cost, more portable across distros.
- Disk filter uses an explicit deny-list of pseudo-filesystem types. `squashfs` (snap), `tmpfs`, `proc`, `sysfs`, `cgroup`, `devtmpfs`, etc. are excluded. Real devices (ext4, vfat, xfs, btrfs, ntfs) pass through without needing to enumerate them.
- CPU core count: reads `cpu cores` per physical ID, sums unique physical sockets. Fallback to logical count if `cpu cores` or `physical id` are absent (common in VMs/containers).
- Memory "used" = MemTotal − MemAvailable (not MemFree). MemAvailable accounts for reclaimable page cache; this is what `free -h` shows as "used" in modern kernels.
- Bar chart is 20 chars wide, each block = 5%.

**Tests:** 26 passing. Cover all parsing functions with synthetic /proc fixtures, render output, JSON structure, disk filter logic, and error handling (PermissionError on statvfs).

**What works:** All fields correct on Aether (AMD, NVMe, Ubuntu 24.04). JSON valid. Install script tested.

**What's missing:**
- Network interface snapshot (eth0/wlan0 tx/rx) — not in scope for this week.
- Temperature sensors — `/sys/class/thermal/` varies wildly by hardware; not reliable without lm-sensors.
- No `--watch` interval mode — could be a v0.2 feature.

**Ships:** Friday (2026-07-04) with portcheck, proc-tree, path-check, cfg-validate, when gh auth clears.
