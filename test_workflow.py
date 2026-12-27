"""Exercise the browser stream with synthetic serial I/O and isolated storage."""

import socket
import tempfile
import threading
import time
from pathlib import Path
import uvicorn
from fastapi import FastAPI
from playwright.sync_api import sync_playwright
from test_studio import Fake
from test_sync import Board
from unittest.mock import patch
from types import SimpleNamespace
from motras_experiment_gui import SerialPortManager, build_experiment_router


with tempfile.TemporaryDirectory() as root, socket.socket() as sock:
    sock.bind(("127.0.0.1", 0))
    app = FastAPI()

    @app.get("/api/offline")
    def offline():
        return False

    m = SerialPortManager()
    m._port = "COM99"
    from motras_experiment_gui.motras_hardware import make_kinetic_acquirer

    class PositionFake(Fake):
        timeout = .1

        def write(self, b):
            cmd = b.decode().strip()
            self.sent.append(cmd)
            if cmd == "<SEEK0>":
                self.lines = iter(["BUSY","SPECZERO","READY"])
            elif cmd.startswith("<GOTOST,") or cmd.startswith("<STEHT,"):
                self.lines = iter(["BUSY","READY"])
            elif cmd == "<RDABS>":
                self.lines = iter(["BUSY","3,0,0,0,35,0,35","READY"])
            else:
                raise AssertionError(cmd)

        def readline(self):
            line = next(self.lines, "")
            return (line + "\r\n").encode() if line else b""

    m._ser = PositionFake([])

    def synthetic(req, emit, stop):
        from motras_experiment_gui.sweep import bounds, axis, calibration

        a, b = bounds(req)
        for step in reversed(range(a, b)):
            y = {"sample": 60, "reference": 110, "blank": 10}[req.role]
            if req.run_name.startswith("Lamp calibration "):
                y += max(0,100-10*min(abs(step-5200),abs(step-5300)))
            emit(
                dict(
                    **axis(step, req.profile, calibration(req), req.anchors[::2] if req.anchors else None),
                    y=y,
                    raw=y,
                    on_grid=(step - a) % 2 == 0,
                )
            )

    app.include_router(
        build_experiment_router(
            Path(root), serial_manager=m, acquire_spectrum_fn=synthetic, acquire_kinetic_fn=make_kinetic_acquirer(m)
        )
    )
    server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
    thread = threading.Thread(
        target=server.run, kwargs={"sockets": [sock]}, daemon=True
    )
    thread.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    with (
        patch(
            "motras_experiment_gui.experiment_routes.comports",
            return_value=[SimpleNamespace(device="COM77")],
        ),
        patch("motras_experiment_gui.accessory.serial.Serial", return_value=Board()),
        sync_playwright() as pw,
    ):
        b = pw.chromium.launch(channel="chrome")
        p = b.new_page()
        errors = []
        p.on("pageerror", lambda e: errors.append(str(e)))
        p.on("dialog", lambda x: x.accept())
        p.goto(
            f"http://127.0.0.1:{sock.getsockname()[1]}/experiment",
            wait_until="networkidle",
        )
        p.set_default_timeout(5000)
        p.screenshot(path="tmp/pdfs/studio.png", full_page=True)
        assert "Spectrum recording" in p.locator("#tech option:checked").inner_text()
        p.select_option("#basis", "absorbance")
        assert p.inner_text("#count") == "0"
        p.select_option("#basis", "counts")
        p.fill("#title", "Lab verification")
        p.fill("#spacing", "0.2")
        p.fill("#lo", "400")
        p.fill("#hi", "401")
        for geometry in ["transmission", "reflection"]:
            p.select_option("#density", "grid")
            p.select_option("#session", "")
            p.select_option("#geometry", geometry)
            for idx, role in enumerate(["blank", "reference", "sample"], 1):
                p.select_option("#role", role)
                p.check("#manual")
                for key, v in zip(
                    ["s1", "w1", "s2", "w2"], ["3000", "300", "6000", "600"]
                ):
                    p.fill("#" + key, v)
                assert "4000" in p.inner_text("#rangeResult")
                p.click("#start")
                p.wait_for_function(
                    "n=>document.querySelector('#history').length===n && !document.querySelector('#history').hidden && document.querySelector('#live').textContent===''",
                    arg=idx,
                )
                print(geometry, role, p.inner_text("#count"))
                assert p.inner_text("#count") == "5", p.inner_text("#warning")
                assert not p.is_checked("#manual")
            p.select_option("#baseline", "blank_subtract")
            p.select_option("#refType", geometry)
            if geometry == "transmission":
                p.select_option("#basis", "transmittance")
                assert p.inner_text("#max") == "50", p.inner_text("#warning")
                p.select_option("#basis", "absorbance")
                assert abs(float(p.inner_text("#max")) - 0.30103) < 1e-5
            else:
                p.fill("#std", "98")
                p.select_option("#basis", "reflectance")
                assert p.inner_text("#max") == "49", p.inner_text("#warning")
            p.fill("#analysisNotes", "Saved test")
            p.click("#saveAnalysis")
            p.wait_for_function(
                "document.querySelector('#mathNote').textContent.includes('Analysis saved')"
            )
            with p.expect_download() as dl:
                p.click("#plotCSV")
            assert len(dl.value.path().read_text().splitlines()) == 6
            p.select_option("#density", "all")
            assert p.inner_text("#count") == "10"
        with p.expect_download() as dl:
            p.click("#csv")
        lines = dl.value.path().read_text().splitlines()
        assert len(lines) == 11 and len(lines[0].split(",")) == len(lines[1].split(","))
        assert "sample,Spectrum,reflection,0.1,0" in lines[1]
        p.reload(wait_until="networkidle")
        assert p.input_value("#profile")==p.input_value("#scale")=="reference"
        assert "0.10251739" in p.text_content("#formula")
        p.click("#lampPanel summary")
        p.click("#useFile")
        p.click("#findLines")
        print(p.inner_text("#lampResult").encode())
        assert "0.10251739" in p.inner_text("#lampResult")
        assert p.is_visible("#applyLamp")
        p.click("#applyLamp")
        assert p.input_value("#profile")==p.input_value("#scale")=="lamp"
        p.fill("#lineB","482")
        p.click("#findLines")
        assert "increasing" in p.inner_text("#lampResult")
        p.click("#useFile")
        p.select_option("#saved","high")
        p.wait_for_function("document.querySelector('#clip').textContent==='2788'")
        p.click("#findLines")
        print(p.inner_text("#lampResult").encode())
        assert not p.is_visible("#applyLamp")
        p.click("#prepareLamp")
        assert p.input_value("#role")=="reference"
        assert p.input_value("#units")=="steps"
        assert p.input_value("#session")==""
        for key,v in dict(lo=5150,hi=5351,nearA=5200,nearB=5300,lineA=480,lineB=490).items():
            p.fill("#"+key,str(v))
        p.click("#start")
        p.wait_for_function("document.querySelector('#status').textContent.includes('completed') && document.querySelector('#live').textContent===''")
        p.click("#findLines")
        assert "0.10000000" in p.inner_text("#lampResult"), p.inner_text("#lampResult")
        p.click("#applyLamp")
        assert p.input_value("#role")=="sample" and p.input_value("#session")==""

        p.reload(wait_until="networkidle")
        p.select_option("#profile","lamp")
        p.fill("#lo","500")
        p.fill("#hi","501")
        p.click("#start")
        p.wait_for_function("document.querySelector('#status').textContent.includes('completed')")
        assert "manual" in p.evaluate("run.params.profile")
        assert p.evaluate("run.params.anchors[1]") == 480
        assert p.input_value("#profile")=="lamp"
        assert not errors, errors
        assert not m._ser.sent
        p.reload(wait_until="networkidle")
        p.select_option("#mode","kinetic")
        assert "5366" in p.inner_text("#kinPlan"),p.inner_text("#kinPlan")
        p.select_option("#setupSignal", "intensity")
        assert p.input_value("#basis") == "intensity"
        p.click("#lock")
        p.wait_for_function("document.querySelector('#lockState').textContent.includes('READY')")
        p.click("#preview")
        p.wait_for_function("document.querySelector('#lockState').textContent.includes('Preview')")
        p.fill("#duration","0.1")
        p.click("#start")
        p.wait_for_function("document.querySelector('#status').textContent.includes('completed') && document.querySelector('#live').textContent===''")
        assert p.input_value("#basis") == "intensity"
        p.select_option("#setupSignal", "counts")
        assert p.input_value("#basis") == "counts"
        assert m._ser.sent == ["<SEEK0>","<GOTOST,5366>","<RDABS>","<STEHT,300>","<RDABS>"],m._ser.sent
        p.check("#manual")
        for k,v in dict(s1=3000,w1=280,s2=7000,w2=680).items():
            p.fill("#"+k,str(v))
        assert "5200" in p.inner_text("#kinPlan")
        p.click("#saveFit")
        p.reload(wait_until="networkidle")
        assert p.input_value("#profile")=="preferred"
        p.select_option("#mode","kinetic")
        assert "5200" in p.inner_text("#kinPlan")
        p.fill("#duration","0.1")
        p.click("#start")
        p.wait_for_function("document.querySelector('#status').textContent.includes('completed') && document.querySelector('#live').textContent===''")
        assert m._ser.sent[-4:]==["<SEEK0>","<GOTOST,5200>","<STEHT,300>","<RDABS>"],m._ser.sent
        assert p.evaluate("run.params.target_lambda")==500
        assert p.evaluate("run.params.anchors")==[3000,280,7000,680]
        p.click("#resetFit")
        assert "5366" in p.inner_text("#kinPlan")
        assert not errors,errors
        print("Calibrated kinetic lock, preview, start and saved default PASS")
        print("Role grouping, manual calibration, grid, analysis, export, optics PASS")
        b.close()
        server.should_exit = True
        thread.join(timeout=3)
