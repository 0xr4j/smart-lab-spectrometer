"""Windows packaging smoke test. No serial connections, hardware commands or measurements."""
import contextlib, json, os, pathlib, shutil, subprocess, tempfile, time, urllib.request
from playwright.sync_api import sync_playwright
from pathlib import Path

@contextlib.contextmanager
def instance(folder):
    exe=folder/'SmartLab.exe'
    shutil.copy2('dist/SmartLab.exe',exe)
    env = dict(os.environ)
    for key in ['VIRTUAL_ENV','PYTHONHOME','PYTHONPATH','SMARTLAB_OFFLINE']:
        env.pop(key,None)
    env['PATH']=os.environ['SystemRoot']+'\\System32'
    proc=subprocess.Popen([str(exe),'--self-test'],cwd=folder,env=env,creationflags=subprocess.CREATE_NO_WINDOW,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
    try:
        for line in proc.stdout:
            print(line.strip(),flush=True)
            if line.startswith("Smart Lab ready:"):
                url=line.split()[-1]
                yield url
                return
        raise RuntimeError("Executable failed to start")
    finally:
        if proc.poll() is None:
            subprocess.run(['taskkill','/T','/F','/PID',str(proc.pid)],capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW)
        proc.wait(timeout=10)

with tempfile.TemporaryDirectory() as temp, sync_playwright() as pw:
    browser=pw.chromium.launch(channel='chrome')
    a,b=[Path(temp)/s for s in ['first folder','second folder']]
    a.mkdir()
    b.mkdir()
    def page(url):
        p=browser.new_page()
        p.set_default_timeout(8000)
        p.on("dialog",lambda dialog:dialog.accept())
        p.on("pageerror",lambda exc:print(str(exc)))
        p.goto(url,wait_until="networkidle")
        print(p.inner_text("#fitFile"),p.inner_text("#count"),flush=True)
        assert p.inner_text("#count")=="8,000"
        assert p.is_disabled("#start")
        return p
    with instance(a) as url:
        p=page(url)
        p.check('#manual')
        for key,v in dict(s1=3000,w1=280,s2=7000,w2=680).items():
            p.fill('#'+key,str(v))
        p.click('#saveFit')
        p.wait_for_function("document.querySelector('#profile').value==='preferred'")
        with p.expect_download() as dl:
            p.click('#exportFit')
        dl.value.save_as(b/'calibration.json')
        assert json.loads((b/'calibration.json').read_bytes())==json.loads((a/'calibration.json').read_bytes())
        api=url.split('/experiment')[0]+'/api/'
        req=urllib.request.Request(api+'experiments',data=b'{"title":"Test only"}',headers={'Content-Type':'application/json'})
        with urllib.request.urlopen(req) as response: assert response.status==200
        assert list((a/'experiments_data').rglob('*.json'))
        p.close()
    with instance(b) as url:
        p=page(url)
        assert p.input_value("#profile")=="preferred"
        p.select_option("#mode","kinetic")
        assert '5200' in p.inner_text("#kinPlan")
        print("EXE calibration transfer, dashboard and storage PASS")
        p.close()
    browser.close()
