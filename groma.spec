# -*- mode: python ; coding: utf-8 -*-

import os
from pathlib import Path

block_cipher = None

src_dir = Path("src/groma").resolve()
defaults_dir = src_dir / "defaults"
ui_dist_dir = src_dir / "ui" / "dist"

datas = []
if defaults_dir.exists():
    datas.append((str(defaults_dir), "groma/defaults"))
if ui_dist_dir.exists():
    datas.append((str(ui_dist_dir), "groma/ui/dist"))

hiddenimports = [
    'groma',
    'groma.main',
    'groma.cli',
    'groma.api',
    'groma.auth',
    'groma.store',
    'groma.validation',
    'groma.exports',
    'groma.fileio',
    'groma.models',
    'groma.routers',
    'groma.routers.auth',
    'groma.routers.system',
    'groma.routers.requirements',
    'groma.routers.principles',
    'groma.routers.tbds',
    'groma.routers.modules',
    'groma.routers.comments',
    'groma.routers.attachments',
    'groma.routers.analysis',
    'groma.routers.exports',
    'groma.routers.git_ops',
    'groma.routers.imports',
    'groma.routers.ws',
    'groma.stores',
    'groma.stores.attachment_store',
    'groma.stores.comment_store',
    'groma.stores.hierarchy_store',
    'groma.logconfig',
    'ctxlogkit',
    'ctxlogkit.log_setup',
    'colorlog',
    'uvicorn.logging',
    'uvicorn.loops',
    'uvicorn.loops.auto',
    'uvicorn.protocols',
    'uvicorn.protocols.http',
    'uvicorn.protocols.http.auto',
    'uvicorn.protocols.websockets',
    'uvicorn.protocols.websockets.auto',
    'uvicorn.lifespan',
    'uvicorn.lifespan.on',
]

# 1. groma-web executable (auto-launches browser web interface)
a_web = Analysis(
    ['src/groma/__main_web__.py'],
    pathex=['src'],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz_web = PYZ(a_web.pure, a_web.zipped_data, cipher=block_cipher)

exe_web = EXE(
    pyz_web,
    a_web.scripts,
    a_web.binaries,
    a_web.zipfiles,
    a_web.datas,
    [],
    name='groma-web',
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

# 2. groma-app executable (auto-launches desktop app interface)
a_app = Analysis(
    ['src/groma/__main_app__.py'],
    pathex=['src'],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz_app = PYZ(a_app.pure, a_app.zipped_data, cipher=block_cipher)

exe_app = EXE(
    pyz_app,
    a_app.scripts,
    a_app.binaries,
    a_app.zipfiles,
    a_app.datas,
    [],
    name='groma-app',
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

# 3. groma-server executable (auto-launches central multi-user backend server on 0.0.0.0:8765)
a_server = Analysis(
    ['src/groma/__main_server__.py'],
    pathex=['src'],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz_server = PYZ(a_server.pure, a_server.zipped_data, cipher=block_cipher)

exe_server = EXE(
    pyz_server,
    a_server.scripts,
    a_server.binaries,
    a_server.zipfiles,
    a_server.datas,
    [],
    name='groma-server',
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

# 4. groma-client executable (auto-launches desktop client application interface)
a_client = Analysis(
    ['src/groma/__main_client__.py'],
    pathex=['src'],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz_client = PYZ(a_client.pure, a_client.zipped_data, cipher=block_cipher)

exe_client = EXE(
    pyz_client,
    a_client.scripts,
    a_client.binaries,
    a_client.zipfiles,
    a_client.datas,
    [],
    name='groma-client',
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

# 5. groma CLI executable
a_cli = Analysis(
    ['src/groma/__main__.py'],
    pathex=['src'],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz_cli = PYZ(a_cli.pure, a_cli.zipped_data, cipher=block_cipher)

exe_cli = EXE(
    pyz_cli,
    a_cli.scripts,
    a_cli.binaries,
    a_cli.zipfiles,
    a_cli.datas,
    [],
    name='groma',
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
