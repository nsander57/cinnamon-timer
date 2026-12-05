#!/usr/bin/env bash
# Installs Cinnamon Timer for the current user.
#   ./install.sh            install + add to menu + start on login
#   ./install.sh --no-autostart
#   ./install.sh --uninstall
set -euo pipefail

SRC_DIR="$(cd "$(dirname "$0")" && pwd)"
BIN="$HOME/.local/bin/cinnamon-timer"
DESKTOP="$HOME/.local/share/applications/cinnamon-timer.desktop"
AUTOSTART="$HOME/.config/autostart/cinnamon-timer.desktop"

if [[ "${1:-}" == "--uninstall" ]]; then
    pkill -f "$BIN" 2>/dev/null || true
    rm -f "$BIN" "$DESKTOP" "$AUTOSTART"
    echo "Uninstalled. (Settings kept in ~/.config/cinnamon-timer)"
    exit 0
fi

# Dependencies (already present on a standard Linux Mint install)
if ! python3 -c "import gi; gi.require_version('Gtk','3.0'); gi.require_version('XApp','1.0')" 2>/dev/null; then
    echo "Installing dependencies (needs sudo)…"
    sudo apt-get install -y python3-gi gir1.2-gtk-3.0 gir1.2-xapp-1.0
fi

mkdir -p "$(dirname "$BIN")" "$(dirname "$DESKTOP")"
install -m 755 "$SRC_DIR/cinnamon-timer.py" "$BIN"

cat > "$DESKTOP" <<EOF
[Desktop Entry]
Type=Application
Name=Cinnamon Timer
Comment=Floating stopwatch / countdown timer in the panel
Exec=$BIN
Icon=alarm-symbolic
Terminal=false
Categories=Utility;
StartupNotify=false
EOF

if [[ "${1:-}" != "--no-autostart" ]]; then
    mkdir -p "$(dirname "$AUTOSTART")"
    cp "$DESKTOP" "$AUTOSTART"
    echo "X-GNOME-Autostart-enabled=true" >> "$AUTOSTART"
fi

echo "Installed. Launch 'Cinnamon Timer' from the menu, or run: $BIN"
