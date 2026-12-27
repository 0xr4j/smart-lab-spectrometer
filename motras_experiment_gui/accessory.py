"""SL1 bench compatibility and SL2 sensor and output controller."""

import math
import os
from pathlib import Path
import threading
import time
from typing import Literal
import serial
from fastapi import HTTPException
from pydantic import BaseModel, Field

# Commission an actual controller by supplying its identity and reviewed limits.
DEVICES = {
    "BENCH": {"light_pct": (0, 100), "temperature_C": (15, 40), "field_V_cm": (-10, 10)}
}


CHANNELS = (
    "light_pct",
    "temperature_C",
    "supply_on",
    "voltage_V",
    "field_V_cm",
    "coil_A",
    "home",
    "excitation_nm",
)
FIELDS = (
    "rtd_C",
    "thermocouple_C",
    "temperature_C",
    "target_C",
    "heater_on",
    "light_pct",
    "supply_on",
    "set_V",
    "voltage_V",
    "current_A",
    "field_V_cm",
    "coil_A",
    "Bz_mT",
    "excitation_nm",
    "motion",
    "model",
)


TAGS = ("sample_id", "report_ms", "rtd_ms", "tc_ms", "hall_ms", "smu_ms", "feedback_ms")


def parse_v2(line):
    tokens = line.split()
    tags = {}
    if len(tokens) == 3 + len(FIELDS) + len(TAGS):
        tags = dict(zip(TAGS, map(int, tokens[-len(TAGS) :])))
        if any(v < 0 or v >= 2**32 for v in tags.values()):
            raise ValueError("Invalid controller time tag")
        tokens = tokens[: -len(TAGS)]
    if (
        len(tokens) != 3 + len(FIELDS)
        or tokens[0] != "S2"
        or tokens[1] not in ("0", "1")
    ):
        raise ValueError("Malformed SL2 frame")
    armed = tokens[1] == "1"
    fault = tokens[2]
    if fault not in (
        "OK",
        "PERMIT",
        "TEMP",
        "HALL",
        "STALE",
        "TIMEOUT",
        "HEAT_TIME",
        "SMU",
        "REJECT",
        "FRAME",
        "COMMAND",
        "MONITOR",
        "HOME",
    ) or (armed and fault != "OK"):
        raise ValueError("Invalid SL2 status")
    data = {k: None if v == "-" else float(v) for k, v in zip(FIELDS, tokens[3:])}
    if any(x is not None and not math.isfinite(x) for x in data.values()):
        raise ValueError("Nonfinite telemetry")
    if any(data[k] not in (None, 0, 1) for k in ("heater_on", "supply_on")):
        raise ValueError("Invalid switch status")
    if not armed and any(
        data[k] not in (None, 0)
        for k in ("heater_on", "supply_on", "light_pct", "set_V", "coil_A", "motion")
    ):
        raise ValueError("Output request persists while disarmed")
    return dict(data, armed=armed, fault=fault, **tags)


class Commissioned(BaseModel):
    model_config = {"allow_inf_nan": False, "extra": "forbid"}
    identity: str = Field(pattern=r"^LAB_[A-Z0-9_]{1,30}$")
    limits: dict[
        Literal[
            "light_pct",
            "temperature_C",
            "field_V_cm",
            "supply_on",
            "voltage_V",
            "coil_A",
            "home",
            "excitation_nm",
        ],
        tuple[float, float],
    ]
    watchdog_and_interlocks_verified: Literal[True]


def register(path):
    spec = Commissioned.model_validate_json(Path(path).read_text(encoding="utf8"))
    if not spec.limits or any(lo >= hi for lo, hi in spec.limits.values()):
        raise ValueError("Commissioned limits must be increasing")
    if "light_pct" in spec.limits:
        lo, hi = spec.limits["light_pct"]
        if not 0 <= lo < hi <= 100:
            raise ValueError("Invalid light percentage limits")
    if "supply_on" in spec.limits and spec.limits["supply_on"] != (0, 1):
        raise ValueError("SSR must use binary limits")
    if "coil_A" in spec.limits and spec.limits["coil_A"][0] < 0:
        raise ValueError("Coil current cannot be negative")
    if "excitation_nm" in spec.limits:
        spec.limits["home"] = (0, 1)
    DEVICES[spec.identity] = spec.limits


if os.getenv("SMARTLAB_CONTROLLER"):
    register(os.environ["SMARTLAB_CONTROLLER"])


class Action(BaseModel):
    op: Literal["connect", "close", "read", "arm", "set", "off"]
    port: str = ""
    key: str = ""
    value: float = Field(default=0, allow_inf_nan=False)


