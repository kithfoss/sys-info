"""Tests for sys_info.py"""

import importlib
import json
import os
import sys
import unittest
from unittest.mock import patch, MagicMock

# add tool dir to path
sys.path.insert(0, os.path.dirname(__file__))
import sys_info


# ── helpers ──────────────────────────────────────────────────────────────

CPUINFO_SINGLE = """\
processor\t: 0
vendor_id\t: AuthenticAMD
model name\t: AMD Ryzen 5 3600
physical id\t: 0
siblings\t: 12
core id\t\t: 0
cpu cores\t: 6
processor\t: 1
vendor_id\t: AuthenticAMD
model name\t: AMD Ryzen 5 3600
physical id\t: 0
siblings\t: 12
core id\t\t: 1
cpu cores\t: 6
"""

CPUINFO_DUAL = """\
processor\t: 0
model name\t: Intel Xeon Gold
physical id\t: 0
cpu cores\t: 8
processor\t: 1
model name\t: Intel Xeon Gold
physical id\t: 1
cpu cores\t: 8
"""

CPUINFO_NO_PHYSICAL = """\
processor\t: 0
model name\t: Some VPS CPU
processor\t: 1
model name\t: Some VPS CPU
"""

MEMINFO = """\
MemTotal:       16384000 kB
MemFree:         1024000 kB
MemAvailable:    8192000 kB
Buffers:          512000 kB
Cached:          4096000 kB
SwapTotal:       4096000 kB
SwapFree:        2048000 kB
"""

LOADAVG = "1.25 0.75 0.50 2/512 98765\n"

UPTIME_SECONDS = "90061.0 280000.0\n"  # 1d 1h 1m 1s

MOUNTS = """\
/dev/sda1 / ext4 rw,relatime 0 0
/dev/sda2 /home ext4 rw,relatime 0 0
tmpfs /tmp tmpfs rw,nosuid 0 0
proc /proc proc rw 0 0
squashfs /snap/foo/1 squashfs ro 0 0
"""


# ── _cpu_info ─────────────────────────────────────────────────────────────

class TestCpuInfo(unittest.TestCase):

    def _call(self, text):
        with patch("sys_info._read", return_value=text):
            return sys_info._cpu_info()

    def test_single_socket(self):
        model, cores, logical = self._call(CPUINFO_SINGLE)
        self.assertEqual(model, "AMD Ryzen 5 3600")
        self.assertEqual(cores, 6)
        self.assertEqual(logical, 2)

    def test_dual_socket(self):
        model, cores, logical = self._call(CPUINFO_DUAL)
        self.assertEqual(model, "Intel Xeon Gold")
        self.assertEqual(cores, 16)
        self.assertEqual(logical, 2)

    def test_no_physical_id_falls_back_to_logical(self):
        model, cores, logical = self._call(CPUINFO_NO_PHYSICAL)
        self.assertEqual(model, "Some VPS CPU")
        self.assertEqual(logical, 2)
        self.assertEqual(cores, 2)  # fallback = logical


# ── _load ─────────────────────────────────────────────────────────────────

class TestLoad(unittest.TestCase):
    def test_parse(self):
        with patch("sys_info._read", return_value=LOADAVG):
            l1, l5, l15 = sys_info._load()
        self.assertAlmostEqual(l1, 1.25)
        self.assertAlmostEqual(l5, 0.75)
        self.assertAlmostEqual(l15, 0.50)


# ── _memory ───────────────────────────────────────────────────────────────

class TestMemory(unittest.TestCase):
    def test_parse(self):
        with patch("sys_info._read", return_value=MEMINFO):
            total, used, swap_total, swap_used = sys_info._memory()
        self.assertEqual(total, 16384000 * 1024)
        # used = total - available
        self.assertEqual(used, (16384000 - 8192000) * 1024)
        self.assertEqual(swap_total, 4096000 * 1024)
        self.assertEqual(swap_used, (4096000 - 2048000) * 1024)


# ── _uptime ───────────────────────────────────────────────────────────────

class TestUptime(unittest.TestCase):
    def test_over_one_day(self):
        with patch("sys_info._read", return_value=UPTIME_SECONDS):
            d, h, m = sys_info._uptime()
        self.assertEqual(d, 1)
        self.assertEqual(h, 1)
        self.assertEqual(m, 1)

    def test_under_one_day(self):
        with patch("sys_info._read", return_value="3661.0 0.0\n"):
            d, h, m = sys_info._uptime()
        self.assertEqual(d, 0)
        self.assertEqual(h, 1)
        self.assertEqual(m, 1)

    def test_zero(self):
        with patch("sys_info._read", return_value="0.0 0.0\n"):
            d, h, m = sys_info._uptime()
        self.assertEqual(d, 0)
        self.assertEqual(h, 0)
        self.assertEqual(m, 0)


# ── _disks ────────────────────────────────────────────────────────────────

