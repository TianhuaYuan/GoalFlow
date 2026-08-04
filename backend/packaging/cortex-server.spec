# -*- mode: python ; coding: utf-8 -*-
# Cortex server.exe —— PyInstaller 打包（onefile）
# 用法：cd backend && pyinstaller packaging/cortex-server.spec

from PyInstaller.utils.hooks import collect_all

datas = []
binaries = []
hiddenimports = []

# 有动态/数据依赖的包：collect_all 收集隐藏导入 + 数据 + 二进制
for pkg in ("chromadb", "onnxruntime", "tokenizers", "openai", "fsrs", "fpdf2", "pillow", "aiosqlite"):
    try:
        d, b, h = collect_all(pkg)
        datas += d
        binaries += b
        hiddenimports += h
    except Exception:
        pass

a = Analysis(
    ["main.py"],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tests", "pytest", "pywin32", "IPython"],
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
    name="cortex-server",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,  # 双击可见日志；正式发布可改 False 隐藏窗口
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
