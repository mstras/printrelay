#!/usr/bin/env bash
# Build "PrintRelay Connector.app" and a DMG on macOS (also used by CI).
#   packaging/macos/build.sh <version> <AppleSilicon|Intel>
# Optional signing + notarization (recommended for staff Macs) via env:
#   MACOS_SIGN_IDENTITY="Developer ID Application: Your Co (TEAMID)"
#   APPLE_ID, APPLE_TEAM_ID, APPLE_APP_PASSWORD   (app-specific password for notarytool)
set -euo pipefail
VERSION="${1:-0.0.0}"
LABEL="${2:-$(uname -m | sed 's/arm64/AppleSilicon/;s/x86_64/Intel/')}"
cd "$(dirname "$0")/../.."

python3 -m pip install --upgrade pip
python3 -m pip install pyinstaller pystray pillow requests pywebview
python3 packaging/set_version.py "$VERSION"

APP="dist/PrintRelay Connector.app"
pyinstaller --noconfirm --clean --windowed --name "PrintRelay Connector" \
  --icon packaging/printrelay.icns \
  --osx-bundle-identifier com.printrelay.connector \
  --hidden-import pystray._darwin \
  --collect-submodules printrelay_connector --collect-data printrelay_connector \
  --collect-all webview \
  packaging/entry.py

PL="$APP/Contents/Info.plist"
/usr/libexec/PlistBuddy -c "Add :LSUIElement bool true" "$PL" 2>/dev/null || /usr/libexec/PlistBuddy -c "Set :LSUIElement true" "$PL"
/usr/libexec/PlistBuddy -c "Set :CFBundleShortVersionString $VERSION" "$PL" 2>/dev/null || true
/usr/libexec/PlistBuddy -c "Set :CFBundleVersion $VERSION" "$PL" 2>/dev/null || true

# Re-sign after editing Info.plist (ad-hoc unless a Developer ID is provided — Apple Silicon refuses broken signatures)
if [[ -n "${MACOS_SIGN_IDENTITY:-}" ]]; then
  codesign --force --deep --options runtime --timestamp --sign "$MACOS_SIGN_IDENTITY" "$APP"
else
  codesign --force --deep --sign - "$APP"
fi

DMG="dist/PrintRelay-Connector-macOS-${LABEL}.dmg"
STAGE="$(mktemp -d)"
cp -R "$APP" "$STAGE/"
ln -s /Applications "$STAGE/Applications"
rm -f "$DMG"
hdiutil create -volname "PrintRelay Connector" -srcfolder "$STAGE" -ov -format UDZO "$DMG"

if [[ -n "${MACOS_SIGN_IDENTITY:-}" && -n "${APPLE_ID:-}" ]]; then
  codesign --sign "$MACOS_SIGN_IDENTITY" --timestamp "$DMG"
  xcrun notarytool submit "$DMG" --apple-id "$APPLE_ID" --team-id "$APPLE_TEAM_ID" \
    --password "$APPLE_APP_PASSWORD" --wait
  xcrun stapler staple "$DMG"
fi
echo "Built $DMG"
