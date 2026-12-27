"""Capture only the D2 plot sequence from AASGUI.jar. No calibration writes."""
from pathlib import Path
import csv, serial, time, re, sys
from serial.tools.list_ports import comports
if __name__ != '__main__' or sys.argv[1:] != ['--eht600']:
    raise SystemExit("Explicit --eht600 required")
if not any(p.device=='COM12' and p.serial_number=='95032303637351401102' for p in comports()):
    raise SystemExit("COM12 device changed")
folder=Path('d2_checks')/time.strftime('%Y%m%d_%H%M%S_eht600')
folder.mkdir(parents=True)
print(folder,flush=True)
s=serial.Serial(None,9600,timeout=.5,write_timeout=2)
s.dtr=s.rts=False
s.port='COM12'
with s, (folder/'serial.csv').open('x',newline='',buffering=1) as log, (folder/'spectrum.csv').open('x',newline='',buffering=1) as pts:
    t0=time.monotonic()
    trace=csv.writer(log)
    trace.writerow(['elapsed_s','direction','line'])
    data=csv.writer(pts)
    data.writerow(['motor_position','raw_energy','elapsed_s','controller_field_2','nominal_nm_unverified'])
    def send(frame,timeout):
        print('TX',frame,flush=True)
        trace.writerow([round(time.monotonic()-t0,3),'TX',frame])
        s.write((frame+'\r\n').encode())
        deadline=time.monotonic()+timeout
        n=0
        resp=[]
        while time.monotonic()<deadline:
            raw=s.readline()
            if not raw: continue
            line=raw.decode('ascii','backslashreplace').strip()
            if not line: continue
            t=round(time.monotonic()-t0,3)
            trace.writerow([t,'RX',line])
            if frame.startswith('<PTHCLG') and re.fullmatch(r'-?\d+,(?:\s*-?\d+,)?\s*-?\d+',line):
                x,*middle,y=map(int,line.split(','))
                data.writerow([x,y,t,middle[0] if middle else '',f'{x/10:.1f}'])
                n+=1
                if n==1 or n%500==0:print(n,x,y,t,flush=True)
            else:
                resp.append(line)
                if len(resp)<12:print(t,line,flush=True)
                if line.startswith(('ERR','FAIL','UNKNOWN','NACK')):raise SystemExit('Command rejected')
                if line=='READY':
                    print('points',n,flush=True)
                    return resp
        raise SystemExit('No READY by timeout, do not issue more commands')
    time.sleep(2)
    if s.in_waiting:
        boot=s.read_all().decode('ascii','replace').strip()
        trace.writerow([0,'boot',boot])
        if 'BUSY' in boot:raise SystemExit(boot)
    def check_energy():
        r=send('<RDABS>',12)
        values=[list(map(int,x.split(',')))[-6:] for x in r if re.fullmatch(r'(?:-?\d+,){5,6}-?\d+',x)]
        if len(values)!=1 or 'BUSY' not in r:raise SystemExit('Unexpected detector response')
        return values[0]
    def set_eht(value):
        if value not in (300,600):raise ValueError('Unexpected EHT')
        reply=send(f'<STEHT,{value}>',20)
        if 'BUSY' not in reply:raise SystemExit('Unconfirmed EHT')
    for _ in range(3):check_energy()
    r=send('<SCNSTR,2000>',120)
    if 'BUSY' not in r or '2000' not in r:raise SystemExit('Scan start unconfirmed')
    in_scan=False
    try:
        set_eht(600)
        time.sleep(2)
        for _ in range(3):
            if max(check_energy())>=2900:raise SystemExit('High stationary energy. Do not start sweep.')
        in_scan=True
        send('<PTHCLG,10000>',1800)
        in_scan=False
    finally:
        if not in_scan:
            set_eht(300)
            print('Restored previous requested setting 300',flush=True)
