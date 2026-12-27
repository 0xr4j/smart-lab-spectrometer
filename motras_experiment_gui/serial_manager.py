from __future__ import annotations

import threading
import time
from typing import Any

try:
    import serial  # type: ignore
except Exception:  # pragma: no cover
    serial = None


class SerialPortManager:
    """Thread-safe serial manager supporting exclusive COM ports and AAS session sharing."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._ser: Any = None
        self._port: str = ""
        self._baud: int = 9600
        self._shared_from: str | None = None

    def connect(self, port: str, baud: int = 9600, timeout_s: float = 0.25) -> dict[str, Any]:
        target_port = (port or "").strip().upper()
        baud_val = int(baud or 9600)
        timeout_val = max(float(timeout_s), 0.05)
        if not target_port:
            raise ValueError("Port is required")
        if baud_val <= 0:
            raise ValueError("Baud rate must be positive")

        with self._lock:
            if self._ser is not None and getattr(self._ser, "is_open", False):
                if self._port == target_port and self._baud == baud_val and self._shared_from is None:
                    return self._status_locked()
                self._close_locked()

            if serial is None:
                raise RuntimeError("pyserial is not installed")

            try:
                ser = serial.Serial(
                    target_port,
                    baudrate=baud_val,
                    timeout=timeout_val,
                    dsrdtr=False,
                    rtscts=False,
                )
            except TypeError:
                ser = serial.Serial(target_port, baudrate=baud_val, timeout=timeout_val)

            for attr in ("dtr", "rts"):
                try:
                    setattr(ser, attr, False)
                except Exception:
                    pass

            time.sleep(4.0)  # Allow the observed USB controller boot banner to finish.
            for reset_fn in ("reset_input_buffer", "reset_output_buffer"):
                fn = getattr(ser, reset_fn, None)
                if callable(fn):
                    try:
                        fn()
                    except Exception:
                        pass

            self._ser = ser
            self._port = target_port
            self._baud = baud_val
            self._shared_from = None
            return self._status_locked()

    def attach_shared(self, port: str, baud: int = 9600, shared_from: str = "motras_aas") -> dict[str, Any]:
        target_port = (port or "").strip().upper()
        if not target_port:
            raise ValueError("Port is required for shared serial session")
        with self._lock:
            self._close_locked()
            self._port = target_port
            self._baud = int(baud or 9600)
            self._shared_from = shared_from or "motras_aas"
            return self._status_locked()

    def disconnect(self) -> dict[str, Any]:
        with self._lock:
            self._close_locked()
            self._port = ""
            self._shared_from = None
            return self._status_locked()

    def _close_locked(self) -> None:
        if self._ser is not None:
            try:
                if getattr(self._ser, "is_open", False):
                    self._ser.close()
            except Exception:
                pass
            self._ser = None

    def _status_locked(self) -> dict[str, Any]:
        ser_open = bool(self._ser is not None and getattr(self._ser, "is_open", False))
        shared_active = bool(self._shared_from and self._port and not ser_open)
        connected = ser_open or shared_active
        payload: dict[str, Any] = {
            "connected": connected,
            "port": self._port if connected else "",
            "baud": self._baud,
            "baudrate": self._baud,
        }
        if shared_active:
            payload["shared_from"] = self._shared_from
        return payload

    def status(self) -> dict[str, Any]:
        with self._lock:
            return self._status_locked()

    @property
    def ser(self) -> Any:
        with self._lock:
            return self._ser