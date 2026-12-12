#!/usr/bin/python3
import threading
from pathlib import Path
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Gdk, GLib, Gio
from evdev import ecodes
import remap
import profiles

THEME_PATH = Path.home() / ".config/deft-pro-remapper/appearance.json"
MODES = {"system": "システムに合わせる", "light": "ライト", "dark": "ダーク"}
# Light and dark colors are paired by role.
COLORS = {
    "page": ("#eef3f7", "#101820"),
    "card": ("#ffffff", "#1c2834"),
    "ink": ("#192f46", "#f1f6fa"),
    "muted": ("#465e73", "#bfcedb"),
    "field": ("#f6f9fc", "#293b4c"),
    "edge": ("#9aaebe", "#627b91"),
    "hover": ("#e1edf5", "#385165"),
    "accent": ("#08746b", "#6de1cf"),
    "onaccent": ("#ffffff", "#082d2b"),
    "hint": ("#d8efed", "#183e40"),
    "hinttext": ("#105654", "#a5ede3"),
    "active": ("#adeade", "#225552"),
    "error": ("#a72820", "#ffaba5"),
}

CSS = """
window, .body {background:@page; color:@ink}
.banner {background:#17314a; color:white; padding:16px 24px}
.title {font-size:23px; font-weight:bold}
.eyebrow {color:#85ddd1; font-size:11px; letter-spacing:2px; font-weight:bold}
.card {background:@card; color:@ink; border-radius:12px; padding:12px 16px}
.group {font-weight:bold; font-size:15px; padding:6px 0 10px}
.row {padding:5px 4px; border-radius:6px}
.row.active {background:@active}
.muted {color:@muted; font-size:13px}
.test {background:@hint; color:@hinttext; border-radius:8px}
.test label {padding:10px 14px}
button, combobox button, menu, menuitem {
    background:@field; color:@ink; text-shadow:none; box-shadow:none;
}
button, combobox button {border:1px solid @edge; border-radius:6px}
button:hover, combobox button:hover {background:@hover; color:@ink}
button:focus, combobox button:focus {border-color:@accent}
menu {border:1px solid @edge; padding:4px}
menu arrow {background:@field; box-shadow:none}
menu arrow:hover {background:@hover}
menuitem {padding:3px 10px; border-radius:4px}
button.primary, button.primary:hover, menuitem:hover, menuitem:selected {
    background:@accent; color:@onaccent; border-color:@accent;
}
button.primary {font-weight:bold; padding:9px 22px}
button.primary:hover {box-shadow:inset 0 0 0 2px @onaccent}
button label, button cellview, button arrow, menuitem cellview, menuitem label,
menu arrow {color:inherit; text-shadow:none; -gtk-icon-shadow:none}
.error {color:@error}
"""


def is_dark(mode, scheme, gtk_theme):
    if mode != "system":
        return mode == "dark"
    if scheme in ("prefer-light", "prefer-dark"):
        return scheme == "prefer-dark"
    return "dark" in gtk_theme.lower()


def styled(widget, name):
    widget.get_style_context().add_class(name)
    return widget


def label(text, style=None):
    w = Gtk.Label(label=text, xalign=0)
    return styled(w, style) if style else w


def button(text, callback):
    w = Gtk.Button(label=text)
    w.connect("clicked", callback)
    return w


def box(vertical=False, spacing=0):
    return Gtk.Box(orientation=Gtk.Orientation.VERTICAL if vertical else Gtk.Orientation.HORIZONTAL,
                   spacing=spacing)


def shortcut(value):
    names = {"LEFTCTRL": "Ctrl", "LEFTSHIFT": "Shift", "LEFTALT": "Alt", "LEFTMETA": "Super",
             "RIGHTCTRL": "右Ctrl", "RIGHTSHIFT": "右Shift", "RIGHTALT": "右Alt", "RIGHTMETA": "右Super"}
    return " + ".join(names.get(s[4:], s[4:]) for s in value.split(" + "))


