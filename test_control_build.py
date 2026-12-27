"""Compile Uno and Nano variants. Synthetic constants exist in temporary storage only. No upload."""

import subprocess, tempfile, shutil
from pathlib import Path

root = Path(__file__).resolve().parent
cli = root / ".venv/avr/arduino-cli.exe"


def fixture(folder):
    d = Path(folder) / "SmartLabControl"
    shutil.copytree(root / "SmartLabControl", d)
    p = d / "Config.h"
    import re

    s = p.read_text()
    for k, v in dict(
        mono="true",
        travel=5000,
        releaseBudget=20,
        nmPerStep=0.1,
        homeNm=200,
        stepUs=3000,
        hall="true",
        commissioned="true",
        light="true",
        heater="true",
        supply="true",
        smu="true",
        magnet="true",
        maxSessionMs=10000,
        maxLightPct=50,
        minTargetC=15,
        maxTargetC=35,
        tripC=40,
        deadbandC=1,
        maxContinuousHeatSeconds=3,
        maxVolt=2,
        complianceA=0.001,
        gapCm=0.5,
        maxCoilA=0.1,
        fullScaleA=1,
        maxAbsBz_mT=5,
    ).items():
        s, n = re.subn(r"\b" + k + r"\s*=\s*(false|0)\b", k + " = " + str(v), s)
        assert n == 1, k
    p.write_text(s)
    return d


if __name__ == "__main__":
    import os

    for key, name in [("DATA", "data"), ("DOWNLOADS", "downloads"), ("USER", "user")]:
        os.environ["ARDUINO_DIRECTORIES_" + key] = str(cli.parent / name)
    with tempfile.TemporaryDirectory() as folder:
        active = fixture(folder)
        for model in [None, 2400, 2450]:
            sketch = active if model else root / "SmartLabControl"
            if model == 2450:
                config = active / "Config.h"
                config.write_text(
                    config.read_text().replace("model=2400;", "model=2450;")
                )
            print(model or "monitor", flush=True)
            for board in ["uno", "nano:cpu=atmega328"]:
                subprocess.run(
                    [
                        str(cli),
                        "compile",
                        "--fqbn",
                        "arduino:avr:" + board,
                        str(sketch),
                    ],
                    check=True,
                )
