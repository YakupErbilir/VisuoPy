# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_submodules
from PyInstaller.utils.hooks import copy_metadata

datas = [('C:\\Users\\yakup\\OneDrive - Manisa Celal Bayar Üniversitesi\\Masaüstü\\YERB Suite 3.0 Beta Moduler\\src\\YERB_SUİTE V3.1 Beta Final Version\\assets', 'assets'), ('C:\\Users\\yakup\\OneDrive - Manisa Celal Bayar Üniversitesi\\Masaüstü\\YERB Suite 3.0 Beta Moduler\\src\\YERB_SUİTE V3.1 Beta Final Version\\resources\\nav_icons', 'resources/nav_icons'), ('C:\\Users\\yakup\\OneDrive - Manisa Celal Bayar Üniversitesi\\Masaüstü\\YERB Suite 3.0 Beta Moduler\\src\\YERB_SUİTE V3.1 Beta Final Version\\resources\\ui_icons', 'resources/ui_icons')]
hiddenimports = ['pandas._libs.pandas_parser']
datas += copy_metadata('pandas')
hiddenimports += collect_submodules('pandas')


a = Analysis(
    ['C:\\Users\\yakup\\OneDrive - Manisa Celal Bayar Üniversitesi\\Masaüstü\\YERB Suite 3.0 Beta Moduler\\src\\YERB_SUİTE V3.1 Beta Final Version\\yerb_suite.py'],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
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
    name='YERB_SUITE_V3_1_Beta_Final',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['C:\\Users\\yakup\\OneDrive - Manisa Celal Bayar Üniversitesi\\Masaüstü\\YERB Suite 3.0 Beta Moduler\\src\\YERB_SUİTE V3.1 Beta Final Version\\assets\\app.ico'],
)
