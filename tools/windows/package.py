from pathlib import Path
import hashlib, zipfile, sys, tempfile

root = "SmartLab-Windows-x64"
work = Path("tools/windows")
out = Path("output") / (root + ".zip")
files = {
    "START HERE.txt": work / "START HERE.txt",
    "SmartLab.exe": Path("dist/SmartLab.exe"),
    "Guides/hand.pdf": Path("output/pdf/hand.pdf"),
    "Guides/STUDIO.md": Path("STUDIO.md"),
    "Guides/CONTROLLER.md": Path("CONTROLLER.md"),
    "Arduino/controller.template.json": Path("controller.template.json"),
    "Arduino/SmartLabControl/Config.h": Path("SmartLabControl/Config.h"),
    "Arduino/SmartLabControl/SmartLabControl.ino": Path("SmartLabControl/SmartLabControl.ino"),
    "Licenses/Python-3.12.txt": Path(sys.base_prefix) / "LICENSE.txt",
    "Licenses/pyserial-3.5.txt": work / "pyserial-3.5.txt",
}
for directory in sorted(Path(".packenv/Lib/site-packages").glob("*.dist-info")):
    for f in directory.rglob("*"):
        if f.is_file() and f.name.upper().startswith(("LICENSE", "COPYING", "NOTICE")):
            files["Licenses/" + directory.stem + "/" + f.name] = f
manifest = ""
with zipfile.ZipFile(out,"w",zipfile.ZIP_DEFLATED,compresslevel=6) as z:
    for name, path in files.items():
        data = path.read_bytes()
        assert data
        if name == "START HERE.txt":
            data = data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
        z.writestr(root + "/" + name,data)
        manifest += hashlib.sha256(data).hexdigest() + "  " + name + "\r\n"
    z.writestr(root + "/SHA256SUMS.txt",manifest)
with zipfile.ZipFile(out) as z:
    assert z.testzip() is None
    for row in manifest.splitlines():
        digest, name = row.split("  ",1)
        assert hashlib.sha256(z.read(root + "/" + name)).hexdigest() == digest
    print(out.resolve(), len(z.namelist()), out.stat().st_size)
