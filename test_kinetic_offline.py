"""Offline regression check. Only fake serial I/O, no instrument access."""
import tempfile,subprocess,time
from pathlib import Path
from motras_experiment_gui.experiment_routes import (SerialPortManager, build_experiment_router, LockWavelengthReq, CreateExperimentReq, StartRunReq, HTTPException)
from motras_experiment_gui.motras_hardware import make_kinetic_acquirer
html=Path("motras_experiment_gui/ui_experiment.html").read_text(encoding="utf8")
subprocess.run(["node","--check"],input=html.split("<script>")[1].split("</script>")[0].encode(),check=True)
class Fake:
    timeout=.1
    is_open=True
    sent=[]
    def write(self,b):
        self.sent.append(b.strip())
        self.lines=iter(["BUSY","SPECZERO","READY"] if b.startswith(b"<SEEK0>") else self.reply if b.startswith(b"<GOTOST") else ["BUSY","READY"] if b.startswith((b"<STEHT",b"<SEEK0")) else ["BUSY","3,0,0,0,35,0,35","READY"])
    def readline(self):
        line = next(self.lines,"")
        return (line+"\r\n").encode() if line else b""
m=SerialPortManager()
m._ser=f=Fake()
m._port="COM12"
with tempfile.TemporaryDirectory() as tmp:
    r=build_experiment_router(Path(tmp),serial_manager=m,acquire_kinetic_fn=make_kinetic_acquirer(m))
    funcs={x.endpoint.__name__:x.endpoint for x in r.routes}
    def lock(reply):
        f.reply=reply
        return funcs['lock_wavelength'](LockWavelengthReq(timeout_s=.01))
    for reply in [['READY'],['BUSY','5000'],['ERROR','READY'],['UNKNOWN COMMAND','READY'],['BUSY','4999','READY']]:
        try: lock(reply)
        except HTTPException as e: print(e.detail)
        else: raise AssertionError
    assert f.sent == [b"<SEEK0>",b"<GOTOST,5000>"]*5
    valid=['BUSY','5000','READY']
    assert not lock(valid)['mechanical_position_verified']
    exp=funcs['create_experiment'](CreateExperimentReq(title='Offline'))['exp_id']
    for n in [1,2]:
        funcs['start_run'](exp,StartRunReq(kind="kinetic",port="COM12",locked_steps=5000,target_lambda=500,skip_prelock=True,duration_s=.1,allow_simulation=False))
        for _ in range(80):
            time.sleep(.05)
            runs=funcs['get_experiment'](exp)['runs']
            if len(runs)==n:break
        assert len(runs)==n and runs[-1]['status']=='completed',runs
    assert runs[-1]["points"][0]["sample_d2"] == 35 and runs[-1]["points"][0]["y"] == 0
    print(f.sent)
    assert f.sent[10:]==[b'<SEEK0>',b'<GOTOST,5000>',b'<STEHT,300>',b'<RDABS>',b'<SEEK0>',b'<GOTOST,5000>',b'<STEHT,300>',b'<RDABS>']
    f.sent.clear()
    assert funcs["home_only"]({"command":"SEEK0"})["command"]=="<SEEK0>"
    assert f.sent==[b"<SEEK0>"]
    f.write=lambda frame: (f.sent.append(frame.strip()),setattr(f,"lines",iter(["BUSY","READY"])))
    try: lock(valid)
    except HTTPException: pass
    else: raise AssertionError
    assert f.sent==[b"<SEEK0>"]*2
from unittest.mock import patch
from motras_experiment_gui.motras_hardware import read_energy, parse_energy
from threading import Event
class Replay(Fake):
    def __init__(self, trace):
        self.trace = trace
        self.tick = 0
        self.sent = []
    def write(self, frame):
        self.sent.append(frame)
    def readline(self):
        self.tick += 1
        return self.trace.get(self.tick, b"")

def probe(trace, error=None):
    m._ser = replay = Replay(trace)
    rec = {}
    with patch("motras_experiment_gui.motras_hardware.time.monotonic",side_effect=lambda:replay.tick/10):
        try:
            result = read_energy(m,Event(),0,rec)
        except RuntimeError as exc:
            assert error and error in str(exc), exc
            result = None
        else:
            assert not error
    assert replay.sent == [b"<RDABS>\r\n"] and replay.timeout == .1
    return result, rec

base = {1:b"BUSY\r\n",868:b"READY\r\n"}
assert probe(base, "No confirmed")[1]["response_s"]==96.8
assert probe({**base,901:b"3,0,0,",910:b"0,35,0,35\r\n"})[0][1]["sample_dark"] == 35
assert probe({1:b"READY\n",28:b"1,2,3,4,5,6\n"})[0][1]["sample_hcl"] == 5
probe({1:b"5000\n",2:b"READY\n"}, "Unexpected RDABS")
probe({1:b"READY\n",2:b"4999,33\n"},"Unexpected RDABS")
probe({1:b"READY\n",2:b"1,2,3,4,5,6\n",3:b"1,2,3,4,5,6\n"},"Multiple readings")
probe({1:b"BUSY\n",2:b"1,2,3,4,5,6\n"},"No READY")
assert parse_energy("3,0,0,0,35,0,35")==dict(integrations=3,reference_d2=0,reference_hcl=0,reference_dark=0,sample_d2=35,sample_hcl=0,sample_dark=35)
print("PASS")