class Window(Gtk.Window):
    def __init__(self):
        super().__init__(title=remap.PRESET)
        self.set_icon_name("input-mouse")
        self.set_position(Gtk.WindowPosition.CENTER)
        self.busy = False
        self.dirty = False
        self.rows = {}
        self.inputs = {}
        original = remap.load()
        self.saved = remap.normalize(original)
        self.target, self.items = profiles.load(self.saved)
        self.selected = self.target
        main = box(True)
        self.add(main)
        banner = styled(box(False, 16), "banner")
        main.add(banner)
        heading = box(True, 3)
        heading.add(label("ELECOM   /   TRACKBALL", "eyebrow"))
        heading.add(label("DEFT PRO", "title"))
        banner.pack_start(heading, True, True, 0)
        self.status = label("")
        banner.add(self.status)
        banner.add(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL))
        banner.add(label("外観"))
        self.theme = Gtk.ComboBoxText()
        for mode, title in MODES.items():
            self.theme.append(mode, title)
        banner.add(self.theme)
        self.setup_theme()
        body = styled(box(True, 10), "body")
        body.set_border_width(20)
        main.add(body)
        body.add(self.profile_bar())
        area = styled(Gtk.EventBox(), "test")
        self.test = label("ここでボタンを押すと該当する行が光ります（標準設定時）")
        area.add(self.test)
        area.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.SCROLL_MASK)
        area.connect("button-press-event", lambda _, event: self.highlight(event.button))
        area.connect("scroll-event", self.scroll)
        body.add(area)
        columns = box(False, 16)
        columns.set_homogeneous(True)
        body.add(columns)
        for title, buttons in [("基本ボタン", remap.BUTTONS[:5]), ("機能ボタン", remap.BUTTONS[5:8]),
                               ("ホイール", remap.BUTTONS[8:])]:
            if title != "ホイール":
                card = styled(box(True), "card")
                columns.add(card)
            card.add(label(title, "group"))
            for name, number, key in buttons:
                row = styled(box(False, 6), "row")
                self.rows[number] = row
                card.add(row)
                row.pack_start(label(name), True, True, 0)
                combo = Gtk.ComboBoxText()
                for value, text in remap.ACTIONS.items():
                    combo.append(value, text)
                combo.set_size_request(185, -1)
                self.inputs[key] = combo
                self.select(combo, self.saved.get(key, ""))
                combo.connect("changed", self.changed)
                row.add(combo)
                record = button("⌨", lambda _, c=combo: self.record(c))
                record.set_tooltip_text("キーボードでショートカットを入力")
                row.add(record)
        body.add(label("⌨ で好きなキーを記録できます。初回の自動適用には管理者認証が必要です。", "muted"))
        footer = box(False, 8)
        body.add(footer)
        footer.add(button("標準に戻す", self.reset))
        self.message = label("保存した設定を読み込みました" if self.saved else "割り当てを選んでください", "muted")
        self.message.set_line_wrap(True)
        self.message.set_max_width_chars(32)
        footer.pack_start(self.message, True, True, 8)
        footer.add(styled(button("保存して適用", self.commit), "primary"))
        self.connect("delete-event", self.close_request)
        self.connect("destroy", lambda *_: Gtk.main_quit() if Gtk.main_level() else None)
        if original != self.saved:
            self.report("キー順を修正しました。「保存して適用」で反映してください。")
        self.refresh()
        timer = GLib.timeout_add_seconds(3, self.refresh)
        self.connect("destroy", lambda *_: GLib.source_remove(timer))

    def profile_bar(self):
        bar = box(False, 8)
        bar.add(label("プロファイル"))
        self.profile = Gtk.ComboBoxText()
        self.profile.get_cells()[0].set_property("max-width-chars", 18)
        self.refresh_profiles()
        self.profile.connect("changed", self.switch_profile)
        bar.pack_start(self.profile, True, True, 0)
        bar.add(button("別名で保存", self.save_as))
        bar.add(button("読み込み", lambda _: self.profile_file(False)))
        bar.add(button("書き出し", lambda _: self.profile_file(True)))
        self.delete_button = button("削除", self.delete_profile)
        bar.add(self.delete_button)
        self.delete_button.set_sensitive(self.selected != self.target)
        return bar

    def refresh_profiles(self):
        self.profile.remove_all()
        for name in self.items:
            self.profile.append(name, name)
        self.profile.set_active_id(self.selected)

    def show_profile(self, name):
        self.selected = name
        self.saved = self.items[name]
        for key, combo in self.inputs.items():
            self.select(combo, self.saved.get(key, ""))
        self.changed()
        self.delete_button.set_sensitive(name != self.target)

    def switch_profile(self, combo):
        name = combo.get_active_id()
        if not name or name == self.selected:
            return
        if self.close_request():
            combo.set_active_id(self.selected)
            return
        self.show_profile(name)

    def add_profile(self, name, mapping):
        if name in self.items:
            raise ValueError("同名のプロファイルがあります。別の名前を指定してください。")
        updated = {**self.items, name: remap.normalize(mapping)}
        profiles.save(self.target, updated)
        self.items = updated
        self.show_profile(name)
        self.refresh_profiles()

    def save_as(self, *_):
        dialog = Gtk.Dialog(title="別名で保存", transient_for=self, modal=True)
        dialog.add_button("キャンセル", Gtk.ResponseType.CANCEL)
        dialog.add_button("保存", Gtk.ResponseType.OK)
        dialog.set_default_response(Gtk.ResponseType.OK)
        dialog.set_border_width(14)
        entry = Gtk.Entry(max_length=32, activates_default=True, placeholder_text="例　仕事用")
        dialog.get_content_area().add(entry)
        dialog.show_all()
        try:
            if dialog.run() == Gtk.ResponseType.OK:
                self.add_profile(profiles.check_name(entry.get_text()), self.mapping())
        except (ValueError, OSError) as exc:
            self.report(str(exc), True)
        finally:
            dialog.destroy()

    def delete_profile(self, *_):
        if self.selected == self.target:
            return
        dialog = Gtk.MessageDialog(transient_for=self, modal=True, message_type=Gtk.MessageType.QUESTION,
                                   text=f"「{self.selected}」と編集中の内容を削除しますか？")
        dialog.add_button("キャンセル", Gtk.ResponseType.CANCEL)
        dialog.add_button("削除", Gtk.ResponseType.OK)
        try:
            if dialog.run() == Gtk.ResponseType.OK:
                updated = self.items.copy()
                del updated[self.selected]
                profiles.save(self.target, updated)
                self.items = updated
                self.show_profile(self.target)
                self.refresh_profiles()
        except OSError as exc:
            self.report(str(exc), True)
        finally:
            dialog.destroy()

    def profile_file(self, export):
        action = Gtk.FileChooserAction.SAVE if export else Gtk.FileChooserAction.OPEN
        title = "JSON を書き出し" if export else "JSON を読み込み"
        dialog = Gtk.FileChooserDialog(title=title, transient_for=self, modal=True, action=action)
        dialog.add_button("キャンセル", Gtk.ResponseType.CANCEL)
        dialog.add_button(title, Gtk.ResponseType.OK)
        file_filter = Gtk.FileFilter()
        file_filter.set_name("JSON (*.json)")
        file_filter.add_pattern("*.[jJ][sS][oO][nN]")
        dialog.add_filter(file_filter)
        if export:
            dialog.set_current_name(self.selected + ".json")
            dialog.set_do_overwrite_confirmation(True)
        result = dialog.run()
        filename = dialog.get_filename()
        dialog.destroy()
        if result != Gtk.ResponseType.OK or not filename:
            return
        path = Path(filename)
        try:
            if export:
                profiles.export(path, self.selected, self.mapping())
                self.report("JSON に書き出しました。適用状態は変わりません。")
            else:
                name, mapping = profiles.unpack(remap.read(path, None), path.stem[:32])
                if not self.close_request():
                    self.add_profile(profiles.unique(name, self.items), mapping)
        except (OSError, ValueError, RecursionError) as exc:
            self.report(str(exc), True)

    def setup_theme(self):
        try:
            mode = remap.read(THEME_PATH, {}).get("mode")
        except (OSError, ValueError, AttributeError):
            mode = None
        self.theme.set_active_id(mode if isinstance(mode, str) and mode in MODES else "system")
        self.css = Gtk.CssProvider()
        screen = self.get_screen()
        Gtk.StyleContext.add_provider_for_screen(screen, self.css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.desktop = Gio.Settings.new("org.gnome.desktop.interface")
        handler = self.desktop.connect("changed", self.apply_theme)

        def cleanup(*_):
            self.desktop.disconnect(handler)
            Gtk.StyleContext.remove_provider_for_screen(screen, self.css)

        self.connect("destroy", cleanup)
        self.theme.connect("changed", self.change_theme)
        self.apply_theme()

    def apply_theme(self, *_):
        dark = is_dark(self.theme.get_active_id(), self.desktop.get_string("color-scheme"),
                       self.desktop.get_string("gtk-theme"))
        palette = "".join(f"@define-color {name} {pair[dark]};\n" for name, pair in COLORS.items())
        self.css.load_from_data((palette + CSS).encode())

    def change_theme(self, combo):
        self.apply_theme()
        try:
            remap.write(THEME_PATH, {"mode": combo.get_active_id()})
        except OSError as exc:
            self.report(f"外観を保存できませんでした　{exc}", True)

    def refresh(self):
        if not remap.connected():
            color, status = "#ff9292", "未接続"
        elif remap.connected(f"input-remapper {remap.DEVICE} forwarded"):
            color, status = "#65edaa", "接続中・変換稼働中"
        else:
            color, status = "#ffcf65", "接続中・変換なし"
        self.status.set_markup(f'<span foreground="{color}" weight="bold">●  {status}</span>')
        self.profile.set_tooltip_text(f"自動適用の保存先　{self.target}")
        return True

    def highlight(self, number):
        if number in self.rows:
            for n, row in self.rows.items():
                row.get_style_context().remove_class("active")
            styled(self.rows[number], "active")
            name = next(name for name, n, _ in remap.BUTTONS if n == number)
            self.test.set_text(f"検出した入力　{ name }　（ボタン {number}）")
        return True

    def scroll(self, _, event):
        return self.highlight({Gdk.ScrollDirection.UP: 4, Gdk.ScrollDirection.DOWN: 5,
                               Gdk.ScrollDirection.LEFT: 6, Gdk.ScrollDirection.RIGHT: 7}.get(event.direction))

    def select(self, combo, value):
        if not combo.set_active_id(value):
            combo.append(value, shortcut(value))
            combo.set_active_id(value)

    def record(self, combo):
        dialog = Gtk.Dialog(title="キーを記録", transient_for=self, modal=True)
        dialog.add_button("キャンセル", Gtk.ResponseType.CANCEL)
        dialog.set_border_width(18)
        content = dialog.get_content_area()
        content.set_spacing(12)
        content.add(label("キーを重ねて押し、どれかを離すと組み合わせが決まります。"))
        preview = label("入力待ち…", "group")
        preview.set_line_wrap(True)
        preview.set_max_width_chars(36)
        content.add(preview)
        held = {}
        captured = None

        def pressed(_, event):
            key = event.hardware_keycode
            if key in held:  # 長押しによるリピート
                return True
            code = ecodes.bytype[ecodes.EV_KEY].get(key - 8)
            if isinstance(code, (tuple, list)):
                code = code[0]
            if not code or not code.startswith("KEY_"):
                preview.set_text("このキーには対応していません。入力し直してください。")
                held.clear()
                return True
            held[key] = code
            if captured is None:
                preview.set_text(shortcut(" + ".join(held.values())))
            return True

        def released(_, event):
            nonlocal captured
            if event.hardware_keycode not in held:
                return True
            if captured is None:
                captured = " + ".join(held.values())
                preview.set_text(shortcut(captured) + "  （残りのキーを離してください）")
            del held[event.hardware_keycode]
            # 残ったキーのリピートを元の画面に送らない。
            if not held:
                dialog.response(Gtk.ResponseType.OK)
            return True

        def clear_on_blur(*_):
            nonlocal captured
            held.clear()
            captured = None
            preview.set_text("入力待ち…")
            return False

        dialog.connect("key-press-event", pressed)
        dialog.connect("key-release-event", released)
        dialog.connect("focus-out-event", clear_on_blur)
        dialog.show_all()
        if dialog.run() == Gtk.ResponseType.OK and captured:
            self.select(combo, remap.ordered(captured))
        dialog.destroy()

    def mapping(self):
        return {k: c.get_active_id() for k, c in self.inputs.items() if c.get_active_id()}

    def changed(self, *_):
        self.dirty = self.mapping() != self.saved
        if self.dirty or self.selected != self.target:
            self.report("未反映です。「保存して適用」を押してください。")
        else:
            self.report("保存内容と同じです。再適用もできます。")

    def reset(self, *_):
        for combo in self.inputs.values():
            combo.set_active(0)

    def report(self, text, error=False):
        self.message.set_text(text)
        context = self.message.get_style_context()
        (context.add_class if error else context.remove_class)("error")

    def commit(self, *_):
        mapping = self.mapping()
        try:
            remap.save(mapping)
            self.items[self.selected] = mapping
            self.target = self.selected
            self.delete_button.set_sensitive(False)
            profiles.save(self.target, self.items)
        except Exception as exc:
            self.report(str(exc), True)
            return
        self.saved = mapping
        self.dirty = False
        self.busy = True
        self.set_sensitive(False)
        self.report("保存済み • 適用しています…")

        def worker():
            try:
                GLib.idle_add(self.finished, remap.apply(mapping), False)
            except Exception as exc:
                GLib.idle_add(self.finished, "保存済み • 適用失敗　" + str(exc), True)
        threading.Thread(target=worker, daemon=True).start()

    def finished(self, text, error):
        self.busy = False
        self.set_sensitive(True)
        self.report(text, error)
        self.refresh()

    def close_request(self, *_):
        if self.busy or not self.dirty:
            return self.busy
        dialog = Gtk.MessageDialog(transient_for=self, modal=True, message_type=Gtk.MessageType.QUESTION,
                                   text="未保存の変更を破棄しますか？")
        dialog.add_button("編集に戻る", Gtk.ResponseType.CANCEL)
        dialog.add_button("破棄する", Gtk.ResponseType.OK)
        result = dialog.run()
        dialog.destroy()
        return result != Gtk.ResponseType.OK


def main():
    try:
        window = Window()
    except Exception as exc:
        dialog = Gtk.MessageDialog(message_type=Gtk.MessageType.ERROR, buttons=Gtk.ButtonsType.CLOSE,
                                   text="設定を読み込めません", secondary_text=str(exc))
        dialog.run()
        dialog.destroy()
        return
    window.show_all()
    Gtk.main()


if __name__ == "__main__":
    main()
