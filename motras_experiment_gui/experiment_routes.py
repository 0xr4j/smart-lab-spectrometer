from __future__ import annotations

import csv
import sys
from functools import wraps
from typing import Literal
from serial.tools.list_ports import comports
from .sweep import DATA, FIT, SCALES, bounds
from .accessory import Accessory, Action, FIELDS, TAGS
from .synchronization import Timeline, SyncTimeout
from .sweep import exchange, calibration

import io
import json
import re
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse, StreamingResponse
from pydantic import BaseModel, Field

from .motras_hardware import ENERGY_FIELDS, read_energy
from .serial_manager import SerialPortManager

# Module-level state for the most recent wavelength lock and live preview reading.
_LAST_LOCK_STATE: dict[str, Any] = {}
_STATE_LOCK = threading.Lock()


def _prep_ser_for_lock(ser_obj: Any) -> None:
    """Put serial control lines in a safe state and reject stale input before framing."""
    if ser_obj is None:
        return
    for attr in ("dtr", "rts"):
        try:
            setattr(ser_obj, attr, False)
        except Exception:
            pass
    if getattr(ser_obj, "in_waiting", 0):
        raise HTTPException(502, "Unexpected pending data before positioning")


_PREVIEW_STATE: dict[str, Any] = {
    "monitoring": False,
    "recording": False,
    "latest_y": None,
    "steps": None,
    "effective_lambda_nm": None,
}


class SerialConnectReq(BaseModel):
    port: str = "COM7"
    baud: int | None = None
    baudrate: int | None = None


class LockWavelengthReq(BaseModel):
    model_config = {"allow_inf_nan": False}
    target_lambda: float = 500.0
    zero_offset_nm: float = 0.0
    eht: int | None = Field(None, ge=0, le=600)
    port: str | None = None
    baud: int | None = None
    timeout_s: float = Field(180, gt=0, le=600)


class CreateExperimentReq(BaseModel):
    title: str = Field(..., min_length=1)


class RenameExperimentReq(BaseModel):
    title: str = Field(..., min_length=1)


class AnalysisReq(BaseModel):
    baseline_mode: str = "none"
    peak_window_nm: list[float] = Field(default_factory=lambda: [365.0, 395.0])
    notes: str = ""
    plot: str = "counts"
    reference_type: str = "transmission"
    standard_pct: float = Field(100, gt=0, le=100)
    detector: str = "recorded"
    overlay: bool = False
    selected_runs: dict[str, str] = Field(default_factory=dict)


class StartRunReq(BaseModel):
    model_config = {"allow_inf_nan": False}
    mode: str | None = None
    kind: str = "scan"
    role: str = Field(default="sample", pattern=r"^[A-Za-z0-9_ -]{1,48}$")
    port: str = "COM7"
    baud: int = 9600
    eht: int = Field(300, ge=0, le=600)
    profile: Literal["nominal", "reference", "d2", "manual"] = "nominal"
    range_unit: Literal["legacy", "steps", "nm"] = "legacy"
    step_from: int = 2000
    step_to: int = 10000
    output_nm: float = Field(0, ge=0, le=1000)
    anchors: tuple[float, float, float, float] | None = None
    axis_offset_nm: float = Field(0, ge=-1000, le=1000)
    geometry: Literal["reflection", "transmission", "emission"] = "emission"
    run_name: str = Field("", max_length=120)
    technique: Literal["PL", "EL", "TL", "CL", "D2", "Other", "Spectrum"] = "Other"
    scan_speed: Literal["fast", "slow"] = "fast"
    channel: Literal[
        "sample_hcl",
        "sample_d2",
        "sample_dark",
        "reference_hcl",
        "reference_d2",
        "reference_dark",
    ] = "sample_hcl"
    conditions: str = Field("", max_length=2000)
    log_accessory: bool = False
    sync_channel: Literal[
        "temperature_C",
        "rtd_C",
        "thermocouple_C",
        "voltage_V",
        "current_A",
        "Bz_mT",
        "field_V_cm",
    ] = "temperature_C"
    sync_mode: Literal["nearest", "previous"] = "nearest"
    sync_window_ms: int = Field(750, ge=10, le=2000)
    sync_target: float | None = None
    sync_tolerance: float = Field(0.5, gt=0)
    sync_hold_s: float = Field(3, ge=1, le=600)
    sync_timeout_s: float = Field(120, ge=2, le=3600)
    eta_s_per_tick: float = 0.05
    start_lambda: float = 400.0
    end_lambda: float = 410.0
    step_lambda: float = 1.0
    target_lambda: float = 375.0
    zero_offset_nm: float = 0.0
    sample_interval_s: float = 0.2
    duration_s: float = 2.0
    allow_simulation: bool = False
    skip_prelock: bool = False
    already_locked: bool = False
    wavelength_locked: bool = False
    locked_steps: int | None = None
    # Public field so Pydantic parses and serializes offset state cleanly.
    offset_applied: bool = False

    def resolved_mode(self) -> str:
        return (self.mode or self.kind or "scan").strip().lower()


