"""Read-only continuation for a long D2 sweep. No serial writes."""
import csv,time,serial
from serial.tools.list_ports import comports
from pathlib import Path
root=Path("d2_checks/20261227_132402")
path=root/'serial.csv'
if __name__!='__main__':raise SystemExit()
if not any(p.device=='COM12' and p.serial_number=='95032303637351401102' for p in comports()):raise SystemExit('device changed')
s=serial.Serial(None,9600,timeout=.5)
s.dtr=s.rts=False
s.port='COM12'
initial=path.stat().st_ctime
with path.open('rb') as f:
    def last():
        f.seek(-160,2)
        return f.read().splitlines()[-1]
    if b'READY' in last():raise SystemExit('already finished')
    deadline=time.monotonic()+340
    while time.monotonic()<deadline:
        if b'READY' in last():raise SystemExit('finished')
        if time.time()-initial<484:
            time.sleep(1)
            continue
        try:
            s.open()
            break
        except serial.SerialException:
            time.sleep(.025)
    else:raise SystemExit('no handoff')
with s,(root/'tail.csv').open('x',newline='',buffering=1) as out:
    w=csv.writer(out)
    w.writerow(['elapsed_s','direction','line'])
    end=time.monotonic()+280
    n=0
    while time.monotonic()<end:
        raw=s.readline()
        if not raw:continue
        line=raw.decode('ascii','backslashreplace').strip()
        if not line: continue
        w.writerow([round(time.time()-initial,3),'RX',line])
        n+=1
        if n<4 or n%300==0:print(n,line,flush=True)
        if line in ('READY','<AAS is ready>'):
            print('final',n,line,flush=True)
            break
