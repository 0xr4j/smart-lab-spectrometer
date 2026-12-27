from __future__ import annotations

import csv
import json
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import serial

_FLOAT_RE = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$")
_CONTROL_FRAMES = {"BUSY", "READY", "<AAS is ready>"}


@dataclass
class AcquisitionSample:
    timestamp_s: float
    command: str
    raw_lines: list[str]
    numeric_values: list[float]
    saw_busy: bool
    saw_ready: bool
    status: str  # "ok" | "control_only" | "empty"


def parse_numeric_lines(lines: Iterable[str]) -> list[float]:
    values: list[float] = []
    for line in lines:
        token = line.strip()
        if not token or token in _CONTROL_FRAMES:
            continue
        for part in re.split(r"[,;\s]+", token):
            part = part.strip("<>")
            if _FLOAT_RE.match(part):
                values.append(float(part))
    return values


class MotrasDirectSession:
    """Headless serial session for Motras spectrometer diagnostics and CSV logging."""

    def __init__(
        self,
        port: str = "COM7",
        baudrate: int = 9600,
        timeout_s: float = 1.0,
        settle_s: float = 1.8,
    ) -> None:
        self.port = port
        self.baudrate = baudrate
        self.timeout_s = timeout_s
        self.settle_s = settle_s
        self.ser: serial.Serial | None = None

    def open(self) -> None:
        ser = serial.Serial(self.port, baudrate=self.baudrate, timeout=self.timeout_s)
        for attr in ("dtr", "rts"):
            try:
                setattr(ser, attr, False)
            except Exception:
                pass
        time.sleep(self.settle_s)
        ser.reset_input_buffer()
        ser.reset_output_buffer()
        self.ser = ser

    def close(self) -> None:
        if self.ser is not None:
            try:
                self.ser.close()
            finally:
                self.ser = None

    def __enter__(self) -> "MotrasDirectSession":
        self.open()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def send_command(
        self,
        frame: str,
        wait_s: float = 8.0,
        stop_on_ready: bool = True,
        follow_up_cmd: str | None = None,
    ) -> AcquisitionSample:
        if self.ser is None or not self.ser.is_open:
            raise RuntimeError("Serial port is not open")

        t0 = time.monotonic()
        payload = (frame.strip() + "\r\n").encode("ascii", errors="ignore")
        self.ser.reset_input_buffer()
        self.ser.write(payload)
        self.ser.flush()

        lines: list[str] = []
        saw_busy = False
        saw_ready = False

        deadline = time.monotonic() + wait_s
        while time.monotonic() < deadline:
            raw = self.ser.readline()
            if not raw:
                continue
            text = raw.decode("ascii", errors="replace").strip()
            if not text:
                continue
            lines.append(text)
            if "BUSY" in text:
                saw_busy = True
            if text == "READY":
                saw_ready = True
                if stop_on_ready:
                    break

        if saw_ready and follow_up_cmd:
            self.ser.write((follow_up_cmd.strip() + "\r\n").encode("ascii", errors="ignore"))
            self.ser.flush()
            follow_deadline = time.monotonic() + min(wait_s, 3.0)
            while time.monotonic() < follow_deadline:
                raw = self.ser.readline()
                if not raw:
                    continue
                text = raw.decode("ascii", errors="replace").strip()
                if text:
                    lines.append(text)

        numeric_values = parse_numeric_lines(lines)
        if numeric_values:
            status = "ok"
        elif lines:
            status = "control_only"
        else:
            status = "empty"

        return AcquisitionSample(
            timestamp_s=round(time.monotonic() - t0, 4),
            command=frame,
            raw_lines=lines,
            numeric_values=numeric_values,
            saw_busy=saw_busy,
            saw_ready=saw_ready,
            status=status,
        )

    def acquire_kinetic_series(
        self,
        ticks: int,
        samples: int = 10,
        interval_s: float = 0.5,
        wait_s: float = 4.0,
        follow_up_cmd: str | None = None,
        csv_path: Path | None = None,
    ) -> list[AcquisitionSample]:
        results: list[AcquisitionSample] = []
        from motras_experiment_gui.motras_hardware import parse_energy
        if follow_up_cmd is not None:
            raise ValueError("RDABS requires no follow-up command")
        if not isinstance(ticks, int) or not 2000 <= ticks <= 10000:
            raise ValueError("Expected a motor step within 2000 to 10000")
        home = self.send_command("<SEEK0>", wait_s=180.0)
        if [line for line in home.raw_lines if line != "<SEEK0>"] != ["BUSY", "SPECZERO", "READY"]:
            raise RuntimeError(f"Zero seek unconfirmed: {home.raw_lines}")
        frame = f"<GOTOST,{ticks}>"
        position = self.send_command(frame, wait_s=180.0)
        payload = [line for line in position.raw_lines if line not in ("BUSY", "READY", frame)]
        if payload and payload != [str(ticks)]:
            raise RuntimeError(f"Unexpected motor position reply: {position.raw_lines}")
        if not position.saw_busy or not position.saw_ready or any(
            line.upper().startswith(("UNKNOWN", "ERR", "FAIL", "NACK")) for line in position.raw_lines
        ):
            raise RuntimeError(f"Positioning unconfirmed: {position.raw_lines}")
        cmd = "<RDABS>"

        writer = None
        fh = None
        if csv_path is not None:
            csv_path.parent.mkdir(parents=True, exist_ok=True)
            fh = csv_path.open("w", newline="", encoding="utf-8")
            writer = csv.writer(fh)
            writer.writerow(["index", "elapsed_s", "status", "numeric_values", "raw_lines"])

        try:
            start = time.monotonic()
            for idx in range(samples):
                sample = self.send_command(
                    cmd,
                    wait_s=wait_s,
                    stop_on_ready=True,
                )
                data = [line for line in sample.raw_lines if line not in _CONTROL_FRAMES | {"END", "OK"}]
                if not sample.saw_ready or len(data) != 1:
                    raise RuntimeError(f"Invalid RDABS reply: {sample.raw_lines}")
                energy = parse_energy(data[0])
                sample.numeric_values = [float(energy["sample_hcl"])]
                results.append(sample)
                if writer is not None:
                    writer.writerow(
                        [
                            idx,
                            round(time.monotonic() - start, 4),
                            sample.status,
                            json.dumps(sample.numeric_values),
                            json.dumps(sample.raw_lines),
                        ]
                    )
                sleep_for = interval_s - sample.timestamp_s
                if sleep_for > 0 and idx < samples - 1:
                    time.sleep(sleep_for)
        finally:
            if fh is not None:
                fh.close()

        return results


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Standalone RDABS probe using current EHT. Disconnect the dashboard first.")
    parser.add_argument("--port", required=True)
    parser.add_argument("--nm", type=float, required=True)
    args = parser.parse_args()
    with MotrasDirectSession(port=args.port, baudrate=9600) as session:
        series = session.acquire_kinetic_series(
            ticks=round(args.nm * 10), samples=5, interval_s=1.0,
            csv_path=Path("experiments_data/direct_kinetic_probe.csv"),
        )
        for sample in series:
            print("SAMPLE:", sample)