class TestDisks(unittest.TestCase):

    def _statvfs(self, mount):
        # Return a fake statvfs result
        st = MagicMock()
        st.f_blocks = 1000000
        st.f_bfree = 400000
        st.f_frsize = 4096
        return st

    def test_filters_pseudo_fs(self):
        with patch("sys_info._read", return_value=MOUNTS), \
             patch("os.statvfs", side_effect=self._statvfs):
            disks = sys_info._disks()
        mounts = [d["mount"] for d in disks]
        self.assertIn("/", mounts)
        self.assertIn("/home", mounts)
        self.assertNotIn("/tmp", mounts)
        self.assertNotIn("/proc", mounts)
        self.assertNotIn("/snap/foo/1", mounts)

    def test_root_first(self):
        with patch("sys_info._read", return_value=MOUNTS), \
             patch("os.statvfs", side_effect=self._statvfs):
            disks = sys_info._disks()
        self.assertEqual(disks[0]["mount"], "/")

    def test_statvfs_permission_error_skipped(self):
        def bad_statvfs(path):
            if path == "/home":
                raise PermissionError("nope")
            return self._statvfs(path)

        with patch("sys_info._read", return_value=MOUNTS), \
             patch("os.statvfs", side_effect=bad_statvfs):
            disks = sys_info._disks()
        mounts = [d["mount"] for d in disks]
        self.assertNotIn("/home", mounts)


# ── _fmt_bytes ────────────────────────────────────────────────────────────

class TestFmtBytes(unittest.TestCase):
    def test_bytes(self):
        self.assertEqual(sys_info._fmt_bytes(512), "512.0 B")

    def test_kb(self):
        self.assertEqual(sys_info._fmt_bytes(2048), "2.0 KB")

    def test_mb(self):
        self.assertEqual(sys_info._fmt_bytes(5 * 1024 * 1024), "5.0 MB")

    def test_gb(self):
        self.assertEqual(sys_info._fmt_bytes(8 * 1024 ** 3), "8.0 GB")


# ── _pct ──────────────────────────────────────────────────────────────────

class TestPct(unittest.TestCase):
    def test_half(self):
        self.assertEqual(sys_info._pct(512, 1024), 50)

    def test_zero_total(self):
        self.assertEqual(sys_info._pct(0, 0), 0)

    def test_full(self):
        self.assertEqual(sys_info._pct(1024, 1024), 100)


# ── render ────────────────────────────────────────────────────────────────

class TestRender(unittest.TestCase):

    def _fake_data(self, swap_total=0):
        return {
            "host": "testbox",
            "os": "Linux 6.0.0 (x86_64)",
            "uptime": "2d 3h 10m",
            "uptime_seconds": 200000.0,
            "cpu": {"model": "Test CPU", "cores": 4, "logical": 8},
            "load": {"1m": 0.50, "5m": 0.25, "15m": 0.10},
            "memory": {"total": 8 * 1024 ** 3, "used": 4 * 1024 ** 3, "available": 4 * 1024 ** 3},
            "swap": {"total": swap_total, "used": 0},
            "disks": [
                {"mount": "/", "device": "/dev/sda1", "total": 100 * 1024 ** 3, "used": 50 * 1024 ** 3},
            ],
        }

    def test_host_in_header(self):
        out = sys_info.render(self._fake_data())
        self.assertIn("testbox", out)

    def test_cpu_model_present(self):
        out = sys_info.render(self._fake_data())
        self.assertIn("Test CPU", out)

    def test_load_present(self):
        out = sys_info.render(self._fake_data())
        self.assertIn("0.50", out)

    def test_memory_pct(self):
        out = sys_info.render(self._fake_data())
        self.assertIn("50%", out)

    def test_disk_bar(self):
        out = sys_info.render(self._fake_data())
        self.assertIn("/", out)
        self.assertIn("50%", out)
        self.assertIn("█", out)

    def test_no_swap_section_when_zero(self):
        out = sys_info.render(self._fake_data(swap_total=0))
        self.assertNotIn("Swap:", out)

    def test_swap_shown_when_nonzero(self):
        data = self._fake_data(swap_total=4 * 1024 ** 3)
        out = sys_info.render(data)
        self.assertIn("Swap:", out)


# ── JSON output ───────────────────────────────────────────────────────────

class TestJsonOutput(unittest.TestCase):

    def test_json_keys(self):
        with patch("sys_info._read") as mock_read, \
             patch("os.uname") as mock_uname, \
             patch("os.statvfs") as mock_stat:

            def side_read(path):
                if "cpuinfo" in path:
                    return CPUINFO_SINGLE
                if "meminfo" in path:
                    return MEMINFO
                if "loadavg" in path:
                    return LOADAVG
                if "uptime" in path:
                    return UPTIME_SECONDS
                if "mounts" in path:
                    return MOUNTS
                return ""

            mock_read.side_effect = side_read
            mock_uname.return_value = MagicMock(
                nodename="fakehost", release="5.0.0", machine="x86_64"
            )
            st = MagicMock()
            st.f_blocks = 1000000
            st.f_bfree = 400000
            st.f_frsize = 4096
            mock_stat.return_value = st

            data = sys_info.collect()

        self.assertIn("host", data)
        self.assertIn("os", data)
        self.assertIn("cpu", data)
        self.assertIn("load", data)
        self.assertIn("memory", data)
        self.assertIn("swap", data)
        self.assertIn("disks", data)
        self.assertIn("uptime", data)
        self.assertIsInstance(data["load"]["1m"], float)
        self.assertIsInstance(data["memory"]["total"], int)


if __name__ == "__main__":
    unittest.main(verbosity=2)
