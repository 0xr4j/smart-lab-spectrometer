import re
import time
from typing import Any, Callable

CONTROL_LINES = {"BUSY", "READY", "END", "OK", "<AAS is ready>"}


from .sweep import exchange, make_spectrum_acquirer as make_spectrum_acquirer

ENERGY_FIELDS = (
    "reference_d2",
    "reference_hcl",
    "reference_dark",
    "sample_d2",
    "sample_hcl",
    "sample_dark",
)


def parse_energy(line: str) -> dict[str, int]:
    """AASGUI.jar EnergyTuple.getReferenceTuple/getSampleTuple, before dark correction."""
    parts = [v.strip() for v in line.split(",")]
    if len(parts) not in (6, 7) or not all(re.fullmatch(r"[+-]?\d+", v) for v in parts):
        raise RuntimeError(f"Unexpected RDABS payload: {line!r}")
    values = list(map(int, parts))
    result = dict(zip(ENERGY_FIELDS, values[-6:]))
    if len(values) == 7:
        result["integrations"] = values[0]
    return result


def read_energy(mgr, stop, start, record, post_ready_s=10.0):
    """One command only. Wait passively after READY for a delayed detector line."""
    frame = "<RDABS>"
    record.update(command=frame, lines=[], line_times_s=[], post_ready_s=post_ready_s)
    values = []
    ready = False
    pending = bytearray()
    with mgr._lock:
        ser = mgr._ser
        if ser is None or not ser.is_open:
            raise RuntimeError("Serial port is not open")
        old_timeout = ser.timeout
        try:
            if getattr(ser, "in_waiting", 0):
                record["pending_before_command_hex"] = ser.read(
                    min(4096, ser.in_waiting)
                ).hex()
                raise RuntimeError(
                    "Unsolicited data before read. Saved separately to avoid stale measurements."
                )
            ser.timeout = 0.1
            ser.write((frame + "\r\n").encode("ascii"))
            if hasattr(ser, "flush"):
                ser.flush()
            deadline = time.monotonic() + 120.0
            while time.monotonic() < deadline:
                if stop is not None and stop.is_set():
                    return None
                raw = ser.readline()
                if not raw:
                    continue
                pending.extend(raw)
                if len(pending) > 4096:
                    raise RuntimeError("Oversized serial line")
                if not pending.endswith((b"\n", b"\r")):
                    continue
                line = pending.decode("ascii", errors="backslashreplace").strip()
                pending.clear()
                if not line:
                    continue
                now = time.monotonic()
                stamp = round(now - start, 4)
                record["lines"].append(line)
                record["line_times_s"].append(stamp)
                if line.upper().startswith(("UNKNOWN", "ERR", "FAIL", "NACK")):
                    raise RuntimeError(f"{frame} rejected: {line}")
                if line in ("READY", "END"):
                    if not ready:
                        ready = True
                        deadline = now + post_ready_s
                    if values or line == "END":
                        break
                elif line == "BUSY" and ready:
                    raise RuntimeError(
                        "Unexpected BUSY after READY. No further commands sent."
                    )
                elif line not in CONTROL_LINES:
                    value = parse_energy(line)
                    if value is not None:
                        values.append((stamp, value))
                        if ready:
                            # Short quiet period to detect a burst instead of assigning fake times.
                            deadline = min(deadline, now + 0.2)
            if pending:
                raise RuntimeError("Unterminated serial data. See raw reply.")
            if not ready:
                raise RuntimeError(
                    f"No READY or END within 120 s: {record['lines'][-6:]}"
                )
            if not values:
                raise RuntimeError(
                    f"No confirmed detector reading from {frame}. RX: {record['lines'][-8:]}. Check firmware read command."
                )
            if len(values) != 1:
                raise RuntimeError(
                    "Multiple readings per request. Raw burst saved without invented sample times."
                )
            record["energy"] = values[0][1]
            return values[0]
        finally:
            if pending:
                record["partial_hex"] = pending.hex()
            record["response_s"] = round(time.monotonic() - start, 4)
            ser.timeout = old_timeout


def make_kinetic_acquirer(mgr: Any):
    def acquire(
        req: Any, emit: Callable[[dict[str, float]], None], stop_event: Any
    ) -> None:
        eht = int(getattr(req, "eht", 300))
        duration_s = float(getattr(req, "duration_s", 30.0))
        interval_s = max(float(getattr(req, "sample_interval_s", 1.0)), 0.25)

        replies = getattr(req, "_kinetic_replies", [])
        recorded_samples: list[dict[str, float]] = []

        if not getattr(req, "wavelength_locked", False):
            raise RuntimeError("Position the monochromator before reading energy")
        ack = []
        with mgr._lock:
            exchange(mgr._ser, f"STEHT,{eht}", 20, ack.append)
        if stop_event is not None and stop_event.is_set():
            return
        if ack:
            raise RuntimeError(f"EHT unconfirmed: {ack}")
        time.sleep(0.35)

        start_ts = time.monotonic()
        next_sample_ts = start_ts
        while (time.monotonic() - start_ts) <= duration_s:
            if stop_event is not None and stop_event.is_set():
                break
            now = time.monotonic()
            if now < next_sample_ts:
                time.sleep(min(0.05, next_sample_ts - now))
                continue

            elapsed = round(now - start_ts, 3)
            record = {"request_s": elapsed}
            replies.append(record)
            result = read_energy(mgr, None, start_ts, record)
            if result is None or (stop_event is not None and stop_event.is_set()):
                return
            received, energy = result
            if received > duration_s and recorded_samples:
                break
            if received > duration_s:
                raise RuntimeError(
                    f"Detector response at {received}s outside {duration_s}s window. Raw reply saved."
                )
            sample = {
                "x": received,
                "_received": start_ts + received,
                "y": float(energy[getattr(req, "channel", "sample_hcl")]),
                **energy,
            }
            recorded_samples.append(sample)
            emit(sample)
            next_sample_ts = max(next_sample_ts + interval_s, now + interval_s)

        if not recorded_samples and not (
            stop_event is not None and stop_event.is_set()
        ):
            raise RuntimeError("No kinetic samples received")
        if (
            len(recorded_samples) == 1
            and interval_s < duration_s
            and not (stop_event and stop_event.is_set())
        ):
            raise RuntimeError(
                "Only one measurement. Insufficient data for a kinetic series."
            )

    return acquire
