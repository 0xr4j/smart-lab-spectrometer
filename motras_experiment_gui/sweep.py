"""Native Motras scans, with display-only wavelength transforms."""

import json
import math
import time
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "d2_checks"
FIT = json.loads(
    (DATA / "reference_comparison/summary.json").read_text(encoding="utf8")
)
SCALES = {"nominal": [0.1, 0], "d2": FIT["d2"], "reference": FIT["fit"]}
ANCHORS = [p[0] for p in FIT["pairs"][::2]]


def calibration(req):
    if req.profile == "manual":
        if not req.anchors:
            raise ValueError("Two calibration anchors required")
        p, q, r, s = req.anchors
        if not (2000 <= p < r <= 10000 and 0 < q < s):
            raise ValueError("Use increasing step and wavelength pairs")
        a = (s - q) / (r - p)
        b = q - a * p
        if not math.isfinite(a) or not math.isfinite(b) or a <= 0:
            raise ValueError("Invalid calibration")
    else:
        a, b = SCALES[req.profile]
    return [a, b + req.axis_offset_nm]


def axis(step, profile, coefficients=None, anchors=None):
    a, b = coefficients or SCALES[profile]
    limits = anchors or ANCHORS
    return dict(
        step=step,
        x=round(a * step + b, 6),
        extrapolated=profile != "nominal" and not limits[0] <= step <= limits[1],
    )


def bounds(req):
    a, b = calibration(req)
    if req.range_unit == "nm":
        start = math.floor((req.start_lambda - b) / a + 0.5)
        end = math.floor((req.end_lambda - b) / a + 0.5)
        if req.start_lambda >= req.end_lambda or not 2000 <= start < end <= 10000:
            raise ValueError("Selected wavelength range falls outside motor limits")
        return start, end
    if req.range_unit == "steps":
        if not 2000 <= req.step_from < req.step_to <= 10000:
            raise ValueError("Invalid motor range")
        return req.step_from, req.step_to
    offset = 0 if req.offset_applied else req.zero_offset_nm
    start, end = (
        round((nm + offset) * 10) for nm in (req.start_lambda, req.end_lambda)
    )
    if not 2000 <= start < end <= 10000:
        raise ValueError("Select ascending motor bounds within 2000 to 10000 steps")
    return start, end


def exchange(ser, command, seconds, receive):
    if getattr(ser, "in_waiting", 0):
        raise RuntimeError("Unexpected pending data before " + command)
    ser.write(f"<{command}>\r\n".encode("ascii"))
    deadline = time.monotonic() + seconds
    pending = bytearray()
    busy = False
    while time.monotonic() < deadline:
        pending.extend(ser.readline())
        if len(pending) > 256:
            raise RuntimeError("Oversized scan line")
        if not pending.endswith(b"\n"):
            continue
        line = pending.decode("ascii").strip()
        pending.clear()
        if not line:
            continue
        if command == "GTFRMV" and not busy and line == "<AAS is ready>":
            continue
        if line == "BUSY":
            busy = True
        elif line == "READY" and busy:
            return
        elif not busy or line.upper().startswith(("ERROR", "FAIL", "UNKNOWN", "NACK")):
            raise RuntimeError(f"{command} unexpected response {line}")
        else:
            receive(line)
    raise RuntimeError(
        f"{command} missing READY. Check instrument idle before reconnecting."
    )


def make_spectrum_acquirer(mgr):
    def acquire(req, emit, stop):
        start, end = bounds(req)
        coeff = calibration(req)
        limits = req.anchors[::2] if req.profile == "manual" else None
        stride = max(1, math.floor(req.output_nm / coeff[0] + 0.5))
        first = {}
        begin = time.monotonic()
        with mgr._lock:
            ser = mgr._ser
            if not ser or not ser.is_open:
                raise RuntimeError("Spectrometer disconnected")
            for sweep in range(1, 3 if req.scan_speed == "slow" else 2):
                if stop.is_set():
                    return
                echo = []
                exchange(ser, f"SCNSTR,{start}", 180, echo.append)
                if echo != [str(start)]:
                    raise RuntimeError(f"Scan start mismatch {echo}")
                if stop.is_set():
                    return
                ack = []
                exchange(ser, f"STEHT,{int(req.eht)}", 20, ack.append)
                if ack:
                    raise RuntimeError(f"Unrecognized EHT reply {ack}")
                if stop.wait(2):
                    return
                expected = end - 1
                errors = []

                def collect(line):
                    nonlocal expected
                    try:
                        pos, field, value = line.split(",")
                        step, controller, energy = int(pos), float(field), int(value)
                        if step != expected or not math.isfinite(controller):
                            raise ValueError()
                    except ValueError:
                        if not errors:
                            errors.append(f"Expected step {expected}, received {line}")
                        return
                    expected -= 1
                    if sweep == 1:
                        first[step] = energy
                    emit(
                        {
                            **axis(step, req.profile, coeff, limits),
                            "on_grid": (step - start) % stride == 0,
                            "controller": controller,
                            "elapsed_s": round(time.monotonic() - begin, 4),
                            "pass_no": sweep,
                            "_received": time.monotonic(),
                            "raw": energy,
                            "y": (energy + first[step]) / 2,
                            "clipped": max(first[step], energy) >= 4094,
                        }
                    )

                # No verified abort frame. Drain an in-flight sweep even after Stop.
                exchange(ser, f"PTHCLG,{end}", 1800, collect)
                if errors or expected != start - 1:
                    raise RuntimeError(
                        errors[0]
                        if errors
                        else f"Missing points through step {expected}"
                    )

    return acquire