@dataclass
class ActiveRun:
    run_id: str
    exp_id: str
    mode: str
    stop_event: threading.Event
    points_lock: threading.Lock = field(default_factory=threading.Lock)
    status: str = "running"
    points: list[dict[str, float]] = field(default_factory=list)
    done: bool = False
    error: str | None = None
    params: dict = field(default_factory=dict)
    phase: str = "idle"
    completion_reason: str = "none"
    positioning: dict[str, Any] = field(default_factory=dict)


class ExperimentStore:
    def __init__(self, storage_dir: Path) -> None:
        self.storage_dir = Path(storage_dir)
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def _exp_path(self, exp_id: str) -> Path:
        if not re.fullmatch(r"exp_[a-zA-Z0-9_-]+", exp_id):
            raise HTTPException(404, "Invalid experiment identifier")
        safe = exp_id
        return self.storage_dir / f"{safe}.json"

    def list_experiments(self) -> list[dict[str, Any]]:
        with self._lock:
            items: list[dict[str, Any]] = []
            for p in sorted(self.storage_dir.glob("exp_*.json")):
                try:
                    data = json.loads(p.read_text(encoding="utf-8"))
                    items.append(
                        {
                            "exp_id": data["exp_id"],
                            "title": data["title"],
                            "run_count": len(data.get("runs", [])),
                        }
                    )
                except Exception:
                    continue
            return items

    def create(self, title: str) -> dict[str, Any]:
        with self._lock:
            exp_id = f"exp_{time.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
            doc = {
                "exp_id": exp_id,
                "title": title.strip(),
                "analysis": {
                    "baseline_mode": "none",
                    "peak_window_nm": [365.0, 395.0],
                    "notes": "",
                },
                "runs": [],
            }
            self._exp_path(exp_id).write_text(
                json.dumps(doc, indent=2), encoding="utf-8"
            )
            return doc

    def get(self, exp_id: str) -> dict[str, Any]:
        with self._lock:
            p = self._exp_path(exp_id)
            if not p.exists():
                raise KeyError(exp_id)
            return json.loads(p.read_text(encoding="utf-8"))

    def save(self, doc: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            p = self._exp_path(doc["exp_id"])
            tmp = p.with_suffix(".tmp")
            tmp.write_text(json.dumps(doc, allow_nan=False), encoding="utf-8")
            tmp.replace(p)
            return doc

    def delete(self, exp_id: str) -> None:
        with self._lock:
            p = self._exp_path(exp_id)
            if p.exists():
                p.unlink()


def _resolve_ui_path() -> Path:
    return Path(__file__).resolve().parent / "ui_experiment.html"


def _try_reuse_aas_serial(
    port: str,
    baud: int,
    shared_provider: Callable[[], dict[str, Any] | None] | None = None,
) -> dict[str, Any] | None:
    if shared_provider is None:
        return None
    try:
        info = shared_provider()
    except Exception:
        return None
    if not isinstance(info, dict) or not info.get("connected"):
        return None

    target = (port or "").strip().upper()
    cur = str(info.get("port") or "").strip().upper()
    if target and cur and target != cur:
        return None

    baud_val = int(info.get("baudrate") or info.get("baud") or baud or 9600)
    return {
        "connected": True,
        "port": cur or target or "COM7",
        "baud": baud_val,
        "baudrate": baud_val,
        "shared_from": info.get("shared_from") or "motras_aas",
    }


def build_experiment_router(
    storage_dir: Path,
    acquire_spectrum_fn: Callable[
        [StartRunReq, Callable[[dict[str, float]], None], threading.Event], None
    ]
    | None = None,
    acquire_kinetic_fn: Callable[
        [StartRunReq, Callable[[dict[str, float]], None], threading.Event], None
    ]
    | None = None,
    serial_manager: SerialPortManager | None = None,
    aas_serial_provider: Callable[[], dict[str, Any] | None] | None = None,
    position_wavelength_fn: Callable[[StartRunReq, threading.Event], None]
    | None = None,
    abort_hardware_fn: Callable[[StartRunReq, str], None] | None = None,
) -> APIRouter:
    router = APIRouter()
    store = ExperimentStore(storage_dir)
    serial_mgr = serial_manager if serial_manager is not None else SerialPortManager()
    active_runs: dict[str, ActiveRun] = {}
    runs_lock = threading.Lock()
    ui_path = _resolve_ui_path()
    accessory = Accessory()
    gate = threading.Lock()
    fault = threading.Event()

    def exclusive(fn):
        @wraps(fn)
        def guarded(*args, **kwargs):
            if not gate.acquire(False):
                raise HTTPException(409, "Instrument command in progress")
            try:
                if any(not r.done for r in active_runs.values()):
                    raise HTTPException(409, "Acquisition in progress")
                command = fn.__name__
                if (
                    command in ("home_only", "start_run", "lock_wavelength", "preview_reading")
                    and fault.is_set()
                ):
                    raise HTTPException(
                        409, "Check idle state and reconnect after acquisition failure"
                    )
                try:
                    out = fn(*args, **kwargs)
                except HTTPException as exc:
                    if command == "preview_reading" and exc.status_code >= 500:
                        fault.set()
                    raise
                if command == "serial_disconnect":
                    fault.clear()
                return out
            finally:
                gate.release()

        return guarded

    @router.get("/api/studio/info")
    def info():
        active = next((r for r in list(active_runs.values()) if not r.done), None)
        return dict(
            controller_protocol=2,
            sync_version=1,
            workflow_version=2,
            positioning_command="GOTOST",
            home_command="SEEK0",
            scales=SCALES,
            calibration=FIT,
            ports=[p.device for p in comports()],
            active=dict(
                exp=active.exp_id,
                run=active.run_id,
                mode=active.mode,
                params=active.params,
            )
            if active
            else None,
            serial=None if active else serial_mgr.status(),
        )

    @router.get("/api/studio/saved/{name}")
    def saved(name: Literal["wide", "high"]):
        folder = "20261227_133933" if name == "wide" else "20261227_140052_eht600"
        with (DATA / folder / "spectrum.csv").open() as f:
            return [
                dict(
                    step=int(r["motor_position"]),
                    raw=int(r["raw_energy"]),
                    y=int(r["raw_energy"]),
                    elapsed_s=float(r["elapsed_s"]),
                    clipped=int(r["raw_energy"]) >= 4094,
                )
                for r in csv.DictReader(f)
            ]

    @router.post("/api/studio/accessory")
    def control(a: Action, client: str):
        if not client or len(client) > 100:
            raise HTTPException(400, "Client identifier required")
        if a.op == "connect":
            with gate:
                if any(not r.done for r in active_runs.values()):
                    raise HTTPException(409, "Wait for acquisition to finish")
                if a.port not in [p.device for p in comports()] or a.port in (
                    "COM12",
                    serial_mgr.status()["port"],
                ):
                    raise HTTPException(409, "Choose a separate Arduino port")
                return accessory.act(a, client)
        return accessory.act(a, client)

    def _position_wavelength(
        steps: int | None, timeout_s: float = 180.0, eht: int | None = None, stop=None
    ) -> dict[str, Any]:
        """Vendor arduino.GotoStep takes an absolute integer monochromator step."""
        if steps is not None and not 2000 <= steps <= 10000:
            raise HTTPException(422,"Motor target outside travel")
        st = serial_mgr.status()
        if not st.get("connected"):
            raise HTTPException(status_code=409, detail="Serial port is not connected")

        with serial_mgr._lock:
            ser = getattr(serial_mgr, "_ser", None)
            if ser is None or not getattr(ser, "is_open", False):
                raise HTTPException(
                    status_code=409,
                    detail="Serial connection is attached in shared mode without an open _ser handle; reconnect directly first",
                )

            old_timeout = getattr(ser, "timeout", None)
            old_dtr = getattr(ser, "dtr", None)
            old_rts = getattr(ser, "rts", None)
            lines: list[str] = []
            try:
                _prep_ser_for_lock(ser)
                ser.timeout = 0.5

                def _send_and_collect(
                    frame: str, wait_s: float, positioning: bool = False
                ) -> list[str]:
                    ser.write((frame + "\r\n").encode("ascii", errors="ignore"))
                    if hasattr(ser, "flush"):
                        ser.flush()
                    out: list[str] = []
                    saw_busy = False
                    saw_ready = False
                    deadline = time.monotonic() + wait_s
                    while time.monotonic() < deadline:
                        raw = ser.readline()
                        if not raw:
                            continue
                        txt = raw.decode("ascii", errors="ignore").strip()
                        if not txt:
                            continue
                        out.append(txt)
                        if txt == "BUSY":
                            saw_busy = True
                        elif txt.upper().startswith(("UNKNOWN", "ERR", "FAIL", "NACK")):
                            raise HTTPException(502, f"{frame} rejected: {out}")
                        elif txt == "READY":
                            saw_ready = True
                            break
                    if not saw_ready:
                        raise HTTPException(504, f"No READY after {frame}: {out}")
                    if positioning and not saw_busy:
                        raise HTTPException(502, f"Missing BUSY for {frame}: {out}")
                    return out

                started = time.monotonic()
                home_lines = _send_and_collect("<SEEK0>", float(timeout_s), positioning=True)
                home = dict(command="<SEEK0>", lines=home_lines, elapsed_s=round(time.monotonic()-started,3),
                            mechanical_position_verified=False, port=st["port"])
                if [line for line in home_lines if line != "<SEEK0>"] != ["BUSY", "SPECZERO", "READY"]:
                    raise HTTPException(502, f"Zero not confirmed: {home_lines}. Target move withheld.")
                if steps is None:
                    return home
                if stop is not None and stop.is_set():
                    return {"home":home, "mechanical_position_verified":False}
                if getattr(ser, "in_waiting", 0):
                    raise HTTPException(502,"Pending data after SEEK0. Target move withheld.")
                command = f"<GOTOST,{steps}>"
                lines.extend(
                    _send_and_collect(command, float(timeout_s), positioning=True)
                )
                elapsed = round(time.monotonic() - started, 3)
                # A command echo alone cannot establish physical position.
                payload = [line for line in lines if line not in ("BUSY", "READY", command)]
                if payload and payload != [str(steps)]:
                    raise HTTPException(502, f"Unexpected motor position reply to {command}: {lines}")
                echoed_steps = [steps] if payload else []
                if eht is not None:
                    lines.extend(_send_and_collect(f"<STEHT,{int(eht)}>", 20.0))
            finally:
                if old_timeout is not None:
                    try:
                        ser.timeout = old_timeout
                    except Exception:
                        pass
                for attr, val in (("dtr", old_dtr), ("rts", old_rts)):
                    if val is not None:
                        try:
                            setattr(ser, attr, val)
                        except Exception:
                            pass

        return {
            "command": command,
            "port": st["port"],
            "steps": steps,
            "home": home,
            "echoed_steps": echoed_steps,
            "lines": lines,
            "elapsed_s": elapsed,
            "mechanical_position_verified": False,
        }

    @router.get("/experiment", response_class=HTMLResponse)
    def experiment_ui(view: str = "studio") -> HTMLResponse:
        if view == "studio":
            html = ui_path.with_name("studio.html").read_text(encoding="utf8")
            if getattr(sys, "frozen", False):
                html = html.replace("const portable = false;", "const portable = true;")
            return HTMLResponse(html)
        if not ui_path.exists():
            raise HTTPException(status_code=404, detail="ui_experiment.html not found")
        return HTMLResponse(ui_path.read_text(encoding="utf-8"))

    @router.get("/api/experiments/serial/status")
    def serial_status() -> dict[str, Any]:
        active = next((r for r in list(active_runs.values()) if not r.done), None)
        if active:
            return dict(
                connected=True,
                busy=True,
                port=active.params["port"],
                baud=active.params["baud"],
            )
        st = serial_mgr.status()
        if st.get("connected"):
            return st
        shared = _try_reuse_aas_serial(
            "", int(st.get("baud") or 9600), aas_serial_provider
        )
        if shared is not None:
            return shared
        return st

    @router.post("/api/studio/firmware")
    @exclusive
    def firmware_check():
        if fault.is_set():
            raise HTTPException(409, "Reconnect after checking instrument idle")
        with serial_mgr._lock:
            ser = serial_mgr._ser
            if not ser or not ser.is_open:
                raise HTTPException(409, "Connect the spectrometer first")
            lines = []
            try:
                exchange(ser, "GTFRMV", 5, lines.append)
                if len(lines) != 1 or not re.fullmatch(r"\d+(?:\.\d+)+", lines[0]):
                    raise ValueError("Unexpected version reply")
                return dict(port=serial_mgr._port, firmware=lines[0], reply="READY")
            except Exception as exc:
                fault.set()
                raise HTTPException(502, str(exc)) from exc

    @router.post("/api/experiments/serial/connect")
    @exclusive
    def serial_connect(req: SerialConnectReq) -> dict[str, Any]:
        with runs_lock:
            if any(not r.done for r in active_runs.values()):
                raise HTTPException(409, "Acquisition in progress")
        with _STATE_LOCK:
            _LAST_LOCK_STATE.clear()
        port = (req.port or "COM7").strip().upper()
        if port == accessory.port:
            raise HTTPException(409, "Port in use by Arduino")
        baud = int(req.baudrate or req.baud or 9600)
        shared = _try_reuse_aas_serial(port, baud, aas_serial_provider)
        if shared is not None:
            serial_mgr.attach_shared(
                shared["port"], shared["baud"], shared["shared_from"]
            )
            return shared
        try:
            return serial_mgr.connect(port, baud, timeout_s=0.25)
        except Exception as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @router.post("/api/experiments/serial/disconnect")
    @exclusive
    def serial_disconnect() -> dict[str, Any]:
        with runs_lock:
            if any(not r.done for r in active_runs.values()):
                raise HTTPException(409, "Acquisition in progress")
        with _STATE_LOCK:
            _LAST_LOCK_STATE.clear()
        return serial_mgr.disconnect()

    @router.post("/api/experiments/serial/seek-zero")
    @exclusive
    def home_only(req: dict[str, str]):
        if req != {"command":"SEEK0"}:
            raise HTTPException(422, "Explicit zero seek required")
        with _STATE_LOCK:
            _LAST_LOCK_STATE.clear()
        return _position_wavelength(None)

    @router.post("/api/experiments/serial/lock-wavelength")
    @exclusive
    def lock_wavelength(req: LockWavelengthReq) -> dict[str, Any]:
        with runs_lock:
            if any(not r.done for r in active_runs.values()):
                raise HTTPException(409, "Acquisition in progress")
        with _STATE_LOCK:
            _LAST_LOCK_STATE.clear()
        effective_nm = float(req.target_lambda) + float(req.zero_offset_nm)
        steps = int(round(effective_nm * 10.0))

        if not 2000 <= steps <= 10000:
            raise HTTPException(422, "Target out of range")
        hw_res = _position_wavelength(
            steps=steps, timeout_s=float(req.timeout_s), eht=req.eht
        )
        lock_snapshot = {
            **hw_res,
            "controller_acknowledged": True,
            "port": hw_res["port"],
            "target_lambda_nm": float(req.target_lambda),
            "zero_offset_nm": float(req.zero_offset_nm),
            "effective_lambda_nm": effective_nm,
            "steps": steps,
            "echoed_steps": hw_res["echoed_steps"],
            "lines": hw_res["lines"],
            "locked_at": time.monotonic(),
        }
        with _STATE_LOCK:
            _LAST_LOCK_STATE.clear()
            _LAST_LOCK_STATE.update(lock_snapshot)
        return dict(lock_snapshot)

    @router.post("/api/experiments/serial/preview-reading")
    @exclusive
    def preview_reading(req: LockWavelengthReq) -> dict[str, Any]:
        with runs_lock:
            if any(not r.done for r in active_runs.values()):
                raise HTTPException(409, "Acquisition in progress")
        with _STATE_LOCK:
            prior = dict(_LAST_LOCK_STATE)
        steps = round((req.target_lambda + req.zero_offset_nm) * 10)
        if prior.get("steps") != steps or time.monotonic() - prior["locked_at"] >= 120:
            raise HTTPException(
                409, "Position the instrument at the requested wavelength first"
            )
        record = {}
        try:
            _, energy = read_energy(serial_mgr, None, time.monotonic(), record)
        except RuntimeError as exc:
            raise HTTPException(502, str(exc)) from exc
        return {
            **record,
            "reading": energy["sample_hcl"],
            "energy": energy,
            "steps": steps,
            "effective_lambda_nm": steps / 10,
            "monitoring": True,
            "recording": False,
        }

    @router.get("/api/experiments")
    def list_experiments() -> dict[str, Any]:
        return {"experiments": store.list_experiments()}

    @router.post("/api/experiments")
    def create_experiment(req: CreateExperimentReq) -> dict[str, Any]:
        return store.create(req.title)

    @router.get("/api/experiments/{exp_id}")
    def get_experiment(exp_id: str) -> dict[str, Any]:
        try:
            return store.get(exp_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Experiment not found") from exc

    @router.patch("/api/experiments/{exp_id}")
    @exclusive
    def rename_experiment(exp_id: str, req: RenameExperimentReq) -> dict[str, Any]:
        try:
            doc = store.get(exp_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Experiment not found") from exc
        doc["title"] = req.title.strip()
        return store.save(doc)

    @router.delete("/api/experiments/{exp_id}")
    @exclusive
    def delete_experiment(exp_id: str) -> dict[str, Any]:
        store.delete(exp_id)
        return {"deleted": exp_id}

    @router.put("/api/experiments/{exp_id}/analysis")
    @exclusive
    def save_analysis(exp_id: str, req: AnalysisReq) -> dict[str, Any]:
        try:
            doc = store.get(exp_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Experiment not found") from exc
        doc["analysis"] = req.model_dump()
        return store.save(doc)

    @router.get("/api/experiments/{exp_id}/export.csv")
    def export_csv(exp_id: str) -> StreamingResponse:
        try:
            doc = store.get(exp_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Experiment not found") from exc
        buf = io.StringIO()
        writer = csv.writer(buf)
        extra = (
            "step",
            "on_grid",
            "pass_no",
            "raw",
            "controller",
            "elapsed_s",
            "clipped",
            "extrapolated",
            "integrations",
            *ENERGY_FIELDS,
            "point_id",
            "host_s",
            "sync_delta_ms",
            "sync_quality",
        )
        aux = (
            "device",
            "armed",
            "fault",
            "frame_id",
            "rx_s",
            "rtt_ms",
            "sample_s",
            "age_s",
            *TAGS,
            *FIELDS,
        )
        writer.writerow(
            [
                "run_id",
                "mode",
                "role",
                "x",
                "y",
                "technique",
                "profile",
                "channel",
                "eht",
                "scan_speed",
                *extra,
                "sync_channel",
                *aux,
            ]
        )
        for run in doc.get("runs", []):
            for pt in run.get("points", []):
                writer.writerow(
                    [
                        run.get("run_id"),
                        run.get("mode"),
                        run.get("role"),
                        pt.get("x"),
                        pt.get("y"),
                        *(
                            run.get("params", {}).get(k)
                            for k in (
                                "technique",
                                "profile",
                                "channel",
                                "eht",
                                "scan_speed",
                            )
                        ),
                        *(pt.get(k) for k in extra),
                        run.get("params", {}).get("sync_channel"),
                        *((pt.get("accessory") or {}).get(k) for k in aux),
                    ]
                )
        return StreamingResponse(
            iter([buf.getvalue()]),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{exp_id}.csv"'},
        )

    def _run_worker(
        exp_id: str,
        run_obj: ActiveRun,
        req: StartRunReq,
        target_steps: int,
        already_at_target: bool,
    ) -> None:
        timeline = Timeline(accessory, req) if req.log_accessory else None

        def emit(pt):
            if timeline:
                timeline.stamp(pt)
            else:
                pt.pop("_received", None)
            with run_obj.points_lock:
                run_obj.points.append(pt)

        def trigger_hw_stop(reason: str) -> None:
            if callable(abort_hardware_fn):
                try:
                    abort_hardware_fn(req, reason)
                except Exception:
                    pass

        try:
            mode = run_obj.mode
            if timeline:
                timeline.start()
            if mode == "kinetic":
                if not already_at_target:
                    run_obj.phase = "positioning_wavelength"
                    if callable(position_wavelength_fn):
                        position_wavelength_fn(req, run_obj.stop_event)
                    else:
                        run_obj.positioning = _position_wavelength(target_steps, stop=run_obj.stop_event)
                req.wavelength_locked = True
                if run_obj.stop_event.is_set():
                    trigger_hw_stop("stopped_during_positioning")
                    run_obj.completion_reason = "stopped_during_positioning"
                    run_obj.status = "stopped"
                    return

            if timeline and req.sync_target is not None:
                run_obj.phase = "waiting_for_stability"
                timeline.stable(req, run_obj.stop_event)
            if run_obj.stop_event.is_set():
                run_obj.status = "stopped"
                run_obj.completion_reason = "stopped_before_acquisition"
                return
            run_obj.phase = "acquiring"
            if mode == "kinetic" and acquire_kinetic_fn is not None:
                req._kinetic_replies = []
                acquire_kinetic_fn(req, emit, run_obj.stop_event)
            elif mode != "kinetic" and acquire_spectrum_fn is not None:
                acquire_spectrum_fn(req, emit, run_obj.stop_event)
            elif req.allow_simulation:
                if mode == "kinetic":
                    steps_count = max(
                        1, int(req.duration_s / max(req.sample_interval_s, 0.05))
                    )
                    for i in range(steps_count):
                        if run_obj.stop_event.is_set():
                            break
                        t_s = round(i * req.sample_interval_s, 3)
                        y = 1000.0 + 15.0 * (1.0 - (0.85**i))
                        emit({"x": t_s, "y": round(y, 2)})
                        time.sleep(min(req.sample_interval_s, 0.25))
                else:
                    step = req.step_lambda if req.step_lambda > 0 else 1.0
                    x = req.start_lambda
                    while x <= req.end_lambda + 1e-9:
                        if run_obj.stop_event.is_set():
                            break
                        y = 1000.0 + 40.0 * (
                            (x - req.start_lambda)
                            / max(req.end_lambda - req.start_lambda, 1.0)
                        )
                        emit({"x": round(x, 2), "y": round(y, 2)})
                        x += step
                        time.sleep(0.05)
            else:
                raise RuntimeError(
                    "No hardware acquisition callback wired and simulation is disabled"
                )

            with run_obj.points_lock:
                point_count = len(run_obj.points)

            if run_obj.stop_event.is_set():
                trigger_hw_stop("stopped_by_user")
                run_obj.completion_reason = "stopped_by_user"
                run_obj.status = "stopped"
            elif not req.allow_simulation and point_count == 0:
                raise RuntimeError(
                    "Hardware acquisition returned 0 points (check Motras serial response/protocol)"
                )
            else:
                trigger_hw_stop("completed_cleanup")
                run_obj.completion_reason = "acquirer_returned"
                run_obj.status = "completed"
        except SyncTimeout as exc:
            run_obj.completion_reason = "synchronization"
            run_obj.status = "failed"
            run_obj.error = str(exc)
        except Exception as exc:
            fault.set()
            trigger_hw_stop("error_cleanup")
            run_obj.completion_reason = "exception"
            run_obj.status = "failed"
            run_obj.error = str(exc)
        finally:
            run_obj.phase = "saving"
            with run_obj.points_lock:
                saved_points = [dict(p) for p in run_obj.points]
            try:
                if timeline:
                    run_obj.phase = "finalizing_sync"
                timing = timeline.finish(saved_points) if timeline else None
                if timing:
                    with run_obj.points_lock:
                        run_obj.points = saved_points
                run_obj.phase = "done"
                doc = store.get(exp_id)
                doc.setdefault("runs", []).append(
                    {
                        "run_id": run_obj.run_id,
                        "mode": run_obj.mode,
                        "role": req.role,
                        "status": run_obj.status,
                        "phase": run_obj.phase,
                        "error": run_obj.error,
                        "params": req.model_dump(),
                        "scale_nm": calibration(req)
                        if run_obj.mode != "kinetic"
                        else None,
                        "verified": False,
                        "positioning": run_obj.positioning,
                        "signal": req.channel + "_raw"
                        if run_obj.mode == "kinetic"
                        else "spectrum",
                        "kinetic_replies": getattr(req, "_kinetic_replies", []),
                        "points": saved_points,
                        "synchronization": timing,
                    }
                )
                store.save(doc)
            except Exception as exc:
                run_obj.status = "failed"
                run_obj.error = f"Could not save run: {exc}"
            finally:
                run_obj.done = True

    @router.post("/api/experiments/{exp_id}/runs/start")
    @exclusive
    def start_run(exp_id: str, req: StartRunReq) -> dict[str, Any]:
        try:
            store.get(exp_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Experiment not found") from exc

        eff_target_nm = float(req.target_lambda) + (
            0.0 if req.offset_applied else float(req.zero_offset_nm or 0.0)
        )
        req_steps = int(round(eff_target_nm * 10.0))

        if req.resolved_mode() not in ("kinetic", "scan", "spectrum"):
            raise HTTPException(422, "Unknown acquisition mode")
        if req.resolved_mode() == "kinetic":
            if not (
                2000 <= req_steps <= 10000
                and 0 < req.duration_s <= 86400
                and req.sample_interval_s > 0
            ):
                raise HTTPException(422, "Check target and duration")
        else:
            try:
                lo, hi = bounds(req)
                req.step_from, req.step_to = lo, hi
                if req.range_unit != "legacy":
                    req.step_lambda = calibration(req)[0] * max(
                        1, int(req.output_nm / calibration(req)[0] + 0.5)
                    )
            except (OverflowError, ZeroDivisionError, ValueError) as exc:
                raise HTTPException(422, str(exc))
        if req.sync_target is not None and (
            not req.log_accessory
            or not accessory.timed
            or req.sync_hold_s >= req.sync_timeout_s
        ):
            raise HTTPException(
                422,
                "Stability requires timestamped Arduino firmware and a timeout longer than the hold",
            )
        if req.log_accessory:
            reading = accessory.snapshot()
            if (
                not reading
                or reading.get(req.sync_channel) is None
                or reading.get("fault", "OK") != "OK"
            ):
                raise HTTPException(
                    409, "Selected Arduino channel unavailable or faulted"
                )
        st = serial_mgr.status()
        if not st.get("connected") and (
            not req.allow_simulation or acquire_spectrum_fn or acquire_kinetic_fn
        ):
            raise HTTPException(409, "Spectrometer disconnected")
        if st.get("connected") and (
            st["port"] != req.port.strip().upper() or st["baud"] != req.baud
        ):
            raise HTTPException(409, "Check connected port and baud")
        with _STATE_LOCK:
            prior = dict(_LAST_LOCK_STATE)
            _LAST_LOCK_STATE.clear()
        matched_lock = bool(
            req.resolved_mode() == "kinetic"
            and st.get("connected")
            and prior.get("controller_acknowledged")
            and prior.get("port") == st["port"]
            and req_steps == prior.get("steps") == req.locked_steps
            and time.monotonic() - prior["locked_at"] < 120
        )
        already_at_target = matched_lock
        req.skip_prelock = req.already_locked = req.wavelength_locked = matched_lock

        run_id = f"run_{uuid.uuid4().hex[:8]}"
        stop_event = threading.Event()
        active = ActiveRun(
            params=req.model_dump(),
            run_id=run_id,
            exp_id=exp_id,
            mode=req.resolved_mode(),
            stop_event=stop_event,
        )
        with runs_lock:
            if any(not r.done for r in active_runs.values()):
                raise HTTPException(409, "Another run is active")
            if matched_lock:
                active.positioning = prior
            for old in list(active_runs)[:-3]:
                del active_runs[old]
            active_runs[run_id] = active

        threading.Thread(
            target=_run_worker,
            args=(exp_id, active, req, req_steps, already_at_target),
            daemon=True,
        ).start()
        return {
            "run_id": run_id,
            "status": "running",
            "mode": active.mode,
            "wavelength_locked": already_at_target,
            "matched_lock": matched_lock,
            "target_steps": req_steps,
        }

    @router.post("/api/experiments/{exp_id}/runs/{run_id}/stop")
    def stop_run(exp_id: str, run_id: str) -> dict[str, Any]:
        with runs_lock:
            active = active_runs.get(run_id)
        if active is None or active.exp_id != exp_id:
            raise HTTPException(status_code=404, detail="Run not found")
        active.stop_event.set()
        return {"run_id": run_id, "stopping": True}

    @router.get("/api/experiments/{exp_id}/runs/{run_id}/stream")
    def stream_run(exp_id: str, run_id: str) -> StreamingResponse:
        with runs_lock:
            active = active_runs.get(run_id)
        if active is None or active.exp_id != exp_id:
            raise HTTPException(status_code=404, detail="Run not found")

        def event_gen():
            sent = 0
            while True:
                with active.points_lock:
                    total = len(active.points)
                    new_pts = list(active.points[sent:])
                    is_done = active.done and sent >= total
                sent = total
                payload = {
                    "run_id": run_id,
                    "status": active.status,
                    "error": active.error,
                    "point_count": total,
                    "new_points": new_pts,
                    "analysis_preview": [],
                    "phase": active.phase,
                    "completion_reason": active.completion_reason,
                    "done": is_done,
                }
                yield f"data: {json.dumps(payload)}\n\n"
                if is_done:
                    break
                time.sleep(0.25)

        return StreamingResponse(event_gen(), media_type="text/event-stream")

    return router
