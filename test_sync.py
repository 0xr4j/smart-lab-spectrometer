"""Only synthetic ports and local in-process API requests."""

import unittest
import tempfile
import threading
import time
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import patch
from fastapi import FastAPI
from fastapi.testclient import TestClient
from motras_experiment_gui.accessory import Accessory
from motras_experiment_gui.synchronization import Timeline
from motras_experiment_gui.experiment_routes import (
    StartRunReq,
    build_experiment_router,
    SerialPortManager,
)
from test_studio import Fake


class Board:
    def __init__(self, *args, **kwargs):
        self.cmd = ""
        self.sent = []
        self.base = time.monotonic()

    def write(self, b):
        self.cmd = b.strip().decode()
        self.sent.append(self.cmd)

    def readline(self, n):
        if self.cmd == "ID?":
            return b"SL2 LAB_AVR 0 TIME1\n"
        now = int((time.monotonic() - self.base) * 1000)
        return f"S2 0 OK 25 24 25 - - - - - - - - - - - - - {now // 100} {now} {now} {now} 0 0 {now}\n".encode()

    def close(self):
        pass

    def reset_input_buffer(self):
        pass


class TimingTests(unittest.TestCase):
    def setUp(self):
        self.t = Timeline(Accessory(), StartRunReq(sync_window_ms=400))
        self.t.origin = 0

    def test_previous_and_nearest(self):
        t = self.t
        t.record(1, 1, {"temperature_C": 1})
        t.record(1.4, 1.4, {"temperature_C": 2})
        p = {}
        t.match(p, 1.3)
        self.assertEqual(p["accessory"]["temperature_C"], 1)
        t.match(p, 1.3, True)
        self.assertEqual(p["sync_delta_ms"], 100)
        t.mode = "previous"
        t.match(p, 1.3, True)
        self.assertEqual(p["sync_delta_ms"], -300)
        t.match(p, 3, True)
        self.assertIsNone(p["accessory"])
        self.assertEqual(p["sync_quality"], "outside window")

    def test_rollover_and_duplicate(self):
        for i in range(2):
            self.t.record(
                2 + i * 0.1,
                2.02 + i * 0.1,
                dict(temperature_C=25, feedback_ms=2**32 - 50, report_ms=50 + 100 * i),
            )
        self.assertEqual(len(self.t.frames), 2)
        self.assertEqual(len(self.t.times), 1)
        self.assertAlmostEqual(self.t.times[0], 1.91)

    def test_firmware_only(self):
        from unittest.mock import Mock

        mgr = SerialPortManager()
        mgr._port = "COM99"
        mgr._ser = Mock(is_open=True, in_waiting=0)
        mgr._ser.readline.side_effect = [
            b"<AAS is ready>\r\n",
            b"BUSY\r\n",
            b"2.50\r\n",
            b"READY\r\n",
        ]
        with tempfile.TemporaryDirectory() as folder:
            app = FastAPI()
            app.include_router(
                build_experiment_router(Path(folder), serial_manager=mgr)
            )
            c = TestClient(app)
            result = c.post("/api/studio/firmware")
            self.assertEqual(result.json()["firmware"], "2.50")
            mgr._ser.write.assert_called_once_with(b"<GTFRMV>\r\n")

    def test_missing(self):
        self.t.record(1, 1, dict(temperature_C=None))
        self.t.record(2, 2, dict(temperature_C=20, fault="TEMP"))
        self.assertFalse(self.t.samples)

    def test_full_run(self):
        board = Board()
        manager = SerialPortManager()
        manager._port = "COM99"
        manager._ser = Fake([])
        started = []

        def acquire(req, emit, stop):
            started.append(time.monotonic())
            for n in range(8):
                emit(dict(x=n, y=n * 2))
                time.sleep(0.07)

        with (
            tempfile.TemporaryDirectory() as folder,
            patch(
                "motras_experiment_gui.experiment_routes.comports",
                return_value=[SimpleNamespace(device="COM77")],
            ),
            patch("motras_experiment_gui.accessory.serial.Serial", return_value=board),
        ):
            app = FastAPI()
            app.include_router(
                build_experiment_router(
                    Path(folder), serial_manager=manager, acquire_spectrum_fn=acquire
                )
            )
            client = TestClient(app)
            r = client.post(
                "/api/studio/accessory?client=test",
                json=dict(op="connect", port="COM77"),
            )
            self.assertTrue(r.json()["connected"], r.text)
            base = (
                "/api/experiments/"
                + client.post("/api/experiments", json=dict(title="Sync")).json()[
                    "exp_id"
                ]
            )
            for goal in [25, 30]:
                start = time.monotonic()
                response = client.post(
                    base + "/runs/start",
                    json=dict(
                        port="COM99",
                        log_accessory=True,
                        sync_target=goal,
                        sync_hold_s=1,
                        sync_timeout_s=2,
                    ),
                )
                self.assertEqual(response.status_code, 200, response.text)
                run_id = response.json()["run_id"]
                client.get(base + "/runs/" + run_id + "/stream")
                run = client.get(base).json()["runs"][-1]
                if goal == 25:
                    self.assertEqual(run["status"], "completed", run["error"])
                    self.assertGreaterEqual(started[0] - start, 0.99)
                    self.assertEqual(run["synchronization"]["matched"], 8)
                    self.assertGreater(run["synchronization"]["unique_samples"], 3)
                    self.assertIn(
                        "sync_delta_ms", client.get(base + "/export.csv").text
                    )
                else:
                    self.assertEqual(run["status"], "failed")
                    self.assertIn("timeout", run["error"])
                self.assertEqual(len(started), 1)
            self.assertEqual(set(board.sent), {"ID?", "POLL", "OFF"})
        self.assertFalse(any(x.name == "telemetry" for x in threading.enumerate()))


if __name__ == "__main__":
    unittest.main()
