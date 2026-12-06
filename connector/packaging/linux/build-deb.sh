#!/usr/bin/env bash
# Build printrelay-connector_<version>_all.deb (Debian/Ubuntu/Raspberry Pi OS; any CPU).
#   packaging/linux/build-deb.sh <version>
set -euo pipefail
VERSION="${1:-0.0.0}"; VERSION="${VERSION#v}"
cd "$(dirname "$0")/../.."
OUT="dist"; PKG="$(mktemp -d)/printrelay-connector"
mkdir -p "$OUT" "$PKG/DEBIAN" "$PKG/usr/lib/printrelay-connector" "$PKG/usr/bin" \
         "$PKG/lib/systemd/system" "$PKG/usr/share/doc/printrelay-connector"

cp -r printrelay_connector "$PKG/usr/lib/printrelay-connector/"
find "$PKG" -name __pycache__ -prune -exec rm -rf {} +
# desktop-only parts (tray, window, local UI) aren't needed by the headless service
rm -rf "$PKG/usr/lib/printrelay-connector/printrelay_connector/"{tray.py,window.py,localui.py,backend_windows.py,assets}
sed -i "s/^VERSION = .*/VERSION = \"$VERSION\"/" "$PKG/usr/lib/printrelay-connector/printrelay_connector/__init__.py"

cat > "$PKG/usr/bin/printrelay-connector" <<'EOF'
#!/bin/sh
PYTHONPATH=/usr/lib/printrelay-connector exec /usr/bin/python3 -m printrelay_connector "$@"
EOF
chmod 755 "$PKG/usr/bin/printrelay-connector"

cat > "$PKG/lib/systemd/system/printrelay-connector.service" <<'EOF'
[Unit]
Description=PrintRelay connector (shares this computer's printers with PrintRelay)
Documentation=https://github.com/mstras/printrelay
After=network-online.target cups.service
Wants=network-online.target
ConditionPathExists=/etc/printrelay/connector.json

[Service]
Type=simple
User=printrelay
Group=printrelay
Environment=PRINTRELAY_CONFIG=/etc/printrelay/connector.json
ExecStart=/usr/bin/printrelay-connector run
Restart=always
RestartSec=10
NoNewPrivileges=yes
ProtectSystem=full
ProtectHome=yes
PrivateTmp=yes

[Install]
WantedBy=multi-user.target
EOF

cat > "$PKG/DEBIAN/control" <<EOF
Package: printrelay-connector
Version: $VERSION
Section: net
Priority: optional
Architecture: all
Depends: python3 (>= 3.9), python3-requests, cups-client
Recommends: cups
Maintainer: PrintRelay <noreply@printrelay.local>
Homepage: https://github.com/mstras/printrelay
Description: PrintRelay connector
 Shares this computer's CUPS printers with a self-hosted PrintRelay server.
 Makes only outbound HTTPS connections. Configure with:
   sudo printrelay-connector setup <SETUP-CODE>
EOF

cat > "$PKG/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
if [ "$1" = "configure" ]; then
  getent group printrelay >/dev/null || addgroup --system printrelay >/dev/null
  getent passwd printrelay >/dev/null || adduser --system --ingroup printrelay --no-create-home \
      --home /nonexistent --shell /usr/sbin/nologin printrelay >/dev/null
  mkdir -p /etc/printrelay
  chown root:printrelay /etc/printrelay && chmod 750 /etc/printrelay
  [ -f /etc/printrelay/connector.json ] && chown root:printrelay /etc/printrelay/connector.json \
      && chmod 640 /etc/printrelay/connector.json
  if [ -d /run/systemd/system ]; then
    systemctl daemon-reload || true
    systemctl enable printrelay-connector.service >/dev/null 2>&1 || true
    if [ -f /etc/printrelay/connector.json ]; then
      systemctl restart printrelay-connector.service || true
    fi
  fi
  if [ ! -f /etc/printrelay/connector.json ]; then
    echo ""
    echo "PrintRelay connector installed. Finish setup with the code from Settings → Locations:"
    echo "    sudo printrelay-connector setup PR1:..."
    echo ""
  fi
fi
exit 0
EOF

cat > "$PKG/DEBIAN/prerm" <<'EOF'
#!/bin/sh
set -e
if [ -d /run/systemd/system ] && [ "$1" = "remove" ]; then
  systemctl stop printrelay-connector.service >/dev/null 2>&1 || true
  systemctl disable printrelay-connector.service >/dev/null 2>&1 || true
fi
exit 0
EOF

cat > "$PKG/DEBIAN/postrm" <<'EOF'
#!/bin/sh
set -e
if [ "$1" = "purge" ]; then
  rm -rf /etc/printrelay
fi
[ -d /run/systemd/system ] && systemctl daemon-reload >/dev/null 2>&1 || true
exit 0
EOF
chmod 755 "$PKG/DEBIAN/postinst" "$PKG/DEBIAN/prerm" "$PKG/DEBIAN/postrm"

cat > "$PKG/usr/share/doc/printrelay-connector/README" <<'EOF'
Setup:    sudo printrelay-connector setup <SETUP-CODE>
Status:   printrelay-connector status   (sudo to read the config)
Printers: printrelay-connector printers
Logs:     journalctl -u printrelay-connector -f
Config:   /etc/printrelay/connector.json  (include/exclude lists, heartbeat, etc.)
EOF

DEB="$OUT/printrelay-connector_${VERSION}_all.deb"
dpkg-deb --root-owner-group --build "$PKG" "$DEB"
cp "$DEB" "$OUT/printrelay-connector_all.deb"
echo "Built $DEB"
