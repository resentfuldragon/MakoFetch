#!/usr/bin/env bash
# Package a bundle from packaging/build_bundle.py as a .deb and an AppImage.
#   packaging/linux/build_linux.sh build/bundle dist 1.2.3
# Needs dpkg-deb. Downloads appimagetool (build time only) unless APPIMAGETOOL is set.
set -euo pipefail

BUNDLE=$(realpath "$1")
DIST=$(realpath -m "$2")
VERSION=$3
HERE=$(cd "$(dirname "$0")" && pwd)
WORK=$(realpath -m "${WORK:-$DIST/../build/linux}")
rm -rf "$WORK"
mkdir -p "$WORK" "$DIST"

desktop() { # $1 = Exec command, $2 = Icon name
  cat <<EOF
[Desktop Entry]
Type=Application
Name=MakoFetch
GenericName=Video downloader
Comment=Save a public video as a single MP4
Exec=$1
Icon=$2
Terminal=false
StartupNotify=false
Categories=AudioVideo;Video;Network;
Keywords=download;video;mp4;youtube;
EOF
}

# ------------------------------------------------------------------ .deb
PKG="$WORK/deb"
mkdir -p "$PKG/DEBIAN" "$PKG/opt/makofetch" "$PKG/usr/bin" "$PKG/usr/share/applications" \
  "$PKG/usr/share/icons/hicolor/256x256/apps" "$PKG/usr/share/icons/hicolor/scalable/apps" \
  "$PKG/usr/share/doc/makofetch"
cp -a "$BUNDLE/runtime" "$BUNDLE/app" "$PKG/opt/makofetch/"
cat > "$PKG/usr/bin/makofetch" <<'EOF'
#!/bin/sh
exec /opt/makofetch/runtime/bin/python3 /opt/makofetch/app/makofetch.py "$@"
EOF
chmod 755 "$PKG/usr/bin/makofetch"
desktop "makofetch" "makofetch" > "$PKG/usr/share/applications/makofetch.desktop"
cat > "$PKG/usr/share/applications/makofetch-update.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=MakoFetch Engine Update
Comment=Update yt-dlp and PyTubeFix for MakoFetch
Exec=makofetch --update --pause
Icon=makofetch
Terminal=true
Categories=AudioVideo;Video;Network;
EOF
cp "$BUNDLE/makofetch-256.png" "$PKG/usr/share/icons/hicolor/256x256/apps/makofetch.png"
cp "$BUNDLE/makofetch.svg" "$PKG/usr/share/icons/hicolor/scalable/apps/makofetch.svg"
{
  echo "MakoFetch is released under the MIT License:"
  echo
  cat "$BUNDLE/app/LICENSE"
  echo
  echo "Bundled third-party components and their licences are listed in"
  echo "/opt/makofetch/app/THIRD-PARTY-LICENSES.txt"
} > "$PKG/usr/share/doc/makofetch/copyright"
SIZE=$(du -sk --exclude=DEBIAN "$PKG" | cut -f1)
cat > "$PKG/DEBIAN/control" <<EOF
Package: makofetch
Version: $VERSION
Section: video
Priority: optional
Architecture: amd64
Depends: libc6 (>= 2.17)
Recommends: xdg-utils
Installed-Size: $SIZE
Maintainer: Liban Adam
Homepage: https://libanadam.com
Description: Save a public video as a single MP4
 MakoFetch downloads one public Rumble, YouTube, Reddit or X/Twitter video,
 joins separate video and audio streams and checks the MP4 for sound. It runs
 a private local web interface in your browser. Python, yt-dlp, PyTubeFix,
 FFmpeg and Node.js are bundled under /opt/makofetch.
EOF
cat > "$PKG/DEBIAN/postrm" <<'EOF'
#!/bin/sh
set -e
# Bytecode written at runtime is not owned by the package.
if [ "$1" = "remove" ] || [ "$1" = "purge" ]; then
  rm -rf /opt/makofetch
fi
EOF
chmod 755 "$PKG/DEBIAN/postrm"
find "$PKG" -type d -exec chmod 755 {} +
chmod -R u+rw,go+r,go-w "$PKG/opt" "$PKG/usr"
dpkg-deb --root-owner-group -Zxz --build "$PKG" "$DIST/makofetch-linux-amd64.deb"
dpkg-deb --info "$DIST/makofetch-linux-amd64.deb" | sed -n '1,20p'

# ------------------------------------------------------------------ AppImage
APPDIR="$WORK/MakoFetch.AppDir"
mkdir -p "$APPDIR/opt/makofetch" "$APPDIR/usr/share/icons/hicolor/256x256/apps"
cp -a "$BUNDLE/runtime" "$BUNDLE/app" "$APPDIR/opt/makofetch/"
cat > "$APPDIR/AppRun" <<'EOF'
#!/bin/sh
HERE=$(dirname "$(readlink -f "$0")")
export APPDIR="${APPDIR:-$HERE}"
exec "$HERE/opt/makofetch/runtime/bin/python3" "$HERE/opt/makofetch/app/makofetch.py" "$@"
EOF
chmod 755 "$APPDIR/AppRun"
desktop "makofetch" "makofetch" > "$APPDIR/makofetch.desktop"
cp "$BUNDLE/makofetch-256.png" "$APPDIR/makofetch.png"
cp "$BUNDLE/makofetch-256.png" "$APPDIR/usr/share/icons/hicolor/256x256/apps/makofetch.png"
ln -s makofetch.png "$APPDIR/.DirIcon"

TOOL=${APPIMAGETOOL:-}
if [ -z "$TOOL" ]; then
  TOOL="$WORK/appimagetool"
  curl -fsSL -o "$TOOL" \
    https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage
  chmod +x "$TOOL"
fi
ARCH=x86_64 APPIMAGE_EXTRACT_AND_RUN=1 "$TOOL" --no-appstream "$APPDIR" "$DIST/MakoFetch-Linux-x86_64.AppImage"
chmod 755 "$DIST/MakoFetch-Linux-x86_64.AppImage"
ls -la "$DIST"
