# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['portable.py'],
    pathex=[],
    binaries=[],
    datas=[('motras_experiment_gui/*.html', 'motras_experiment_gui'), ('motras_experiment_gui/d2_reference.json', 'motras_experiment_gui'), ('d2_checks/reference_comparison/summary.json', 'd2_checks/reference_comparison'), ('d2_checks/20261227_133933/spectrum.csv', 'd2_checks/20261227_133933'), ('d2_checks/20261227_140052_eht600/spectrum.csv', 'd2_checks/20261227_140052_eht600')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='SmartLab',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
