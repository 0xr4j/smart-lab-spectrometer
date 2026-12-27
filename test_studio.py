"""No hardware. Replay captured lines through the production acquisition code."""

import csv
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from motras_experiment_gui.experiment_routes import (
    SerialPortManager,
    build_experiment_router,
    StartRunReq,
)
from motras_experiment_gui.sweep import DATA, FIT, axis, make_spectrum_acquirer
from motras_experiment_gui.accessory import Action, Accessory


class Stop(threading.Event):
    def wait(self, timeout):
        return self.is_set()


class Fake:
    is_open = True

    def __init__(self, passes):
        self.passes = iter(passes)
        self.sent = []

    def write(self, b):
        cmd = b.decode().strip()
        self.sent.append(cmd)
        if cmd.startswith("<SCNSTR,"):
            lines = ["BUSY", cmd[8:-1], "READY"]
        elif cmd.startswith("<STEHT,"):
            lines = ["BUSY", "READY"]
        elif cmd.startswith("<PTHCLG,"):
            lines = next(self.passes)
        else:
            raise AssertionError(cmd)
        self.lines = iter(lines)

    def readline(self):
        return (next(self.lines) + "\r\n").encode()


def capture(folder):
    with (DATA / folder / "serial.csv").open() as f:
        trace = iter(csv.DictReader(f))
        next(r for r in trace if r["line"] == "<PTHCLG,10000>")
        lines = []
        for row in trace:
            lines.append(row["line"])
            if lines[-1] == "READY":
                break
        return lines


