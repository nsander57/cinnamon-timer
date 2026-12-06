#!/usr/bin/env python3
"""
Cinnamon Timer - a small floating stopwatch / countdown timer that lives in
the Cinnamon panel (system tray).

  * Left-click the tray icon  -> show / hide the timer window
  * Right-click the tray icon -> menu (start/pause, reset, mode, settings, quit)
  * Drag the timer window anywhere with the left mouse button
  * Double-click the time     -> start / pause
  * Right-click the window    -> same menu as the tray icon
"""

import json
import os
import shutil
import subprocess
import sys
import time

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Pango", "1.0")
from gi.repository import Gdk, Gio, GLib, Gtk, Pango  # noqa: E402

try:
    gi.require_version("XApp", "1.0")
    from gi.repository import XApp  # Cinnamon's native tray icon

    HAVE_XAPP = True
except (ValueError, ImportError):
    HAVE_XAPP = False

APP_ID = "org.local.CinnamonTimer"
APP_NAME = "Cinnamon Timer"
CONFIG_DIR = os.path.join(GLib.get_user_config_dir(), "cinnamon-timer")
CONFIG_FILE = os.path.join(CONFIG_DIR, "config.json")

DEFAULTS = {
    "width": 220,
    "height": 90,
    "font": "Monospace Bold 28",
    "fg_color": "rgba(255,255,255,1)",
    "bg_color": "rgba(30,30,30,0.85)",
    "alert_color": "rgba(255,80,80,1)",
    "show_buttons": True,
    "always_hours": False,
    "show_in_panel": True,
    "keep_above": True,
    "mode": "up",  # "up" or "down"
    "countdown_seconds": 300,
    "alarm_sound": "",  # "" = default system alarm, else path to copied file
    "x": None,
    "y": None,
    "visible": True,
}


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def load_config():
    cfg = dict(DEFAULTS)
    try:
        with open(CONFIG_FILE) as f:
            cfg.update(json.load(f))
    except (OSError, ValueError):
        pass
    return cfg


def save_config(cfg):
    try:
        os.makedirs(CONFIG_DIR, exist_ok=True)
        tmp = CONFIG_FILE + ".tmp"
        with open(tmp, "w") as f:
            json.dump(cfg, f, indent=2)
        os.replace(tmp, CONFIG_FILE)
    except OSError as e:
        print(f"Could not save config: {e}", file=sys.stderr)


def first_icon(*names):
    """Return the first icon name that exists in the current icon theme."""
    theme = Gtk.IconTheme.get_default()
    for n in names:
        if theme and theme.has_icon(n):
            return n
    return names[-1]


def rgba(s):
    c = Gdk.RGBA()
    if not c.parse(s):
        c.parse("white")
    return c


