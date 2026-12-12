"""Run with xvfb-run -a /usr/bin/python3 -m unittest test_gui."""
import os
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch


@unittest.skipUnless(os.getenv("DISPLAY"), "X11 required")
class GuiTests(unittest.TestCase):
    def setUp(self):
        import app
        if not app.Gtk.init_check()[0]:
            self.skipTest("X11 unavailable")
        self.app = app
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        theme = patch.object(app, "THEME_PATH", Path(folder.name) / "appearance.json")
        theme.start()
        self.addCleanup(theme.stop)
        library = patch.object(app.profiles, "LIBRARY", Path(folder.name) / "profiles.json")
        library.start()
        self.addCleanup(library.stop)
        with patch("remap.load", return_value={}):
            self.window = app.Window()
        self.addCleanup(self.window.destroy)
        self.window.show_all()

    def test_switch(self):
        w = self.window
        initial = w.selected
        w.add_profile("作業", {"1,278,1": "KEY_TAB + KEY_LEFTALT"})
        self.assertEqual(w.mapping(), {"1,278,1": "KEY_LEFTALT + KEY_TAB"})
        self.assertEqual(w.target, initial)
        self.assertEqual(w.profile.get_active_id(), "作業")
        w.profile.set_active_id(initial)
        self.assertEqual(w.mapping(), {})
        w.profile.set_active_id("作業")
        w.inputs["1,277,1"].set_active_id("BTN_LEFT")
        with patch.object(w, "close_request", return_value=True):
            w.profile.set_active_id(initial)
        self.assertEqual(w.selected, "作業")
        self.assertTrue(w.dirty)
        with patch("remap.save") as save, patch("app.threading.Thread"):
            w.commit()
            save.assert_called_once_with(w.mapping())
        name, items = self.app.profiles.load(w.mapping())
        self.assertEqual(name, "作業")
        self.assertEqual(items[initial], {})
        self.assertEqual(items[name], w.mapping())

    def test_theme(self):
        app = self.app
        self.assertEqual(self.window.theme.get_active_id(), "system")
        self.assertTrue(app.is_dark("system", "prefer-dark", "Pop"))
        self.assertTrue(app.is_dark("system", "default", "Pop-dark"))
        self.assertFalse(app.is_dark("system", "prefer-light", "Pop-dark"))
        self.assertFalse(app.is_dark("light", "prefer-dark", "Pop-dark"))
        self.assertTrue(app.is_dark("dark", "prefer-light", "Pop"))
        for mode in ["dark", "light", "system"]:
            self.window.theme.set_active_id(mode)
            self.assertEqual(app.remap.read(app.THEME_PATH, {})["mode"], mode)
            self.assertFalse(self.window.dirty)

    def test_status_colors(self):
        for mode in ("light", "dark"):
            self.window.theme.set_active_id(mode)
            for devices, text, color in [
                ([True, True], "接続中・変換稼働中", "#65edaa"),
                ([True, False], "接続中・変換なし", "#ffcf65"),
                ([False], "未接続", "#ff9292"),
            ]:
                with patch("remap.connected", side_effect=devices):
                    self.window.refresh()
                self.assertEqual(self.window.status.get_text(), "●  " + text)
                self.assertIn(color, self.window.status.get_label())

    def test_options(self):
        self.assertEqual(len(self.window.inputs), 12)
        for combo in self.window.inputs.values():
            self.assertEqual([row[0] for row in combo.get_model()][:4],
                             ["既定", "左クリック", "右クリック", "中央クリック"])

    def test_capture(self):
        app = self.app
        combo = self.window.inputs["1,277,1"]

        def record(keys):
            def send():
                dialog = next(w for w in app.Gtk.Window.list_toplevels()
                              if isinstance(w, app.Gtk.Dialog) and w.get_visible())
                try:
                    for name in keys:
                        down = not name.startswith("-")
                        kind = app.Gdk.EventType.KEY_PRESS if down else app.Gdk.EventType.KEY_RELEASE
                        event = app.Gdk.Event.new(kind)
                        event.hardware_keycode = app.ecodes.ecodes["KEY_" + name.strip("-")] + 8
                        dialog.emit("key-press-event" if down else "key-release-event", event)
                except Exception:
                    dialog.response(app.Gtk.ResponseType.CANCEL)
                    raise
                return False

            app.GLib.idle_add(send)
            self.window.record(combo)
            return combo.get_active_id()

        self.assertEqual(record(["A", "A", "B", "-A", "C", "-B", "-C"]), "KEY_A + KEY_B")
        self.assertEqual(record(["RIGHTCTRL", "LEFTSHIFT", "X", "-X", "-LEFTSHIFT", "-RIGHTCTRL"]),
                         "KEY_RIGHTCTRL + KEY_LEFTSHIFT + KEY_X")
        self.assertEqual(record(["LEFTCTRL", "-LEFTCTRL"]), "KEY_LEFTCTRL")
        self.assertEqual(record(["Z", "-Z"]), "KEY_Z")
