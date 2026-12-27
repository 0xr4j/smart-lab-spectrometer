"""Receipt-time alignment. No detector or actuator commands."""

import bisect
import threading
import time
from datetime import datetime, timezone

CLOCKS = {
    "temperature_C": "feedback_ms",
    "rtd_C": "rtd_ms",
    "thermocouple_C": "tc_ms",
    "Bz_mT": "hall_ms",
    "voltage_V": "smu_ms",
    "current_A": "smu_ms",
    "field_V_cm": "smu_ms",
}


class SyncTimeout(RuntimeError):
    pass


class Timeline:
    def __init__(self, board, req):
        self.board = board
        self.session = board.session
        self.key = req.sync_channel
        self.window = req.sync_window_ms / 1000
        self.mode = req.sync_mode
        self.origin = time.monotonic()
        self.utc = datetime.now(timezone.utc).isoformat()
        self.frames = []
        self.times = []
        self.samples = []
        self.lock = threading.Lock()
        self.end = threading.Event()
        self.problem = None
        self.worker = None
        self.last_tag = None
        self.index = 0
        self.invalid_before = -1

    def start(self):
        with self.board.lock:
            if self.session != self.board.session or not self.board.ser:
                raise SyncTimeout("Controller disconnected before synchronization")
            self.board.observer = self.record
            if self.board.timed:
                self.worker = threading.Thread(
                    target=self.collect, daemon=True, name="telemetry"
                )
                self.worker.start()

    def collect(self):
        while not self.end.is_set():
            try:
                if not self.board.poll(self.session):
                    self.problem = "Controller disconnected"
                    break
            except Exception as exc:
                self.problem = str(exc)
                break
            self.end.wait(0.12)

    def record(self, sent, received, data):
        if self.board.session != self.session or self.end.is_set():
            return
        timed = "report_ms" in data
        # Estimate the board report time within this serial round trip.
        tick = data.get(CLOCKS[self.key])
        delay = ((data["report_ms"] - tick) & 0xFFFFFFFF) / 1000 if timed else 0
        moment = (sent + received) / 2 - delay if timed else received
        frame = dict(
            data,
            frame_id=len(self.frames) + 1,
            rx_s=round(received - self.origin, 6),
            rtt_ms=round((received - sent) * 1000, 3),
            sync_source="board" if timed else "receipt",
        )
        with self.lock:
            if self.end.is_set():
                return
            self.frames.append(frame)
            if (
                data.get(self.key) is None
                or data.get("fault", "OK") != "OK"
                or delay > 2
            ):
                self.invalid_before = len(self.times)
                return
            if timed and self.last_tag == tick:
                return
            self.last_tag = tick
            if self.times and moment <= self.times[-1]:
                return
            frame["sample_s"] = round(moment - self.origin, 6)
            self.times.append(moment)
            self.samples.append(frame)

    def stable(self, req, stop):
        deadline = time.monotonic() + req.sync_timeout_s
        first = None
        prev = None
        i = 0
        gate_start = time.monotonic()
        while not stop.is_set():
            if self.problem or not self.board.ser:
                raise SyncTimeout(self.problem or "Disconnected")
            with self.lock:
                if i <= self.invalid_before:
                    first = prev = None
                    i = self.invalid_before
                while i < len(self.times):
                    t = self.times[i]
                    reading = self.samples[i]
                    i += 1
                    if prev is None or t - prev > min(2, 2 * self.window):
                        first = None
                    prev = t
                    if (
                        t < gate_start
                        or reading["sync_source"] != "board"
                        or abs(reading[self.key] - req.sync_target) > req.sync_tolerance
                    ):
                        first = None
                        continue
                    if first is None:
                        first = t
                    if (
                        t - first >= req.sync_hold_s
                        and time.monotonic() - t <= self.window
                    ):
                        return
            if time.monotonic() >= deadline:
                raise SyncTimeout("Stability timeout. No acquisition started.")
            stop.wait(0.05)

    def match(self, point, stamp, final=False):
        with self.lock:
            i = bisect.bisect_right(self.times, stamp)
            choices = [i - 1] if i else []
            if final and self.mode == "nearest" and i < len(self.times):
                choices.append(i)
            point.update(accessory=None, sync_delta_ms=None, sync_quality="missing")
            if not choices:
                return
            n = min(choices, key=lambda j: abs(self.times[j] - stamp))
            diff = self.times[n] - stamp
            point["sync_delta_ms"] = round(diff * 1000, 3)
            if abs(diff) > self.window:
                point["sync_quality"] = "outside window"
                return
            f = self.samples[n]
            point["sync_quality"] = f["sync_source"]
            point["accessory"] = dict(f, age_s=round(-diff, 6))

    def stamp(self, pt):
        t = pt.pop("_received", time.monotonic())
        self.index += 1
        pt.update(point_id=self.index, host_s=round(t - self.origin, 6))
        self.match(pt, t)

    def finish(self, points):
        if points and self.mode == "nearest" and self.worker and not self.problem:
            deadline = points[-1]["host_s"] + self.origin + self.window
            while time.monotonic() < deadline and self.worker.is_alive():
                with self.lock:
                    if self.times and self.times[-1] >= deadline - self.window:
                        break
                time.sleep(0.025)
        self.end.set()
        if self.worker:
            self.worker.join(2.5)
        with self.board.lock:
            if self.board.observer == self.record:
                self.board.observer = None
        for pt in points:
            self.match(pt, self.origin + pt["host_s"], True)
        return dict(
            origin_utc=self.utc,
            channel=self.key,
            mode=self.mode,
            window_ms=round(self.window * 1000),
            error=self.problem,
            matched=sum(p["accessory"] is not None for p in points),
            unique_samples=len(self.samples),
            frames=self.frames,
        )
