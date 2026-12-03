"""No-GPU tests for rejecting shared-device contamination, including idle allocations."""
import os
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import gpu_guard as g


def sample(processes=(), util=0):
    return {"time": 0, "compute_processes": [{"pid": p, "name": "foreign"} for p in processes],
            "utilization_percent": util}


class GpuGuardTest(unittest.TestCase):
    def test_idle_allocated_foreign_process_blocks(self):
        guard = g.GpuIsolation(timeout=0)
        with patch.object(g, "snapshot", return_value=sample([99999999])):
            with self.assertRaises(g.GpuIsolationError):
                guard.wait_idle()

    def test_three_consecutive_samples_required(self):
        guard = g.GpuIsolation(samples=3, interval=0)
        samples = [sample(), sample(util=50), sample(), sample(), sample()]
        with patch.object(g, "snapshot", side_effect=samples):
            guard.wait_idle()
        self.assertEqual(len(guard.report["startup_samples"]), 5)

    def test_own_process_allowed_during_measurement(self):
        guard = g.GpuIsolation()
        with patch.object(g, "snapshot", return_value=sample([os.getpid()], 100)):
            guard.observe()
        self.assertFalse(guard.report["foreign_process_events"])
        self.assertEqual(guard.report["monitor_checks"], 1)

    def test_foreign_process_during_measurement_invalidates(self):
        guard = g.GpuIsolation()
        with patch.object(g, "snapshot", return_value=sample([99999999], 100)):
            guard.observe()
            with self.assertRaises(g.GpuIsolationError):
                guard.__exit__(None, None, None)
        self.assertFalse(guard.report["clean"])

    def test_exited_own_child_stale_nvml_record_is_allowed(self):
        guard = g.GpuIsolation()
        pid = 99999999
        with patch.object(g, "descendant", return_value=True):
            self.assertEqual(guard.foreign(sample([pid])), [])
        with patch.object(g, "descendant", return_value=False), patch.object(g.Path, "exists", return_value=False):
            self.assertEqual(guard.foreign(sample([pid])), [])
        self.assertEqual(guard.report["exited_owned_pids"], [pid])

    def test_reused_live_pid_is_not_allowed(self):
        guard = g.GpuIsolation()
        pid = 99999999
        guard.owned_pids.add(pid)
        with patch.object(g, "descendant", return_value=False), patch.object(g.Path, "exists", return_value=True):
            self.assertEqual(len(guard.foreign(sample([pid]))), 1)

    def test_inspection_failure_is_not_treated_as_idle(self):
        guard = g.GpuIsolation(timeout=0)
        with patch.object(g, "snapshot", side_effect=g.GpuIsolationError("query failed")):
            with self.assertRaises(g.GpuIsolationError):
                guard.wait_idle()
            guard.observe()
        self.assertTrue(guard.report["monitor_errors"])

    def test_nonzero_nvidia_smi_status_rejected(self):
        from subprocess import CompletedProcess
        with patch.object(g.subprocess, "run", return_value=CompletedProcess([], 1, "", "permission denied")):
            with self.assertRaises(g.GpuIsolationError):
                g.snapshot()

    def test_process_ancestry(self):
        self.assertTrue(g.descendant(os.getpid(), os.getpid()))
        self.assertTrue(g.descendant(os.getpid(), os.getppid()))
        self.assertFalse(g.descendant(os.getppid(), os.getpid()))


class EvaluatorGuardTest(unittest.TestCase):
    def test_busy_device_rejects_before_cuda_worker(self):
        import evaluate
        from types import SimpleNamespace
        with patch.object(g, "startup_check", side_effect=g.GpuIsolationError("GPU0 not idle")), \
                patch.object(evaluate, "_worker") as worker:
            report = evaluate.worker(SimpleNamespace(device=0), None)
        worker.assert_not_called()
        self.assertEqual(report["status"], "failed")
        self.assertEqual(report["error_type"], "GpuIsolationError")
        self.assertFalse(report["gpu_isolation"]["clean"])

    def test_worker_inherits_startup_check_without_querying_gpu(self):
        import evaluate
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {g.STARTUP_ENV: ""}), \
                patch.object(g, "snapshot", return_value=sample()), patch.object(g.time, "sleep"):
            startup = g.startup_check(output=Path(tmp) / "startup.json")
            with patch.object(g, "snapshot", side_effect=AssertionError("unexpected per-trial query")), \
                    patch.object(g.GpuIsolation, "__enter__", side_effect=AssertionError("unexpected monitor")), \
                    patch.object(evaluate, "_worker", return_value={"status": "passed", "benchmarks": [1]}):
                report = evaluate.worker(SimpleNamespace(device=0), None)
        self.assertEqual(report["status"], "passed")
        self.assertEqual(report["gpu_isolation"]["startup_report"], startup["startup_report"])
        self.assertTrue(report["gpu_isolation"]["reused_startup_check"])
        self.assertFalse(report["gpu_isolation"]["runtime_monitoring"])


class StartupCheckTest(unittest.TestCase):
    def test_only_first_call_samples_device(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {g.STARTUP_ENV: ""}), \
                patch.object(g, "snapshot", return_value=sample()) as query, patch.object(g.time, "sleep"):
            first = g.startup_check(output=Path(tmp) / "startup.json")
            second = g.startup_check()
        self.assertEqual(query.call_count, 3)
        self.assertFalse(first["reused_startup_check"])
        self.assertTrue(second["reused_startup_check"])
        self.assertEqual(second["monitor_checks"], 0)

    def test_invalid_or_wrong_device_record_is_rejected(self):
        for record in [None, {}, {"mode": "startup-only", "device": 1, "idle_confirmed": True, "clean": True}]:
            with self.subTest(record=record), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "startup.json"
                path.write_text(json.dumps(record))
                with patch.dict(os.environ, {g.STARTUP_ENV: str(path)}), patch.object(g, "snapshot") as query:
                    with self.assertRaises(g.GpuIsolationError):
                        g.startup_check()
                query.assert_not_called()


if __name__ == "__main__":
    unittest.main()