class Accessory:
    def __init__(self):
        self.lock = threading.Lock()
        self.timed = False
        self.session = 0
        self.observer = None
        self.ser = None
        self.last = None
        self.owner = None
        self.port = ""

    def snapshot(self):
        last = self.last
        if last and time.monotonic() - last[0] <= 2:
            return {**last[1], "age_s": round(time.monotonic() - last[0], 3)}
        return None

    def request(self, command):
        self.ser.write((command + "\n").encode("ascii"))
        line = self.ser.readline(320)
        if not line.endswith(b"\n"):
            raise ValueError("No complete Arduino reply")
        return line.decode("ascii").strip()

    def close(self):
        identified = self.owner is not None
        ser, self.ser = self.ser, None
        self.owner = self.last = None
        self.timed = False
        self.port = ""
        if ser:
            try:
                if identified:
                    ser.write(b"OFF\n")
            finally:
                ser.close()

    def remember(self, data, sent):
        received = time.monotonic()
        if self.timed and "sample_id" not in data:
            raise ValueError("Missing controller timestamps")
        self.last = received, data
        if self.observer:
            self.observer(sent, received, data)

    def poll(self, session):
        # POLL is read-only and does not refresh the hardware watchdog.
        with self.lock:
            if not self.ser or session != self.session or not self.timed:
                return False
            sent = time.monotonic()
            try:
                data = parse_v2(self.request("POLL"))
                self.remember(dict(data, device=self.device), sent)
            except Exception:
                self.close()
                raise
            return True

    def act(self, a, client):
        with self.lock:
            if self.owner and self.owner != client and a.op not in ("off", "close"):
                raise HTTPException(409, "Another tab owns the controller")
            try:
                if a.op == "close":
                    self.close()
                    return {"connected": False}
                if a.op == "connect":
                    if self.ser:
                        raise HTTPException(409, "Close the existing connection first")
                    self.ser = serial.Serial(
                        a.port, 115200, timeout=1.8, write_timeout=0.5
                    )
                    self.port = a.port
                    time.sleep(2)
                    self.ser.reset_input_buffer()
                    hello = self.request("ID?")
                    words = hello.split()
                    self.session += 1
                    self.timed = (
                        len(words) == 4
                        and words[:2] == ["SL2", "LAB_AVR"]
                        and words[-1] == "TIME1"
                    )
                    if self.timed:
                        words.pop()
                    self.v2 = len(words) == 3 and words[:2] == ["SL2", "LAB_AVR"]
                    if self.v2:
                        self.device = "LAB_AVR"
                        mask = int(words[2])
                        if not 0 <= mask < 256:
                            raise ValueError("Invalid capability mask")
                        self.limits = {
                            k: v
                            for k, v in DEVICES.get(self.device, {}).items()
                            if mask & (1 << CHANNELS.index(k))
                        }
                    elif hello in ["SL1 " + key for key in DEVICES if key != "LAB_AVR"]:
                        self.device = words[1]
                        self.limits = DEVICES[self.device]
                    else:
                        raise ValueError("Unrecognized controller")
                    self.owner = client
                if not self.ser:
                    raise HTTPException(409, "Connect a compatible controller first")
                limits = self.limits
                if a.op == "arm" and not limits:
                    raise HTTPException(
                        409, "Monitor only. No matching commissioned outputs."
                    )
                command = {
                    "connect": "OFF",
                    "arm": "ARM",
                    "read": "READ",
                    "off": "OFF",
                }.get(a.op)
                if a.op == "set":
                    if not (self.snapshot() or {}).get("armed"):
                        raise ValueError("Arm locally before requesting a setpoint")
                    if (
                        a.key not in limits
                        or not limits[a.key][0] <= a.value <= limits[a.key][1]
                    ):
                        raise ValueError("Outside commissioned limits")
                    if a.key == "home" and a.value != 1:
                        raise ValueError("Home requires explicit confirmation")
                    if a.key == "supply_on" and a.value not in (0, 1):
                        raise ValueError("Use 0 or 1 for SSR")
                    command = f"SET {a.key} {a.value}"
                sent = time.monotonic()
                line = self.request(command)
                if self.v2:
                    data = parse_v2(line)
                    if command == "OFF" and data["armed"]:
                        raise ValueError("OFF not acknowledged")
                    if a.op in ("arm", "set") and not data["armed"]:
                        raise ValueError("Controller refused request: " + data["fault"])
                    self.remember(dict(data, device=self.device), sent)
                    return dict(connected=True, limits=limits, **self.last[1])
                tag, armed, *fields = line.split()
                values = list(map(float, fields))
                if (
                    tag != "STATE"
                    or armed not in ("0", "1")
                    or len(values) != 3
                    or not all(math.isfinite(v) for v in values)
                    or (command == "OFF" and armed != "0")
                    or (a.op in ("arm", "set") and armed != "1")
                ):
                    raise ValueError("Fault or unexpected controller state")
                data = dict(zip(("light_pct", "temperature_C", "field_V_cm"), values))
                self.remember(dict(data, armed=armed == "1", device=self.device), sent)
                return dict(connected=True, limits=limits, **self.last[1])
            except HTTPException:
                raise
            except Exception as exc:
                self.close()
                raise HTTPException(409, str(exc)) from exc
