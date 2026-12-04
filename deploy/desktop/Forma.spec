# PyInstaller: отдельная папка с exe, Python, библиотеками и локальными ресурсами.
from pathlib import Path
import json
import sys
from PyInstaller.building.datastruct import Tree
from PyInstaller.utils.hooks import (
    collect_all, collect_data_files, collect_dynamic_libs, collect_submodules,
    collect_delvewheel_libs_directory,
)

root = Path(SPECPATH).resolve().parents[1]
sys.path.insert(0, str(root / 'src/backend'))
datas = [(str(root / 'src' / 'frontend'), 'frontend')]
datas += [(str(root / 'src' / 'backend' / 'resources'), 'resources')]
datas += [(str(root / 'src/backend/infrastructure/VERSION'), 'infrastructure')]
binaries = []
hiddenimports = [
    'uvicorn.logging', 'uvicorn.loops.auto', 'uvicorn.protocols.http.h11_impl',
    'uvicorn.lifespan.on', 'webview.platforms.winforms', 'webview.platforms.edgechromium',
    'clr', 'pythoncom', 'pywintypes', 'win32com.client', 'win32timezone',
]
for package in ('webview', 'imageio_ffmpeg', 'pillow_heif', 'pypdfium2_raw'):
    package_datas, package_binaries, package_imports = collect_all(package)
    datas += package_datas
    binaries += package_binaries
    hiddenimports += package_imports

datas, binaries = collect_delvewheel_libs_directory('tesserocr', datas=datas, binaries=binaries)
datas += collect_data_files('pythonnet')
binaries += collect_dynamic_libs('pythonnet')
hiddenimports += collect_submodules('PIL')
hiddenimports += collect_submodules('app')
hiddenimports += collect_submodules('forma_desktop')
hiddenimports += collect_submodules('domain')
hiddenimports += collect_submodules('infrastructure')
hiddenimports += collect_submodules('services')
hiddenimports += collect_submodules('api')
hiddenimports += collect_submodules('desktop')
hiddenimports += ['bootstrap']
hiddenimports += list(json.loads((root / 'config/backend-module-aliases.json').read_text('utf-8')))
hiddenimports += ['app.pdf_word_worker', 'app.ocr_worker', 'app.conversion_worker',
                  'app.pdf_text', 'app.converters.images', 'app.converters.pdf',
                  'app.converters.ocr', 'app.converters.pdf_word',
                  'app.converters.data', 'app.converters.media', 'app.converters.office',
                  'app.converters.pdf_editor', 'app.converters.compression', 'app.converters.archives', 'app.converters.markup', 'app.converters.ebooks']
for package in ('pdf2docx', 'pymupdf', 'fontTools', 'tesserocr', 'docxcompose'):
    package_datas, package_binaries, package_imports = collect_all(package)
    datas += package_datas
    binaries += package_binaries
    hiddenimports += package_imports

for package in ('resvg_py', 'rawpy', 'py7zr', 'pypandoc'):
    package_datas, package_binaries, package_imports = collect_all(package)
    datas += package_datas
    binaries += package_binaries
    hiddenimports += package_imports
datas, binaries = collect_delvewheel_libs_directory('rawpy', datas=datas, binaries=binaries)
calibre = root / 'storage' / 'engines' / 'Calibre'
if not (calibre / 'ebook-convert.exe').is_file():
    raise RuntimeError('Prepare Calibre Portable with tools/build/prepare_calibre.py before building.')

analysis = Analysis(
    [str(root / 'src' / 'backend' / 'desktop.py')], pathex=[str(root / 'src' / 'backend')],
    binaries=binaries, datas=datas, hiddenimports=hiddenimports,
    excludes=['PyQt5', 'PyQt6', 'PySide2', 'PySide6', 'tkinter', 'pytest', 'matplotlib', 'scipy'],
    noarchive=False,
)
# Calibre — отдельная программа со своим Python. Его DLL нельзя анализировать
# как зависимости Forma: иначе python3.dll Calibre подменяет ABI Python Forma.
analysis.datas += Tree(str(calibre), prefix='resources/calibre', typecode='DATA')
# Compile our modules from the final files, even when Analysis restored a code cache.
# Third-party hook transformations keep their original cache entries.
from PyInstaller.config import CONF
project_code_cache = CONF['code_cache'].get(id(analysis.pure), {})
for module in tuple(project_code_cache):
    if module in ('bootstrap', 'api', 'desktop') or module.startswith(('app.', 'forma_desktop.', 'domain.', 'infrastructure.', 'services.', 'api.', 'desktop.')):
        project_code_cache.pop(module)
pyz = PYZ(analysis.pure)
exe = EXE(
    pyz, analysis.scripts, [], exclude_binaries=True, name='Forma', debug=False,
    bootloader_ignore_signals=False, strip=False, upx=False, console=False,
    disable_windowed_traceback=False,
    icon=str(root / 'src' / 'frontend' / 'assets' / 'forma.ico'),
)
collection = COLLECT(exe, analysis.binaries, analysis.datas, strip=False, upx=False, name='Forma')
