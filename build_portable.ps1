$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
# Build only. Users of SmartLab.exe do not need Python.
if (!(Test-Path .packenv\Scripts\python.exe)) {
    uv venv --python 3.12 .packenv
    if ($LASTEXITCODE) {throw "Environment creation failed"}
    uv pip install --python .packenv\Scripts\python.exe pyinstaller fastapi uvicorn "pydantic>=2" pyserial
    if ($LASTEXITCODE) {throw "Package installation failed"}
}
.packenv\Scripts\python.exe -m PyInstaller --noconfirm --onefile --console --name SmartLab --log-level WARN --add-data "motras_experiment_gui/*.html:motras_experiment_gui" --add-data "motras_experiment_gui/d2_reference.json:motras_experiment_gui" --add-data "d2_checks/reference_comparison/summary.json:d2_checks/reference_comparison" --add-data "d2_checks/20261227_133933/spectrum.csv:d2_checks/20261227_133933" --add-data "d2_checks/20261227_140052_eht600/spectrum.csv:d2_checks/20261227_140052_eht600" portable.py
if ($LASTEXITCODE) {throw "Build failed"}
