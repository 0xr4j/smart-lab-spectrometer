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
from motras_experiment_gui.sweep import make_spectrum_acquirer

with tempfile.TemporaryDirectory() as root, socket.socket() as sock:
    sock.bind(("127.0.0.1", 0))
    app = FastAPI()

    @app.get("/api/offline")
    def offline():
        return False

    m = SerialPortManager()
    m._port = "COM99"
    m._ser = Fake(
        [
            ["BUSY", "2001,8,31", "2000,7,42", "READY"],
            ["BUSY", "2001,8,35", "2000,7,44", "READY"],
        ]
    )
    app.include_router(
        build_experiment_router(
            Path(root), serial_manager=m, acquire_spectrum_fn=make_spectrum_acquirer(m)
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
        p.set_default_timeout(6000)
        assert "Mohd Vasim" in p.inner_text("footer") and "Raj jha" in p.inner_text(
            "footer"
        )
        p.click("#expand")
        assert not p.is_visible("#start")
        p.click("#expand")
        p.click("#attach")
        p.wait_for_selector("#close")
        p.check("#log")
        p.check("#waitFor")
        p.fill("#goal", "25")
        p.fill("#hold", "1")
        p.select_option("#units", "steps")
        p.fill("#lo", "2000")
        p.fill("#hi", "2002")
        p.select_option("#speed", "slow")
        p.click("#start", timeout=4000)
        try:
            p.wait_for_function(
                "document.querySelector('#live').textContent==='LIVE'", timeout=3000
            )
            p.reload()
            p.wait_for_function(
                "document.querySelector('#status').textContent.includes('completed')",
                timeout=9000,
            )
            assert p.inner_text("#max") == "43" and p.inner_text("#count") == "2"
            p.wait_for_function(
                "document.querySelector('#coverage').textContent.includes('4 / 4 matched')"
            )
            p.wait_for_function(
                "document.querySelector('#live').textContent==='' && document.querySelector('#quality').textContent.includes('nearest')",
                timeout=6000,
            )
            assert p.is_visible("#auxTrace")
            with p.expect_download() as download:
                p.click("#csv")
            csv = download.value.path().read_text()
            assert (
                "sync_delta_ms" in csv
                and "sample_id" in csv
                and len(csv.splitlines()) == 5
            )
            assert not errors
        finally:
            print(errors, p.inner_text("#fault"), p.inner_text("#status").encode())
            b.close()
            server.should_exit = True
            thread.join(timeout=3)
