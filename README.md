# sys-info

Single-command system snapshot: CPU, memory, disk, uptime, and load in one screen.

## Usage

```
sys-info           # human-readable summary
sys-info --json    # machine-readable JSON for scripting
```

## Example output

```
sys-info — Aether
────────────────────────────────────────────────────────
  Host:      Aether
  OS:        Linux 6.17.0-19-generic (x86_64)
  Uptime:    23d 18h 2m

  CPU:       AMD PRO A12-9800E R7 (4 cores)
  Load:      1.65 / 1.32 / 0.98  (1m / 5m / 15m)

  Memory:    5.0 GB used / 14.6 GB total (34%)
  Swap:      2.1 GB used / 8.0 GB total (26%)

  Disks:
    /                      106.6 GB  [████████████████░░░░]  80%
    /boot/efi              356.0 MB  [█████░░░░░░░░░░░░░░░]  29%
```

## Install

```bash
bash install.sh
```

Copies `sys_info.py` to `~/.local/bin/sys-info` and makes it executable.

## Requirements

- Python 3.8+
- Linux (reads `/proc/cpuinfo`, `/proc/meminfo`, `/proc/loadavg`, `/proc/uptime`, `/proc/mounts`)
- No external dependencies

## Limitations

- Linux only. `/proc` is not available on macOS or Windows.
- Disk list shows only real filesystems (ext4, btrfs, vfat, xfs, etc.). Snap mounts, tmpfs, and pseudo-filesystems are excluded.
- CPU core count comes from `cpu cores` in `/proc/cpuinfo`. On some VMs this field is absent; the tool falls back to logical processor count.

## Earn model

Free.
