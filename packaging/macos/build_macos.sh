#!/usr/bin/env bash
# Package a bundle from packaging/build_bundle.py as MakoFetch.app inside a .dmg.
#   packaging/macos/build_macos.sh build/bundle dist 1.2.3
set -euo pipefail

BUNDLE=$(cd "$1" && pwd)
mkdir -p "$2"
DIST=$(cd "$2" && pwd)
VERSION=$3
WORK="$DIST/../build/macos"
rm -rf "$WORK"
mkdir -p "$WORK/dmg"
APP="$WORK/dmg/MakoFetch.app"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp -a "$BUNDLE/runtime" "$BUNDLE/app" "$APP/Contents/Resources/"
cp "$BUNDLE/makofetch.icns" "$APP/Contents/Resources/makofetch.icns"

cat > "$APP/Contents/MacOS/MakoFetch" <<'EOF'
#!/bin/sh
RES="$(cd "$(dirname "$0")/../Resources" && pwd)"
exec "$RES/runtime/bin/python3" "$RES/app/makofetch.py" "$@"
EOF
chmod 755 "$APP/Contents/MacOS/MakoFetch"

cat > "$APP/Contents/Info.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>MakoFetch</string>
  <key>CFBundleDisplayName</key><string>MakoFetch</string>
  <key>CFBundleIdentifier</key><string>com.libanadam.makofetch</string>
  <key>CFBundleVersion</key><string>$VERSION</string>
  <key>CFBundleShortVersionString</key><string>$VERSION</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleExecutable</key><string>MakoFetch</string>
  <key>CFBundleIconFile</key><string>makofetch</string>
  <key>LSMinimumSystemVersion</key><string>11.0</string>
  <key>LSArchitecturePriority</key><array><string>arm64</string></array>
  <!-- The interface opens in the browser; there is no Dock window. -->
  <key>LSUIElement</key><true/>
  <key>NSHighResolutionCapable</key><true/>
</dict>
</plist>
EOF

# ---------------------------------------------------------------------------
# CODE SIGNING / NOTARISATION (not enabled yet, there is no Developer ID).
# For now the app gets an ad-hoc signature, which Apple Silicon requires to run.
# Later: codesign --deep --force --options runtime --timestamp \
#          --sign "Developer ID Application: ..." "$APP"
#        then xcrun notarytool submit ... --wait && xcrun stapler staple
# ---------------------------------------------------------------------------
codesign --force --deep --sign - "$APP"

ln -s /Applications "$WORK/dmg/Applications"
rm -f "$DIST/MakoFetch-macOS-arm64.dmg"
hdiutil create -volname MakoFetch -srcfolder "$WORK/dmg" -ov -format UDZO \
  "$DIST/MakoFetch-macOS-arm64.dmg"
ls -la "$DIST"
