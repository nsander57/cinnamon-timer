#!/usr/bin/env bash
# Installs (or updates) Cinnamon Timer for the current user.
#   ./install.sh                  install / update (start at login on first install)
#   ./install.sh --autostart      also start at login
#   ./install.sh --no-autostart   don't start at login
#   ./install.sh --uninstall      remove
set -euo pipefail

SRC_DIR="$(cd "$(dirname "$0")" && pwd)"
BIN="$HOME/.local/bin/cinnamon-timer"
DESKTOP="$HOME/.local/share/applications/cinnamon-timer.desktop"
AUTOSTART="$HOME/.config/autostart/cinnamon-timer.desktop"
# Matches the running app (installed copy or ./cinnamon-timer.py), not this script
PROC_PATTERN='^([^ ]*/)?python3?(\.[0-9]+)? [^ ]*cinnamon-timer(\.py)?( |$)'

ARG="${1:-}"

stop_running() {
    if pgrep -f "$PROC_PATTERN" >/dev/null 2>&1; then
        pkill -f "$PROC_PATTERN" || true
        sleep 0.5
        return 0
    fi
    return 1
}

if [[ "$ARG" == "--uninstall" ]]; then
    stop_running || true
    rm -f "$BIN" "$DESKTOP" "$AUTOSTART"
    echo "Uninstalled. (Settings kept in ~/.config/cinnamon-timer)"
    exit 0
fi

# Dependencies (already present on a standard Linux Mint install)
if ! python3 -c "import gi; gi.require_version('Gtk','3.0'); gi.require_version('XApp','1.0')" 2>/dev/null; then
    echo "Installing dependencies (needs sudo)…"
    sudo apt-get install -y python3-gi gir1.2-gtk-3.0 gir1.2-xapp-1.0
fi

UPDATING=false
[[ -f "$BIN" ]] && UPDATING=true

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

# Autostart: explicit flag wins; otherwise on by default for a fresh install,
# and an update keeps whatever the user had before.
WANT_AUTOSTART=false
case "$ARG" in
    --autostart) WANT_AUTOSTART=true ;;
    --no-autostart) WANT_AUTOSTART=false ;;
    *)
        if ! $UPDATING || [[ -f "$AUTOSTART" ]]; then WANT_AUTOSTART=true; fi ;;
esac
if $WANT_AUTOSTART; then
    mkdir -p "$(dirname "$AUTOSTART")"
    cp "$DESKTOP" "$AUTOSTART"
    echo "X-GNOME-Autostart-enabled=true" >> "$AUTOSTART"
else
    rm -f "$AUTOSTART"
fi

# Restart a running timer so the new version takes effect
if stop_running; then
    setsid "$BIN" >/dev/null 2>&1 < /dev/null &
    echo "Restarted the running timer with the new version."
fi

if $UPDATING; then
    echo "Updated Cinnamon Timer. Your settings were kept."
else
    echo "Installed. Launch 'Cinnamon Timer' from the menu, or run: $BIN"
fi
