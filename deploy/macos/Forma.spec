# Native macOS build; never mix Windows DLLs or Windows-only requirements here.
import os
import platform
from pathlib import Path
import json

from PyInstaller.config import CONF
from PyInstaller.utils.hooks import collect_all, collect_submodules

root = Path(SPECPATH).resolve().parents[1]
import sys
sys.path.insert(0, str(root / 'src/backend'))
sys.path.insert(0, str(root))
from tools.packaging.shell_integrations import mac_info
version = (root / 'src/backend/infrastructure/VERSION').read_text('utf-8').strip()
datas = [(str(root / 'src/frontend'), 'frontend'),
         (str(root / 'src/backend/resources'), 'resources')]
datas += [(str(root / 'src/backend/infrastructure/VERSION'), 'infrastructure')]
binaries = []
imports = ['webview.platforms.cocoa', 'uvicorn.logging', 'uvicorn.loops.auto',
           'uvicorn.protocols.http.h11_impl', 'uvicorn.lifespan.on']
for package in ('webview', 'imageio_ffmpeg', 'pillow_heif', 'pypdfium2_raw', 'pdf2docx',
                'pymupdf', 'fontTools', 'tesserocr', 'docxcompose', 'resvg_py', 'rawpy',
                'py7zr', 'pypandoc'):
    package_data, package_binaries, package_imports = collect_all(package)
    datas += package_data
    binaries += package_binaries
    imports += package_imports
imports += collect_submodules('PIL')
imports += collect_submodules('app')
imports += collect_submodules('forma_desktop')
imports += collect_submodules('domain')
imports += collect_submodules('infrastructure')
imports += collect_submodules('services')
imports += collect_submodules('api')
imports += collect_submodules('desktop')
imports += ['bootstrap']
imports += list(json.loads((root / 'config/backend-module-aliases.json').read_text('utf-8')))
imports += ['app.converters.' + name for name in
            ('images', 'pdf', 'ocr', 'pdf_word', 'data', 'media', 'office',
             'pdf_editor', 'compression', 'archives', 'markup', 'ebooks')]
imports += ['app.conversion_worker', 'app.ocr_worker', 'app.pdf_word_worker', 'app.pdf_text']
analysis = Analysis([str(root / 'src/backend/desktop.py')],
    pathex=[str(root / 'src/backend')], binaries=binaries, datas=datas, hiddenimports=imports,
    excludes=['pythonnet', 'clr', 'win32com', 'pythoncom', 'pywintypes', 'webview.platforms.winforms',
              'webview.platforms.edgechromium', 'PyQt5', 'PyQt6', 'PySide2', 'PySide6',
              'tkinter', 'pytest', 'matplotlib', 'scipy'], noarchive=False)
cache = CONF['code_cache'].get(id(analysis.pure), {})
for name in tuple(cache):
    if name in ('bootstrap', 'api', 'desktop') or name.startswith(('app.', 'forma_desktop.', 'domain.', 'infrastructure.', 'services.', 'api.', 'desktop.')):
        cache.pop(name)
pyz = PYZ(analysis.pure)
identity = os.environ.get('FORMA_CODESIGN_IDENTITY') or None
exe = EXE(pyz, analysis.scripts, [], exclude_binaries=True, name='Forma',
    console=False, strip=False, upx=False, argv_emulation=False,
    target_arch=platform.machine(), codesign_identity=identity)
collection = COLLECT(exe, analysis.binaries, analysis.datas, strip=False, upx=False, name='Forma')
app = BUNDLE(collection, name='Forma.app',
    icon=str(root / 'storage/build/macos/Forma.icns'),
    bundle_identifier='local.forma.converter', version=version,
    codesign_identity=identity,
    info_plist={**mac_info(), 'CFBundleDisplayName': 'Forma', 'CFBundleShortVersionString': version,
                'LSMinimumSystemVersion': '15.0', 'NSHighResolutionCapable': True,
                'NSPrincipalClass': 'NSApplication'})
