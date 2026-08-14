# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec file for 四川省信息价汇总系统

import sys
import os

block_cipher = None

# 基础路径
base_dir = os.path.dirname(os.path.abspath(SPEC))

a = Analysis(
    [os.path.join(base_dir, 'gui_app.py')],
    pathex=[base_dir],
    binaries=[],
    datas=[
        # 模板和静态文件
        (os.path.join(base_dir, 'templates'), 'templates'),
        (os.path.join(base_dir, 'static'), 'static'),
        # 数据库schema
        (os.path.join(base_dir, 'schema.sql'), '.'),
    ],
    hiddenimports=[
        'flask',
        'requests',
        'openpyxl',
        'xlrd',
        'pystray',
        'PIL',
        'PIL.Image',
        'PIL.ImageDraw',
        'collectors',
        'collectors.base',
        'collectors.lingcai',
        'collectors.lingcai_parser',
        'collectors.panzhihua',
        'database',
        'config',
        'web_app',
        'pdf_parser',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'matplotlib', 'scipy', 'numpy', 'pandas',
        'tkinter.test', 'test', 'unittest',
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name='四川信息价汇总系统',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,        # 不显示控制台窗口
    disable_windowed_traceback=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=None,             # 可替换为 icon.ico
)
