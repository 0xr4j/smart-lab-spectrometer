"""Windows portable entry point. Never auto-connect to hardware."""
import os
import sys
import socket
import threading
import time
import webbrowser
import tempfile
import json
from pathlib import Path
import uvicorn
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

BASE = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
FILE = BASE / "calibration.json"

class Lines(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    anchors: tuple[float,float,float,float]

    @model_validator(mode="after")
    def valid(self):
        x,u,y,v = self.anchors
        if not (2000 <= x < y <= 10000 and 0 < u < v and (v-u)/(y-x) < float("inf")):
            raise ValueError("Check step and wavelength pairs")
        return self

class Default(Lines):
    offset: float = Field(ge=-1000, le=1000)

class Lamp(Lines):
    source: str = Field(max_length=200)
    date: str = Field(max_length=100)

class Profile(BaseModel):
    model_config = ConfigDict(extra="forbid")
    preferred: Default | None
    lamp: Lamp | None

def main():
    host = "127.0.0.1"
    port = 8000
    test = "--self-test" in sys.argv
    if test:
        port = 0
    with socket.socket() as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            sock.bind((host,port))
        except OSError:
            raise RuntimeError("Port 8000 is busy. Close the other server when the instrument is idle, then reopen Smart Lab.")
        with tempfile.NamedTemporaryFile(dir=BASE):
            pass
        if FILE.exists():
            if FILE.stat().st_size>16384:
                raise ValueError("Oversized calibration.json")
            Profile.model_validate_json(FILE.read_bytes())
        from server_standalone import app
        @app.get("/api/portable/calibration")
        def load():
            return Profile.model_validate_json(FILE.read_bytes()) if FILE.exists() else None

        @app.post("/api/portable/calibration")
        def save(profile: Profile):
            tmp = None
            try:
                with tempfile.NamedTemporaryFile(dir=BASE,delete=False,mode="w",encoding="utf8") as f:
                    tmp = Path(f.name)
                    f.write(profile.model_dump_json(indent=2))
                tmp.replace(FILE)
            except OSError as err:
                if tmp:
                    tmp.unlink(missing_ok=True)
                raise HTTPException(500,"Cannot save calibration.json. Check folder permissions.") from err
            return {"saved":True}

        port = sock.getsockname()[1]
        url = f"http://{host}:{port}/experiment"
        server = uvicorn.Server(uvicorn.Config(app,host=host,port=port,workers=1,access_log=False,loop="asyncio",http="h11",ws="none"))
        def open_dashboard():
            while not server.started:
                time.sleep(.1)
            print("Smart Lab ready:",url,flush=True)
            if not test:
                webbrowser.open(url)
        threading.Thread(target=open_dashboard,daemon=True).start()
        print("Keep this window open. When idle, press Ctrl+C to exit.",flush=True)
        server.run(sockets=[sock])

if __name__=="__main__":
    try:
        main()
    except Exception as err:
        print("Smart Lab could not start:",err,flush=True)
        print("Use a writable folder and check calibration.json if present.",flush=True)
        if "--self-test" not in sys.argv:
            input("Press Enter to close.")
        sys.exit(1)
