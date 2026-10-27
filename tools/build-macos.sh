#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ "$(uname -s)" != Darwin ]]; then echo 'Build on macOS 15 or newer.' >&2; exit 1; fi
PYTHON="${FORMA_PYTHON:-.venv/bin/python}"
export MACOSX_DEPLOYMENT_TARGET=15.0
export PYINSTALLER_STRICT_BUNDLE_CODESIGN_ERROR=1
export PYINSTALLER_CONFIG_DIR="$PWD/storage/cache/pyinstaller-macos"
"$PYTHON" tools/fetch_ocr_models.py
"$PYTHON" tools/prepare_macos.py
mkdir -p storage/build/macos
"$PYTHON" -c 'from PIL import Image; Image.open("src/frontend/assets/forma.ico").save("storage/build/macos/Forma.icns")'
"$PYTHON" -m PyInstaller --noconfirm --clean --distpath release/macos --workpath storage/build/macos/pyinstaller deploy/macos/Forma.spec
APP="$PWD/release/macos/Forma.app"
ditto storage/engines/macos/calibre.app "$APP/Contents/Resources/calibre.app"
cp docs/MACOS.md "$APP/Contents/Resources/README-macOS.md"
codesign --force --sign "${FORMA_CODESIGN_IDENTITY:--}" "$APP"
codesign --verify --deep --strict "$APP"
# Test the finished app, including the nested native engine, before publishing a DMG.
"$PYTHON" tools/test_macos.py --app "$APP"
VERSION="$("$PYTHON" -c 'import tomllib; print(tomllib.load(open("src/backend/pyproject.toml","rb"))["project"]["version"])')"
ARCH="$(uname -m)"
STAGE="$(mktemp -d "$PWD/storage/build/macos/dmg.XXXXXX")"
cleanup_stage() {
  case "$STAGE" in "$PWD"/storage/build/macos/dmg.*) rm -rf -- "$STAGE" ;; *) echo 'Unsafe staging path; preserved.' >&2 ;; esac
}
trap cleanup_stage EXIT
# ditto preserves executable permissions and framework links inside the DMG.
ditto "$APP" "$STAGE/Forma.app"
ln -s /Applications "$STAGE/Applications"
mkdir -p release/installers/macos
DMG="$PWD/release/installers/macos/Forma-$VERSION-macOS-$ARCH.dmg"
hdiutil create -ov -volname Forma -srcfolder "$STAGE" -format UDZO "$DMG"
hdiutil verify "$DMG"
shasum -a 256 "$DMG" > "$DMG.sha256"
echo "Ready: $DMG"