class Tests(unittest.TestCase):
    def test_commissioning(self):
        from motras_experiment_gui.accessory import register, DEVICES

        with tempfile.TemporaryDirectory() as root, patch.dict(DEVICES):
            p = Path(root) / "adapter.json"
            spec = dict(
                identity="LAB_MOCK",
                limits={"light_pct": [0, 20]},
                watchdog_and_interlocks_verified=True,
            )
            p.write_text(json.dumps(spec))
            register(p)
            self.assertEqual(DEVICES["LAB_MOCK"]["light_pct"], (0, 20))
            for bad in [
                {"limits": {"light_pct": [0, 120]}},
                {"watchdog_and_interlocks_verified": False},
                {"identity": "BENCH"},
            ]:
                p.write_text(json.dumps(dict(spec, **bad)))
                with self.assertRaises(ValueError):
                    register(p)

    def setUp(self):
        self.m = SerialPortManager()
        self.m._port = "COM99"
        self.acquire = make_spectrum_acquirer(self.m)

    def test_captures(self):
        for folder, n in [("20261227_133933", 0), ("20261227_140052_eht600", 2788)]:
            self.m._ser = Fake([capture(folder)])
            pts = []
            self.acquire(
                StartRunReq(start_lambda=200, end_lambda=1000, profile="d2"),
                pts.append,
                Stop(),
            )
            with (DATA / folder / "spectrum.csv").open() as f:
                expected = [
                    (int(r["motor_position"]), int(r["raw_energy"]))
                    for r in csv.DictReader(f)
                ]
            self.assertEqual([(p["step"], p["y"]) for p in pts], expected)
            self.assertEqual(sum(p["clipped"] for p in pts), n)

    def test_manual_grid(self):
        from motras_experiment_gui.sweep import calibration, bounds

        req = StartRunReq(
            range_unit="nm",
            profile="manual",
            anchors=(3000, 310, 7000, 710),
            start_lambda=410,
            end_lambda=410.4,
            output_nm=0.2,
        )
        self.assertEqual(calibration(req), [0.1, 10])
        self.assertEqual(bounds(req), (4000, 4004))
        self.m._ser = Fake(
            [["BUSY", *[f"{i},{i},22" for i in range(4003, 3999, -1)], "READY"]]
        )
        pts = []
        self.acquire(req, pts.append, Stop())
        self.assertEqual(len(pts), 4)
        self.assertEqual([p["x"] for p in pts if p["on_grid"]], [410.2, 410.0])
        self.assertEqual(
            self.m._ser.sent, ["<SCNSTR,4000>", "<STEHT,300>", "<PTHCLG,4004>"]
        )
        req.anchors = (3000, 310, 3000, 710)
        with self.assertRaises(ValueError):
            bounds(req)
        req.anchors = (3000, 310, 7000, 710)
        req.start_lambda = 100
        with self.assertRaises(ValueError):
            bounds(req)

    def test_calibration(self):
        for (s, nm), d in zip(FIT["pairs"][::2], [486, 656.1]):
            self.assertAlmostEqual(axis(s, "d2")["x"], d, 4)
            self.assertAlmostEqual(axis(s, "reference")["x"], nm, 4)
        self.assertTrue(axis(2000, "d2")["extrapolated"])
        self.assertAlmostEqual(
            axis(FIT["pairs"][1][0], "reference")["x"] - 576.684, 1.395838, 5
        )

    def test_drain(self):
        stop = Stop()
        pts = []

        def emit(p):
            pts.append(p)
            stop.set()

        self.m._ser = Fake([["BUSY", "2001,2001,31", "2000,2000,42", "READY"]])
        self.acquire(
            StartRunReq(start_lambda=200, end_lambda=200.2, scan_speed="slow"),
            emit,
            stop,
        )
        self.assertEqual(len(pts), 2)
        self.assertEqual(len(self.m._ser.sent), 3)

    def test_bad_sequences(self):
        for lines in [
            [],
            ["2001,1,1"],
            ["2000,2,44"],
            ["2001,2,47", "2001,2,48"],
            ["2001,NaN,3"],
        ]:
            self.m._ser = Fake([["BUSY", *lines, "READY"]])
            with self.assertRaises(RuntimeError):
                self.acquire(
                    StartRunReq(start_lambda=200, end_lambda=200.2),
                    lambda p: None,
                    Stop(),
                )

    def test_routes(self):
        self.m._ser = Fake(
            [
                ["BUSY", "2001,5,30", "2000,5,40", "READY"],
                ["BUSY", "2001,5,36", "2000,5,42", "READY"],
            ]
        )
        with tempfile.TemporaryDirectory() as tmp:
            app = FastAPI()
            app.include_router(
                build_experiment_router(
                    Path(tmp), serial_manager=self.m, acquire_spectrum_fn=self.acquire
                )
            )
            c = TestClient(app)
            path = (
                "/api/experiments/"
                + c.post("/api/experiments", json={"title": "Offline"}).json()["exp_id"]
            )
            req = {
                "port": "COM99",
                "start_lambda": 200,
                "end_lambda": 200.2,
                "scan_speed": "slow",
                "technique": "EL",
            }
            for change in [
                {"eht": 601},
                {"end_lambda": 200},
                {"scan_speed": "turbo"},
                {"profile": "invalid"},
            ]:
                self.assertEqual(
                    c.post(path + "/runs/start", json=dict(req, **change)).status_code,
                    422,
                )
            self.assertEqual(self.m._ser.sent, [])
            run = c.post(path + "/runs/start", json=req).json()["run_id"]
            self.assertEqual(c.post(path + "/runs/start", json=req).status_code, 409)
            self.assertEqual(
                c.post("/api/experiments/serial/disconnect").status_code, 409
            )
            self.assertEqual(c.get("/api/studio/info").json()["active"]["run"], run)
            events = [
                json.loads(x[6:])
                for x in c.get(path + "/runs/" + run + "/stream").text.splitlines()
                if x
            ]
            self.assertTrue(events[-1]["done"])
            self.assertEqual(events[-1]["status"], "completed")
            result = c.get(path).json()["runs"][0]
            self.assertEqual([p["y"] for p in result["points"]], [30, 40, 33, 41])
            self.assertEqual([p["raw"] for p in result["points"]], [30, 40, 36, 42])
            self.assertEqual(len(c.get(path + "/export.csv").text.splitlines()), 5)

    def test_v2(self):
        from motras_experiment_gui.accessory import DEVICES, parse_v2

        aux = Accessory()

        def act(op, **kw):
            return aux.act(Action(op=op, **kw), "lab")

        idle = b"S2 0 OK 22.1 - 22.1 - 0 0 0 0 - - - 0 0.3 - 0 2450\n"
        active = idle.replace(b"S2 0", b"S2 1")
        with (
            patch("motras_experiment_gui.accessory.serial.Serial") as port,
            patch("motras_experiment_gui.accessory.time.sleep"),
            patch.dict(DEVICES),
        ):
            ser = port.return_value
            ser.readline.side_effect = [
                b"SL2 LAB_AVR 0\n",
                idle,
                b"SL2 LAB_AVR 204\n",
                idle,
                active,
                active,
                active,
                idle,
            ]
            self.assertFalse(act("connect", port="COM98")["limits"])
            self.assertIsNone(aux.snapshot()["thermocouple_C"])
            with self.assertRaises(HTTPException):
                act("arm")
            act("close")
            DEVICES["LAB_AVR"] = {
                "light_pct": (0, 5),
                "voltage_V": (-1, 1),
                "supply_on": (0, 1),
                "home": (0, 1),
                "excitation_nm": (250, 550),
            }
            self.assertNotIn("light_pct", act("connect", port="COM98")["limits"])
            self.assertTrue(act("arm")["armed"])
            act("set", key="home", value=1)
            ser.write.assert_called_with(b"SET home 1.0\n")
            act("set", key="voltage_V", value=-0.3)
            ser.write.assert_called_with(b"SET voltage_V -0.3\n")
            self.assertFalse(act("off")["armed"])
            for bad in [
                "S2 0",
                idle.decode().replace("22.1", "nan"),
                idle.decode().replace("OK", "BAD"),
            ]:
                with self.assertRaises(ValueError):
                    parse_v2(bad)

    def test_board(self):
        aux = Accessory()

        def act(op, **kw):
            return aux.act(Action(op=op, **kw), "offline")

        with (
            patch("motras_experiment_gui.accessory.serial.Serial") as port,
            patch("motras_experiment_gui.accessory.time.sleep"),
        ):
            ser = port.return_value
            ser.readline.side_effect = [
                b"SL1 BENCH\n",
                b"STATE 0 0 25 0\n",
                b"STATE 1 0 25 0\n",
                b"STATE 1 33 25 0\n",
            ]
            act("connect", port="COM98")
            act("arm")
            self.assertEqual(act("set", key="light_pct", value=33)["light_pct"], 33)
            with self.assertRaises(HTTPException):
                act("set", key="light_pct", value=150)
            ser.write.assert_called_with(b"OFF\n")
            self.assertIsNone(aux.snapshot())
            ser.readline.side_effect = [b"UNRELATED\n"]
            with self.assertRaises(HTTPException):
                act("connect", port="COM98")
            ser.write.assert_called_with(b"ID?\n")


if __name__ == "__main__":
    unittest.main()
