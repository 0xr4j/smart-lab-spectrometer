# Smart Lab Spectrometer

[![Offline tests](https://github.com/0xr4j/smart-lab-spectrometer/actions/workflows/offline.yml/badge.svg)](https://github.com/0xr4j/smart-lab-spectrometer/actions/workflows/offline.yml)
[Windows x64 download](https://github.com/0xr4j/smart-lab-spectrometer/releases/latest/download/SmartLab-Windows-x64.zip) · [Operator guide](STUDIO.md) · [Research journal](output/pdf/hand.pdf) · [Arduino guide](CONTROLLER.md)

A local browser workbench for MOTRAS spectrometers. Record a spectrum, follow detector counts over time at a fixed wavelength, and compare measurements with a blank, background or reference. The optional Arduino controller adds timestamped sensor readings alongside the optical trace.

![Saved 8,000-point deuterium lamp sweep showing detector counts against motor step](docs/spectrum.png)

*An archived D₂ sweep. The horizontal axis shows motor steps so you can inspect the original signal independently of the wavelength calibration.*

## First run on Windows

1. Download the **Windows x64** ZIP above and choose **Extract All** in a writable folder. Python is bundled.
2. Open `SmartLab.exe` and keep the console open. The [dashboard](http://127.0.0.1:8000/experiment) runs on this PC.
3. Inspect the saved 8,000-point sweep without connecting an instrument. For a live connection, identify the USB adapter in Device Manager, select its COM port at 9600 baud, then choose **Connect** and **Check link**.

Read the [setup instructions](tools/windows/START%20HERE.txt) before moving the monochromator or setting detector voltage. Use only one application to control the serial port. The historical `capture_*.py` scripts issue hardware commands and are outside the startup procedure.

## Measurement workflow

| Task | What to check |
| --- | --- |
| Spectrum | Choose the sample role, wavelength interval, spacing and scan speed. Retain detector counts alongside derived quantities. |
| Optical comparison | Review the reference and blank before interpreting absorbance, transmission or reflectance. |
| Kinetics | Inspect the calibrated step target. The lock sequence seeks zero before moving to the target. A controller acknowledgement alone cannot verify the optical wavelength. |
| Calibration | The bundled D₂/BaSO₄ reference uses 240–800 nm. Verify repeatability and known peaks on the instrument before relying on absolute wavelengths. |
| External sensors | See the [controller wiring and commissioning guide](CONTROLLER.md). Outputs ship disabled. Synchronization uses software timestamps. |

## Run from source

Use Python 3.12 on Windows. The following PowerShell commands start the **offline preview** in a fresh shell.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:SMARTLAB_OFFLINE = "1"
.\.venv\Scripts\python.exe -m uvicorn server_standalone:app --host 127.0.0.1 --port 8001 --workers 1
```

Open [the preview](http://127.0.0.1:8001/experiment). For instrument operation, stop the preview and follow [STUDIO.md](STUDIO.md) in a fresh shell.

### Offline regression tests

Install Node.js 22 for the JavaScript syntax check. These tests use simulated serial responses.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m unittest -v test_studio test_sync
.\.venv\Scripts\python.exe test_kinetic_offline.py
```

## Project files

- [Dashboard and instrument drivers](motras_experiment_gui/) · [Local server](server_standalone.py)
- [Uno and Nano firmware](SmartLabControl/) · [Bench simulator](SmartLabBench/)
- [D₂ scans and comparison data](d2_checks/) · [Experiment snapshot](archive/2026-12-27/experiments_data/) including incomplete runs and later checks outside the journal
- [Journal source and record index](hand.md) · [Journal generation scripts](tools/journal/)
- [Windows build script](build_portable.ps1) · [Release packaging](tools/windows/package.py)

The working `experiments_data/` folder, local controller settings and machine calibration stay outside version control. The archive is a historical snapshot and is separate from the working run list.

**Project credits** · Mohd Vasim and Raj Jha
