# Cinnamon Timer

A small floating stopwatch / countdown timer for Linux Mint (Cinnamon) that lives in the panel's system tray.

## Features

- **Count up** (stopwatch) or **count down** (with presets: 1, 5, 10, 15, 25, 30, 60 min, or any h/m/s)
- Start, pause and reset from the window, the tray menu or by double-clicking the time
- Small borderless window you can **drag anywhere** on the desktop
- **Pin** it to stay always on top, or unpin it to behave like a normal window
- Alarm sound, desktop notification and flashing time when a countdown finishes
- **Custom "timer done" sound**: pick any audio file (MP3, OGG, WAV, FLAC, M4A…) in Settings; it's copied into the config folder so it keeps working even if the original is moved
- Shows the running time next to the panel icon (optional)
- **Settings** window: window width/height, font, text color, background color (with transparency) and the "finished" color
- Remembers its position and settings between sessions

## Requirements

Linux Mint 21/22 with Cinnamon (other Cinnamon distros should work too). Uses Python 3, GTK 3 and XApp, which are installed by default on Mint. The installer will offer to install them if they're missing:

```
sudo apt install python3-gi gir1.2-gtk-3.0 gir1.2-xapp-1.0
```

## Install

```bash
git clone https://github.com/nsander57/cinnamon-timer.git
cd cinnamon-timer
./install.sh
```

This installs the app to `~/.local/bin/cinnamon-timer`, adds **Cinnamon Timer** to the application menu and starts it automatically when you log in. Launch it now from the menu or with:

```bash
~/.local/bin/cinnamon-timer &
```

Options:

```bash
./install.sh --no-autostart   # don't start at login
./install.sh --autostart      # start at login
./install.sh --uninstall      # remove (settings are kept)
```

You can also run it without installing: `./cinnamon-timer.py`

## Updating

Get the latest version and re-run the installer from the folder you cloned:

```bash
cd cinnamon-timer
git pull
./install.sh
```

That's it:

- If the timer is running, it is **restarted automatically** with the new version.
- Your **settings, window position and custom alarm sound are kept** (they live in `~/.config/cinnamon-timer/`, which the installer never touches).
- Your **start-at-login choice is kept** too; use `--autostart` / `--no-autostart` to change it.

If you downloaded a ZIP instead of using `git clone`, download the new ZIP, unpack it, and run `./install.sh` from inside it — the result is the same.

If you run the app straight from the folder (`./cinnamon-timer.py`) instead of installing it, just `git pull`, then quit the timer from its panel menu and start it again.

To check whether an update is available: `git fetch && git status` (it says "behind" when there's something new).

## Usage

| Action | How |
|---|---|
| Show / hide the timer | Left-click the panel icon |
| Start / pause | Middle-click the panel icon, double-click the time, or the ▶ button |
| Menu (start, reset, mode, countdown time, always on top, settings, quit) | Right-click the panel icon or the timer window |
| Move the window | Drag it with the left mouse button |
| Always on top | Pin button, or "Always on top" in the menu |
| Change size, font, colors, alarm sound | ⚙ button or "Settings…" in the menu |
| Stop a playing alarm | Start, pause or reset the timer (or "Stop" in Settings) |

Settings are saved in `~/.config/cinnamon-timer/config.json`; a custom alarm sound is stored next to it as `alarm-sound.<ext>`.

## License

MIT — see [LICENSE](LICENSE).
