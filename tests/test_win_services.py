import importlib.util
import os
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from service_load import ServiceLoadMonitor
from service_manager import WindowsServiceManager
from service_sorter import ServiceSorter


def _load_tui_module():
    spec = importlib.util.spec_from_file_location(
        "win_services_tui",
        os.path.join(ROOT_DIR, "win-services-tui.py"),
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestServiceSorter(unittest.TestCase):
    def test_cycle_mode_wraps(self):
        sorter = ServiceSorter("Name")
        self.assertEqual(sorter.cycle_mode(), "Running")
        self.assertEqual(sorter.cycle_mode(), "Startup-type")
        self.assertEqual(sorter.cycle_mode(), "Name")

    def test_sort_by_name_running_and_startup_type(self):
        services = [
            {"name": "zeta", "state": "Stopped", "mode": "Disabled", "load_rank": None},
            {"name": "alpha", "state": "Running", "mode": "Manual", "load_rank": 10.0},
            {"name": "beta", "state": "Running", "mode": "Automatic", "load_rank": 50.0},
        ]
        sorter = ServiceSorter()

        by_name = [s["name"] for s in sorter.sort(services, "Name")]
        self.assertEqual(by_name, ["alpha", "beta", "zeta"])

        by_running = [s["name"] for s in sorter.sort(services, "Running")]
        self.assertEqual(by_running, ["beta", "alpha", "zeta"])

        by_mode = [s["name"] for s in sorter.sort(services, "Startup-type")]
        self.assertEqual(by_mode, ["beta", "alpha", "zeta"])


class TestServiceLoadMonitor(unittest.TestCase):
    def test_collect_process_metrics_prorates_shared_svchost(self):
        monitor = ServiceLoadMonitor()
        proc = MagicMock()
        proc.memory_info.return_value = SimpleNamespace(rss=40 * 1024 * 1024)
        proc.memory_percent.return_value = 8.0
        proc.cpu_times.return_value = SimpleNamespace(user=10.0, system=2.0)
        proc.create_time.return_value = 900.0
        proc.num_threads.return_value = 12
        proc.io_counters.return_value = SimpleNamespace(read_bytes=1000, write_bytes=3000)
        proc.connections.return_value = [1, 2, 3, 4, 5, 6, 7, 8]
        proc.nice.return_value = 32

        m = monitor._collect_process_metrics(proc, pid=4242, shared_count=4, now=1000.0)
        self.assertEqual(m["pid"], 4242)
        self.assertEqual(m["shared_count"], 4)
        self.assertAlmostEqual(m["mem_mb"], 10.0)
        self.assertAlmostEqual(m["memory_percent"], 2.0)
        self.assertEqual(m["threads"], 3)
        self.assertEqual(m["io_bytes"], 1000)
        self.assertEqual(m["conns"], 2)
        self.assertEqual(m["nice"], "NORMAL")

    def test_attach_load_to_services(self):
        monitor = ServiceLoadMonitor()
        monitor._cached_metrics = {
            "wuauserv": {
                "mem_mb": 25.5,
                "badge": "MEM: 26 MB",
            }
        }
        services = [
            {"name": "wuauserv", "state": "Running"},
            {"name": "Spooler", "state": "Stopped"},
        ]
        monitor.attach_load_to_services(services, force_refresh=False)
        self.assertEqual(services[0]["load_rank"], 25.5)
        self.assertEqual(services[0]["metric_badge"], "MEM: 26 MB")
        self.assertIsNone(services[1]["metrics"])
        self.assertEqual(services[1]["metric_badge"], "")


class TestWindowsServiceManager(unittest.TestCase):
    def test_parse_service_inventory_normalizes_modes(self):
        raw = [
            {"Name": "SvcA", "DisplayName": "A", "Description": "Line1\nLine2", "State": "Running", "StartMode": "Auto", "Deps": "RpcSs"},
            {"Name": "SvcB", "DisplayName": "B", "Description": None, "State": "Stopped", "StartMode": "Delayed", "Deps": ""},
            {"Name": "SvcC", "DisplayName": "C", "Description": "", "State": "Stopped", "StartMode": "Boot", "Deps": ""},
        ]
        parsed = WindowsServiceManager.parse_service_inventory(raw)
        self.assertEqual(parsed[0]["mode"], "Automatic")
        self.assertEqual(parsed[0]["desc"], "Line1 Line2")
        self.assertEqual(parsed[1]["mode"], "Delayed")
        self.assertEqual(parsed[1]["desc"], "B")
        self.assertEqual(parsed[2]["mode"], "Boot/System")

    @patch("service_manager.subprocess.check_call")
    def test_set_startup_mode_and_run_state(self, mock_call):
        mgr = WindowsServiceManager()
        mgr.set_startup_mode("Spooler", "Delayed", timeout=10)
        mgr.set_run_state("Spooler", "start", timeout=30)
        self.assertEqual(mock_call.call_count, 2)
        with self.assertRaises(ValueError):
            mgr.set_run_state("Spooler", "restart")


class TestServicesTUIState(unittest.TestCase):
    def test_tier_filter_and_search_matching(self):
        mod = _load_tui_module()
        tui = mod.ServicesTUI()
        tui.services = [
            {"name": "EventLog", "desc": "Windows Event Log", "state": "Running", "mode": "Automatic", "dependencies": ""},
            {"name": "XblAuthManager", "desc": "Xbox Live Auth", "state": "Stopped", "mode": "Manual", "dependencies": ""},
        ]
        tui._rebuild_view()
        self.assertEqual(len(tui._view), 2)

        tui._cycle_tier_filter()  # Tier 1 (Core OS)
        self.assertEqual([s["name"] for s in tui._view], ["EventLog"])

        tui.search_query = "event"
        self.assertTrue(tui._matches_query(tui._view[0]))
        tui.search_query = "xbox"
        self.assertFalse(tui._matches_query(tui._view[0]))

    def test_boot_system_guard(self):
        mod = _load_tui_module()
        tui = mod.ServicesTUI()
        srv = {"name": "CoreDrv", "mode": "Boot/System"}
        tui.toggle_startup_mode(srv)
        self.assertEqual(srv["mode"], "Boot/System")
        self.assertIn("cannot be reconfigured", tui._status_msg)

    def test_status_bar_width_and_ansi_integrity(self):
        import re
        mod = _load_tui_module()
        tui = mod.ServicesTUI()
        tui.services = [{"name": "EventLog", "state": "Running", "mode": "Automatic"}]
        tui._tier_filter = 1
        tui._pending_op = True
        tui._status_msg = "Starting a very long service operation message"
        out = []
        tui._render_status_bar(out, term_cols=40, total=1, running_count=1)
        ansi_re = re.compile(r"\x1b\[[0-9;]*m")
        self.assertIn("\033[0m", out[0])
        self.assertLessEqual(len(ansi_re.sub("", out[0].rstrip("\n"))), 39)
        self.assertLessEqual(len(ansi_re.sub("", out[1].rstrip("\n"))), 39)

    def test_extended_navigation_keys(self):
        mod = _load_tui_module()
        tui = mod.ServicesTUI()
        tui.services = [{"name": f"Svc{i}"} for i in range(25)]
        tui._rebuild_view()
        with patch.object(mod.msvcrt, "getch", side_effect=[b"Q", b"I", b"O", b"G"]):
            tui._handle_key(b"\xe0")  # PageDown -> 10
            self.assertEqual(tui.selected_idx, 10)
            tui._handle_key(b"\xe0")  # PageUp -> 0
            self.assertEqual(tui.selected_idx, 0)
            tui._handle_key(b"\xe0")  # End -> 24
            self.assertEqual(tui.selected_idx, 24)
            tui._handle_key(b"\xe0")  # Home -> 0
            self.assertEqual(tui.selected_idx, 0)

    def test_load_profile_runs_in_background_and_respects_busy_guard(self):
        mod = _load_tui_module()
        tui = mod.ServicesTUI()
        tui.services = [
            {"name": "Spooler", "mode": "Manual"},
            {"name": "CoreDrv", "mode": "Boot/System"},
        ]
        tui.service_manager = MagicMock()
        tui._load_all_profiles = MagicMock(return_value={
            1: {"saved_at": "2026-12-27 12:00:00", "services": {"Spooler": "Automatic", "CoreDrv": "Disabled"}}
        })

        # Run thread target synchronously in test to verify state transitions deterministically
        threads = []
        with patch.object(mod.threading, "Thread", side_effect=lambda target, daemon: SimpleNamespace(start=lambda: threads.append(target))):
            tui.load_profile(1)
            self.assertTrue(tui._pending_op)
            self.assertEqual(tui._status_msg, "Applying profile 1...")

            # Busy guard blocks overlapping profile load
            tui.load_profile(1)
            self.assertIn("Busy", tui._status_msg)
            self.assertEqual(len(threads), 1)

            threads[0]()

        self.assertFalse(tui._pending_op)
        self.assertEqual(tui.services[0]["mode"], "Automatic")
        self.assertEqual(tui.services[1]["mode"], "Boot/System")
        self.assertIn("1 applied", tui._status_msg)
        self.assertIn("1 skipped (Boot/System)", tui._status_msg)

    def test_run_loop_smoke_search_filter_and_quit(self):
        import io
        mod = _load_tui_module()
        tui = mod.ServicesTUI()
        tui.service_manager = MagicMock()
        tui.service_manager.fetch_services.return_value = [
            {"name": "EventLog", "desc": "Windows Event Log", "state": "Running", "mode": "Automatic", "dependencies": ""},
            {"name": "XblAuthManager", "desc": "Xbox Live Auth", "state": "Stopped", "mode": "Manual", "dependencies": ""},
        ]
        tui.load_monitor = MagicMock()

        keys = [b"/", b"e", b"v", b"\r", b"\x1b", b"t", b"q"]
        with patch.object(mod, "HAS_PSUTIL", True), \
             patch.object(mod.msvcrt, "kbhit", return_value=True), \
             patch.object(mod.msvcrt, "getch", side_effect=keys), \
             patch.object(mod.sys, "stdout", new_callable=io.StringIO) as fake_out:
            tui.run()

        self.assertFalse(tui.search_active)
        self.assertEqual(tui.search_query, "ev")
        self.assertEqual(tui._tier_filter, 1)
        self.assertIn("Services Manager TUI", fake_out.getvalue())


if __name__ == "__main__":
    unittest.main()