def format_time(seconds, always_hours=False):
    seconds = max(0, int(seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    if h or always_hours:
        return f"{h:02d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


SOUND_BASENAME = "alarm-sound"
AUDIO_EXTS = (".mp3", ".ogg", ".oga", ".wav", ".flac", ".m4a", ".aac", ".opus", ".wma")


def import_sound(src):
    """Copy a user-chosen sound into the config folder so it keeps working
    even if the original file is moved or deleted. Returns the new path."""
    os.makedirs(CONFIG_DIR, exist_ok=True)
    ext = os.path.splitext(src)[1].lower() or ".snd"
    dest = os.path.join(CONFIG_DIR, SOUND_BASENAME + ext)
    tmp = dest + ".tmp"
    shutil.copyfile(src, tmp)
    remove_imported_sounds()
    os.replace(tmp, dest)
    return dest


def remove_imported_sounds():
    try:
        for name in os.listdir(CONFIG_DIR):
            if name.startswith(SOUND_BASENAME + ".") and not name.endswith(".tmp"):
                os.remove(os.path.join(CONFIG_DIR, name))
    except OSError:
        pass


def play_alarm(path=""):
    """Start playing the alarm. Returns the player process (or None)."""
    devnull = subprocess.DEVNULL
    try:
        if path and os.path.isfile(path):
            # gst-play handles mp3/ogg/wav/flac/m4a...; paplay/canberra as fallback
            if shutil.which("gst-play-1.0"):
                return subprocess.Popen(["gst-play-1.0", "--no-interactive", "-q", path],
                                        stdin=devnull, stdout=devnull, stderr=devnull)
            if shutil.which("paplay"):
                return subprocess.Popen(["paplay", path], stdout=devnull, stderr=devnull)
            if shutil.which("canberra-gtk-play"):
                return subprocess.Popen(["canberra-gtk-play", "-f", path],
                                        stdout=devnull, stderr=devnull)
        sound = "/usr/share/sounds/freedesktop/stereo/alarm-clock-elapsed.oga"
        if shutil.which("canberra-gtk-play"):
            return subprocess.Popen(["canberra-gtk-play", "-i", "alarm-clock-elapsed"],
                                    stdout=devnull, stderr=devnull)
        if shutil.which("paplay") and os.path.exists(sound):
            return subprocess.Popen(["paplay", sound], stdout=devnull, stderr=devnull)
    except OSError:
        pass
    Gdk.beep()
    return None


def notify(title, body):
    if shutil.which("notify-send"):
        try:
            subprocess.Popen(["notify-send", "-a", APP_NAME, "-i",
                              "alarm-symbolic", title, body])
        except OSError:
            pass


# --------------------------------------------------------------------------- #
# Timer logic (no GUI)
# --------------------------------------------------------------------------- #
class TimerModel:
    def __init__(self, mode, countdown_seconds):
        self.mode = mode
        self.countdown_seconds = countdown_seconds
        self.running = False
        self._accum = 0.0  # elapsed seconds before the current run
        self._started = None  # monotonic time of current run start
        self.finished = False

    def elapsed(self):
        e = self._accum
        if self.running and self._started is not None:
            e += time.monotonic() - self._started
        return e

    def display_seconds(self):
        if self.mode == "down":
            import math
            return max(0, math.ceil(self.countdown_seconds - self.elapsed()))
        return int(self.elapsed())

    def start(self):
        if self.running:
            return
        if self.mode == "down" and self.finished:
            self.reset()
        self._started = time.monotonic()
        self.running = True

    def pause(self):
        if not self.running:
            return
        self._accum = self.elapsed()
        self._started = None
        self.running = False

    def toggle(self):
        self.pause() if self.running else self.start()

    def reset(self):
        self.running = False
        self._accum = 0.0
        self._started = None
        self.finished = False

    def set_mode(self, mode):
        if mode != self.mode:
            self.mode = mode
            self.reset()

    def tick(self):
        """Returns True exactly once when a countdown reaches zero."""
        if (self.mode == "down" and self.running
                and self.elapsed() >= self.countdown_seconds):
            self._accum = float(self.countdown_seconds)
            self._started = None
            self.running = False
            self.finished = True
            return True
        return False


# --------------------------------------------------------------------------- #
# Floating timer window
# --------------------------------------------------------------------------- #
class TimerWindow(Gtk.Window):
    def __init__(self, app):
        super().__init__(title=APP_NAME)
        self.app = app
        cfg = app.cfg

        self.set_decorated(False)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_type_hint(Gdk.WindowTypeHint.NORMAL)  # UTILITY would stay on top even when unpinned
        self.set_resizable(True)
        self.set_icon_name(app.tray_icon_name)
        self.get_style_context().add_class("ctimer")

        # Transparent background support
        screen = self.get_screen()
        visual = screen.get_rgba_visual()
        if visual is not None and screen.is_composited():
            self.set_visual(visual)
        self.set_app_paintable(True)  # we paint the background ourselves
        self.connect("draw", self.on_draw)

        self.css = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_screen(
            screen, self.css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        # Layout
        vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        vbox.set_border_width(6)
        self.add(vbox)

        self.label = Gtk.Label(label="00:00")
        self.label.get_style_context().add_class("ctimer-time")
        self.label.set_vexpand(True)
        self.label.set_hexpand(True)
        vbox.pack_start(self.label, True, True, 0)

        self.mode_label = Gtk.Label()
        self.mode_label.get_style_context().add_class("ctimer-mode")

        self.buttons = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
        self.buttons.set_halign(Gtk.Align.CENTER)
        vbox.pack_start(self.buttons, False, False, 0)

        ic = app.icons
        self.btn_play = self._button(ic["play"], "Start / Pause", lambda *_: app.toggle())
        self.btn_reset = self._button(ic["reset"], "Reset", lambda *_: app.reset())
        self.btn_mode = self._button(ic["up"], "Switch count up / count down",
                                     lambda *_: app.toggle_mode())
        self.btn_set = self._button(ic["set"], "Set countdown time…",
                                    lambda *_: app.ask_countdown(self))
        self.btn_pin = Gtk.ToggleButton()
        self.btn_pin.set_relief(Gtk.ReliefStyle.NONE)
        self.btn_pin.set_focus_on_click(False)
        self.btn_pin.add(Gtk.Image.new_from_icon_name(ic["pin"], Gtk.IconSize.MENU))
        self.btn_pin.set_tooltip_text("Always on top")
        self.btn_pin.connect("toggled", lambda b: app.set_keep_above(b.get_active()))
        self.btn_prefs = self._button(ic["prefs"], "Settings…", lambda *_: app.show_settings())
        self.btn_hide = self._button(ic["hide"], "Hide (click tray icon to show)",
                                     lambda *_: app.hide_window())
        for b in (self.btn_play, self.btn_reset, self.btn_mode, self.btn_set,
                  self.btn_pin, self.btn_prefs, self.btn_hide):
            self.buttons.pack_start(b, False, False, 0)
            b.get_style_context().add_class("ctimer-btn")

        # Dragging / clicks
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        self.connect("button-press-event", self.on_press)
        self.connect("delete-event", self.on_delete)
        self.connect("configure-event", self.on_configure)

        vbox.show_all()
        self.apply_config()
        if cfg.get("x") is not None and cfg.get("y") is not None:
            self.move(int(cfg["x"]), int(cfg["y"]))
        else:
            self.set_position(Gtk.WindowPosition.CENTER)

    def _button(self, icon, tip, cb):
        b = Gtk.Button()
        b.set_relief(Gtk.ReliefStyle.NONE)
        b.set_focus_on_click(False)
        b.add(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.MENU))
        b.set_tooltip_text(tip)
        b.connect("clicked", cb)
        return b

    def _set_icon(self, button, icon):
        button.get_child().set_from_icon_name(icon, Gtk.IconSize.MENU)

    # ---- styling ---------------------------------------------------------- #
    def apply_config(self):
        cfg = self.app.cfg
        fg = cfg["fg_color"]
        css = f"""
        window.ctimer, window.ctimer.background {{
            background: transparent;
        }}
        window.ctimer .ctimer-time {{ color: {fg}; }}
        window.ctimer .ctimer-time.alert {{ color: {cfg['alert_color']}; }}
        window.ctimer .ctimer-btn {{
            color: {fg};
            padding: 1px 3px;
            min-height: 0; min-width: 0;
            background: transparent;
            border: none;
            box-shadow: none;
        }}
        window.ctimer .ctimer-btn:hover {{ background: alpha({fg}, 0.15); }}
        window.ctimer .ctimer-btn:checked {{ background: alpha({fg}, 0.30); }}
        """
        self.css.load_from_data(css.encode())
        self.queue_draw()

        attrs = Pango.AttrList()
        attrs.insert(Pango.attr_font_desc_new(
            Pango.FontDescription.from_string(cfg["font"])))
        self.label.set_attributes(attrs)

        self.buttons.set_visible(cfg["show_buttons"])
        self.set_default_size(cfg["width"], cfg["height"])
        self.set_size_request(40, 20)
        self.resize(cfg["width"], cfg["height"])
        self.set_keep_above(cfg["keep_above"])
        if self.btn_pin.get_active() != cfg["keep_above"]:
            self.btn_pin.set_active(cfg["keep_above"])
        self.update_display()

    def on_draw(self, widget, cr):
        """Paint the configured background color as a rounded rectangle."""
        import cairo
        import math
        c = rgba(self.app.cfg["bg_color"])
        w, h = self.get_allocated_width(), self.get_allocated_height()
        composited = self.get_screen().is_composited()
        cr.save()
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        r = min(8, w / 2, h / 2) if composited else 0
        cr.new_sub_path()
        cr.arc(w - r, r, r, -math.pi / 2, 0)
        cr.arc(w - r, h - r, r, 0, math.pi / 2)
        cr.arc(r, h - r, r, math.pi / 2, math.pi)
        cr.arc(r, r, r, math.pi, 3 * math.pi / 2)
        cr.close_path()
        cr.set_source_rgba(c.red, c.green, c.blue, c.alpha if composited else 1.0)
        cr.fill()
        cr.restore()
        return False  # let GTK draw the label and buttons on top

    # ---- display ---------------------------------------------------------- #
    def update_display(self):
        app = self.app
        m = app.model
        self.label.set_text(format_time(m.display_seconds(), app.cfg["always_hours"]))
        self._set_icon(self.btn_play, app.icons["pause"] if m.running else app.icons["play"])
        self._set_icon(self.btn_mode, app.icons["down"] if m.mode == "down" else app.icons["up"])
        self.btn_mode.set_tooltip_text(
            "Mode: counting DOWN (click for count up)" if m.mode == "down"
            else "Mode: counting UP (click for count down)")
        self.btn_set.set_sensitive(m.mode == "down")
        ctx = self.label.get_style_context()
        if m.finished and not app.flash_off:
            ctx.add_class("alert")
        else:
            ctx.remove_class("alert")
        self.label.set_opacity(0.25 if (m.finished and app.flash_off) else 1.0)

    # ---- events ----------------------------------------------------------- #
    def on_press(self, widget, event):
        if event.type == Gdk.EventType._2BUTTON_PRESS and event.button == 1:
            self.app.toggle()
            return True
        if event.type == Gdk.EventType.BUTTON_PRESS:
            if event.button == 1:
                self.begin_move_drag(event.button, int(event.x_root),
                                     int(event.y_root), event.time)
                return True
            if event.button == 3:
                self.app.build_menu().popup_at_pointer(event)
                return True
        return False

    def on_configure(self, widget, event):
        if not self.get_visible():
            return False
        x, y = self.get_position()
        self.app.cfg["x"], self.app.cfg["y"] = x, y
        self.app.schedule_save()
        return False

    def on_delete(self, *_):
        self.app.hide_window()
        return True


# --------------------------------------------------------------------------- #
# Settings window
# --------------------------------------------------------------------------- #
class SettingsWindow(Gtk.Window):
    def __init__(self, app):
        super().__init__(title=f"{APP_NAME} – Settings")
        self.app = app
        self.set_icon_name(app.tray_icon_name)
        self.set_resizable(False)
        self.set_border_width(12)
        self.set_keep_above(True)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.connect("delete-event", self.on_close)
        cfg = app.cfg

        grid = Gtk.Grid(column_spacing=12, row_spacing=8)
        row = 0

        def add(label, widget):
            nonlocal row
            lab = Gtk.Label(label=label, xalign=0)
            grid.attach(lab, 0, row, 1, 1)
            widget.set_hexpand(True)
            grid.attach(widget, 1, row, 1, 1)
            row += 1

        def header(text):
            nonlocal row
            lab = Gtk.Label(xalign=0)
            lab.set_markup(f"<b>{GLib.markup_escape_text(text)}</b>")
            if row:
                lab.set_margin_top(8)
            grid.attach(lab, 0, row, 2, 1)
            row += 1

        header("Window size")
        self.w_spin = Gtk.SpinButton.new_with_range(40, 2000, 5)
        self.w_spin.set_value(cfg["width"])
        self.w_spin.connect("value-changed", self.on_change)
        add("Width (px)", self.w_spin)
        self.h_spin = Gtk.SpinButton.new_with_range(20, 2000, 5)
        self.h_spin.set_value(cfg["height"])
        self.h_spin.connect("value-changed", self.on_change)
        add("Height (px)", self.h_spin)

        header("Text")
        self.font_btn = Gtk.FontButton.new_with_font(cfg["font"])
        self.font_btn.set_use_font(True)
        self.font_btn.connect("font-set", self.on_change)
        add("Font", self.font_btn)

        self.fg_btn = self._color(cfg["fg_color"])
        add("Text color", self.fg_btn)
        self.alert_btn = self._color(cfg["alert_color"])
        add("Countdown finished color", self.alert_btn)

        header("Background")
        self.bg_btn = self._color(cfg["bg_color"])
        add("Background color\n(alpha = transparency)", self.bg_btn)

        header("Behaviour")
        self.chk_buttons = self._check("Show control buttons", cfg["show_buttons"])
        grid.attach(self.chk_buttons, 0, row, 2, 1); row += 1
        self.chk_hours = self._check("Always show hours (HH:MM:SS)", cfg["always_hours"])
        grid.attach(self.chk_hours, 0, row, 2, 1); row += 1
        self.chk_panel = self._check("Show time next to the panel icon", cfg["show_in_panel"])
        grid.attach(self.chk_panel, 0, row, 2, 1); row += 1
        self.chk_above = self._check("Always on top", cfg["keep_above"])
        grid.attach(self.chk_above, 0, row, 2, 1); row += 1

        header("Timer done sound")
        self.sound_label = Gtk.Label(xalign=0)
        self.sound_label.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        self.sound_label.set_max_width_chars(28)
        grid.attach(self.sound_label, 0, row, 2, 1); row += 1
        sbox = Gtk.Box(spacing=6)
        choose = Gtk.Button(label="Choose file…")
        choose.connect("clicked", self.on_choose_sound)
        self.test_btn = Gtk.Button(label="Test")
        self.test_btn.connect("clicked", self.on_test_sound)
        self.default_sound_btn = Gtk.Button(label="Use default")
        self.default_sound_btn.connect("clicked", lambda *_: self.set_sound(""))
        for b in (choose, self.test_btn, self.default_sound_btn):
            sbox.pack_start(b, False, False, 0)
        grid.attach(sbox, 0, row, 2, 1); row += 1
        self.update_sound_label()
        self._poll_id = GLib.timeout_add(300, self.poll_test_button)

        bbox = Gtk.Box(spacing=6)
        bbox.set_margin_top(12)
        reset = Gtk.Button(label="Restore defaults")
        reset.connect("clicked", self.on_defaults)
        close = Gtk.Button(label="Close")
        close.connect("clicked", self.on_close)
        bbox.pack_start(reset, False, False, 0)
        bbox.pack_end(close, False, False, 0)
        grid.attach(bbox, 0, row, 2, 1)

        self.add(grid)
        self.show_all()

    def _color(self, value):
        b = Gtk.ColorButton.new_with_rgba(rgba(value))
        b.set_use_alpha(True)
        b.connect("color-set", self.on_change)
        return b

    def _check(self, text, active):
        c = Gtk.CheckButton(label=text)
        c.set_active(active)
        c.connect("toggled", self.on_change)
        return c

    def on_change(self, *_):
        cfg = self.app.cfg
        cfg["width"] = int(self.w_spin.get_value())
        cfg["height"] = int(self.h_spin.get_value())
        cfg["font"] = self.font_btn.get_font()
        cfg["fg_color"] = self.fg_btn.get_rgba().to_string()
        cfg["bg_color"] = self.bg_btn.get_rgba().to_string()
        cfg["alert_color"] = self.alert_btn.get_rgba().to_string()
        cfg["show_buttons"] = self.chk_buttons.get_active()
        cfg["always_hours"] = self.chk_hours.get_active()
        cfg["show_in_panel"] = self.chk_panel.get_active()
        cfg["keep_above"] = self.chk_above.get_active()
        self.app.apply_config()

    def on_defaults(self, *_):
        d = DEFAULTS
        self.w_spin.set_value(d["width"])
        self.h_spin.set_value(d["height"])
        self.font_btn.set_font(d["font"])
        self.fg_btn.set_rgba(rgba(d["fg_color"]))
        self.bg_btn.set_rgba(rgba(d["bg_color"]))
        self.alert_btn.set_rgba(rgba(d["alert_color"]))
        self.chk_buttons.set_active(d["show_buttons"])
        self.chk_hours.set_active(d["always_hours"])
        self.chk_panel.set_active(d["show_in_panel"])
        self.chk_above.set_active(d["keep_above"])
        self.set_sound("")
        self.on_change()

    # ---- alarm sound ------------------------------------------------------ #
    def update_sound_label(self):
        cfg = self.app.cfg
        path = cfg.get("alarm_sound", "")
        if path and os.path.isfile(path):
            name = cfg.get("alarm_sound_name") or os.path.basename(path)
            self.sound_label.set_text(f"Sound: {name}")
            self.sound_label.set_tooltip_text(name)
            self.default_sound_btn.set_sensitive(True)
        else:
            self.sound_label.set_text("Sound: default system alarm")
            self.sound_label.set_tooltip_text(None)
            self.default_sound_btn.set_sensitive(False)

    def on_choose_sound(self, *_):
        dlg = Gtk.FileChooserDialog(title="Choose timer done sound", transient_for=self,
                                    action=Gtk.FileChooserAction.OPEN)
        dlg.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Open", Gtk.ResponseType.ACCEPT)
        dlg.set_default_response(Gtk.ResponseType.ACCEPT)
        f_audio = Gtk.FileFilter()
        f_audio.set_name("Audio files")
        f_audio.add_mime_type("audio/*")
        for ext in AUDIO_EXTS:
            f_audio.add_pattern("*" + ext)
            f_audio.add_pattern("*" + ext.upper())
        dlg.add_filter(f_audio)
        f_all = Gtk.FileFilter()
        f_all.set_name("All files")
        f_all.add_pattern("*")
        dlg.add_filter(f_all)
        music = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_MUSIC)
        if music and os.path.isdir(music):
            dlg.set_current_folder(music)
        src = dlg.get_filename() if dlg.run() == Gtk.ResponseType.ACCEPT else None
        dlg.destroy()
        if src:
            self.set_sound(src)

    def set_sound(self, src):
        self.app.stop_alarm()
        cfg = self.app.cfg
        if src:
            try:
                cfg["alarm_sound"] = import_sound(src)
                cfg["alarm_sound_name"] = os.path.basename(src)
            except OSError as e:
                err = Gtk.MessageDialog(transient_for=self, modal=True,
                                        message_type=Gtk.MessageType.ERROR,
                                        buttons=Gtk.ButtonsType.OK,
                                        text="Could not use that file")
                err.format_secondary_text(str(e))
                err.run()
                err.destroy()
                return
        else:
            remove_imported_sounds()
            cfg["alarm_sound"] = ""
            cfg["alarm_sound_name"] = ""
        self.app.schedule_save()
        self.update_sound_label()

    def on_test_sound(self, *_):
        if self.app.alarm_playing():
            self.app.stop_alarm()
        else:
            self.app.start_alarm()
        self.poll_test_button()

    def poll_test_button(self):
        self.test_btn.set_label("Stop" if self.app.alarm_playing() else "Test")
        return True

    def sync_keep_above(self, value):
        if self.chk_above.get_active() != value:
            self.chk_above.set_active(value)

    def on_close(self, *_):
        if self._poll_id:
            GLib.source_remove(self._poll_id)
            self._poll_id = 0
        self.app.settings_window = None
        self.destroy()
        return True


# --------------------------------------------------------------------------- #
# Application
# --------------------------------------------------------------------------- #
class TimerApp(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID,
                         flags=Gio.ApplicationFlags.FLAGS_NONE)
        self.cfg = load_config()
        self.model = TimerModel(self.cfg["mode"], int(self.cfg["countdown_seconds"]))
        self.window = None
        self.settings_window = None
        self.alarm_proc = None
        self.tray = None
        self._save_id = 0
        self.flash_off = False
        self._flash_count = 0

    # ---- lifecycle -------------------------------------------------------- #
    def do_startup(self):
        Gtk.Application.do_startup(self)
        self.hold()  # keep running while the window is hidden
        self.icons = {
            "play": first_icon("media-playback-start-symbolic", "media-playback-start"),
            "pause": first_icon("media-playback-pause-symbolic", "media-playback-pause"),
            "reset": first_icon("view-refresh-symbolic", "edit-undo-symbolic", "view-refresh"),
            "up": first_icon("go-up-symbolic", "go-up"),
            "down": first_icon("go-down-symbolic", "go-down"),
            "set": first_icon("document-edit-symbolic", "preferences-system-time-symbolic",
                              "edit-symbolic", "document-properties"),
            "pin": first_icon("view-pin-symbolic", "pin-symbolic", "go-top-symbolic", "go-top"),
            "prefs": first_icon("emblem-system-symbolic", "preferences-system-symbolic",
                                "preferences-system"),
            "hide": first_icon("window-minimize-symbolic", "window-close-symbolic",
                               "window-close"),
        }
        self.tray_icon_name = first_icon("alarm-symbolic", "preferences-system-time-symbolic",
                                         "chronometer", "appointment-soon", "clock")
        self.window = TimerWindow(self)
        self.add_window(self.window)
        self.setup_tray()
        GLib.timeout_add(200, self.on_tick)

    def do_activate(self):
        # First launch: honour saved visibility; later launches: show the window
        if getattr(self, "_activated", False) or self.cfg.get("visible", True):
            self.show_window()
        self._activated = True

    # ---- tray ------------------------------------------------------------- #
    def setup_tray(self):
        if HAVE_XAPP:
            self.tray = XApp.StatusIcon()
            self.tray.set_icon_name(self.tray_icon_name)
            self.tray.set_tooltip_text(APP_NAME)
            self.tray.set_name(APP_NAME)
            self.tray.connect("activate", self.on_tray_activate)
            self.tray.set_secondary_menu(self.build_menu())
            self.tray.connect("button-press-event", self.on_xapp_press)
        else:
            self.tray = Gtk.StatusIcon.new_from_icon_name(self.tray_icon_name)
            self.tray.set_tooltip_text(APP_NAME)
            self.tray.connect("activate", lambda *_: self.toggle_window())
            self.tray.connect("popup-menu", self.on_gtk_tray_menu)

    def on_tray_activate(self, icon, button, time_):
        if button == 1:
            self.toggle_window()

    def on_xapp_press(self, icon, x, y, button, time_, panel_position):
        if button == 3:
            # Rebuild so check-items reflect the current state
            self.tray.set_secondary_menu(self.build_menu())
        elif button == 2:
            self.toggle()

    def on_gtk_tray_menu(self, icon, button, time_):
        menu = self.build_menu()
        menu.popup(None, None, Gtk.StatusIcon.position_menu, icon, button, time_)

    def build_menu(self):
        menu = Gtk.Menu()

        def item(label, cb, sensitive=True):
            mi = Gtk.MenuItem(label=label)
            mi.connect("activate", lambda *_: cb())
            mi.set_sensitive(sensitive)
            menu.append(mi)

        def check(label, active, cb, radio_group=None):
            mi = Gtk.CheckMenuItem(label=label)
            if radio_group:
                mi.set_draw_as_radio(True)
            mi.set_active(active)
            mi.connect("toggled", lambda w: cb(w.get_active()))
            menu.append(mi)

        visible = self.window is not None and self.window.get_visible()
        item("Hide timer" if visible else "Show timer", self.toggle_window)
        menu.append(Gtk.SeparatorMenuItem())
        item("Pause" if self.model.running else "Start", self.toggle)
        item("Reset", self.reset)
        menu.append(Gtk.SeparatorMenuItem())
        check("Count up", self.model.mode == "up",
              lambda a: a and self.set_mode("up"), radio_group=True)
        check("Count down", self.model.mode == "down",
              lambda a: a and self.set_mode("down"), radio_group=True)
        item(f"Set countdown time… ({format_time(self.model.countdown_seconds, True)})",
             lambda: self.ask_countdown(None))
        menu.append(Gtk.SeparatorMenuItem())
        check("Always on top", self.cfg["keep_above"], self.set_keep_above)
        item("Settings…", self.show_settings)
        menu.append(Gtk.SeparatorMenuItem())
        item("Quit", self.quit_app)
        menu.show_all()
        return menu

    # ---- actions ---------------------------------------------------------- #
    def toggle(self):
        self.stop_alarm()
        self.model.toggle()
        self.refresh()

    def reset(self):
        self.stop_alarm()
        self.model.reset()
        self.refresh()

    def alarm_playing(self):
        return self.alarm_proc is not None and self.alarm_proc.poll() is None

    def start_alarm(self):
        self.stop_alarm()
        self.alarm_proc = play_alarm(self.cfg.get("alarm_sound", ""))

    def stop_alarm(self):
        if self.alarm_playing():
            self.alarm_proc.terminate()
            try:
                self.alarm_proc.wait(timeout=1)
            except subprocess.TimeoutExpired:
                self.alarm_proc.kill()
        self.alarm_proc = None

    def set_mode(self, mode):
        self.stop_alarm()
        self.model.set_mode(mode)
        self.cfg["mode"] = mode
        self.schedule_save()
        self.refresh()

    def toggle_mode(self):
        self.set_mode("up" if self.model.mode == "down" else "down")

    def set_keep_above(self, value):
        if self.cfg["keep_above"] == value:
            return
        self.cfg["keep_above"] = value
        self.window.set_keep_above(value)
        if self.window.btn_pin.get_active() != value:
            self.window.btn_pin.set_active(value)
        if self.settings_window:
            self.settings_window.sync_keep_above(value)
        self.schedule_save()

    def show_window(self):
        x, y = self.cfg.get("x"), self.cfg.get("y")
        if x is not None and y is not None:
            self.window.move(int(x), int(y))
        self.window.show()
        self.window.present()
        self.window.set_keep_above(self.cfg["keep_above"])
        self.cfg["visible"] = True
        self.schedule_save()

    def hide_window(self):
        self.window.hide()
        self.cfg["visible"] = False
        self.schedule_save()

    def toggle_window(self):
        if self.window.get_visible():
            self.hide_window()
        else:
            self.show_window()

    def show_settings(self):
        if self.settings_window is None:
            self.settings_window = SettingsWindow(self)
        self.settings_window.present()

    def ask_countdown(self, parent):
        dlg = Gtk.Dialog(title="Set countdown", transient_for=parent, modal=True)
        dlg.set_keep_above(True)
        dlg.add_buttons("Cancel", Gtk.ResponseType.CANCEL,
                        "Set", Gtk.ResponseType.OK)
        dlg.set_default_response(Gtk.ResponseType.OK)
        box = Gtk.Box(spacing=6)
        box.set_border_width(12)
        total = self.model.countdown_seconds
        spins = []
        for label, maxv, val in (("h", 99, total // 3600),
                                 ("m", 59, (total % 3600) // 60),
                                 ("s", 59, total % 60)):
            sp = Gtk.SpinButton.new_with_range(0, maxv, 1)
            sp.set_value(val)
            sp.set_activates_default(True)
            sp.set_wrap(maxv == 59)
            box.pack_start(sp, False, False, 0)
            box.pack_start(Gtk.Label(label=label), False, False, 0)
            spins.append(sp)

        presets = Gtk.Box(spacing=4)
        presets.set_border_width(6)
        presets.set_halign(Gtk.Align.CENTER)
        for mins in (1, 5, 10, 15, 25, 30, 60):
            b = Gtk.Button(label=f"{mins}m")

            def on_preset(_b, m=mins):
                spins[0].set_value(m // 60)
                spins[1].set_value(m % 60)
                spins[2].set_value(0)
            b.connect("clicked", on_preset)
            presets.pack_start(b, False, False, 0)

        area = dlg.get_content_area()
        area.add(box)
        area.add(presets)
        dlg.show_all()
        if dlg.run() == Gtk.ResponseType.OK:
            for sp in spins:
                sp.update()
            secs = (int(spins[0].get_value()) * 3600 + int(spins[1].get_value()) * 60
                    + int(spins[2].get_value()))
            if secs > 0:
                self.model.countdown_seconds = secs
                self.cfg["countdown_seconds"] = secs
                self.model.set_mode("down")
                self.model.reset()
                self.cfg["mode"] = "down"
                self.schedule_save()
        dlg.destroy()
        self.refresh()

    def apply_config(self):
        self.window.apply_config()
        self.refresh()
        self.schedule_save()

    def quit_app(self):
        if self.window:
            x, y = self.window.get_position()
            if self.window.get_visible():
                self.cfg["x"], self.cfg["y"] = x, y
        save_config(self.cfg)
        self.stop_alarm()
        if self.tray is not None and HAVE_XAPP:
            self.tray.set_visible(False)
        self.release()
        self.quit()

    # ---- periodic --------------------------------------------------------- #
    def on_tick(self):
        if self.model.tick():
            self.start_alarm()
            notify("Time's up!", f"Countdown of "
                   f"{format_time(self.model.countdown_seconds, True)} finished.")
            self._flash_count = 12
            self.show_window()
        if self._flash_count > 0:
            self._flash_count -= 1
            self.flash_off = not self.flash_off if self._flash_count else False
        self.refresh()
        return True

    def refresh(self):
        if self.window:
            self.window.update_display()
        if self.tray is not None:
            m = self.model
            text = format_time(m.display_seconds(), self.cfg["always_hours"])
            state = "running" if m.running else ("finished" if m.finished else "paused")
            mode = "Countdown" if m.mode == "down" else "Stopwatch"
            self.tray.set_tooltip_text(f"{APP_NAME}\n{mode}: {text} ({state})")
            if HAVE_XAPP:
                show = self.cfg["show_in_panel"] and (m.running or m.elapsed() > 0)
                self.tray.set_label(text if show else "")

    def schedule_save(self):
        if self._save_id:
            return

        def do_save():
            self._save_id = 0
            save_config(self.cfg)
            return False
        self._save_id = GLib.timeout_add(500, do_save)


def main():
    app = TimerApp()
    return app.run(sys.argv)


if __name__ == "__main__":
    sys.exit(main())
