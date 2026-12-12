"""DEFT Pro Bluetooth / input-remapper 1.4."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

from evdev import ecodes

DEVICE = "DEFT Pro TrackBall"
PRESET = "DEFT PRO Remapper"
ROOT = Path.home() / ".config/input-remapper"
SERVICE = "input-remapper-daemon.service"
# Physical label, X11 button, evdev input-remapper key
BUTTONS = [
    ("左クリック", 1, "1,272,1"), ("右クリック", 3, "1,273,1"),
    ("中央クリック", 2, "1,274,1"), ("戻る", 8, "1,275,1"),
    ("進む", 9, "1,276,1"), ("Fn1", 10, "1,277,1"),
    ("Fn2", 11, "1,278,1"), ("Fn3", 12, "1,279,1"),
    ("チルト左", 6, "2,6,-1"), ("チルト右", 7, "2,6,1"),
    ("スクロール上", 4, "2,8,1"), ("スクロール下", 5, "2,8,-1"),
]
WINDOW_SWITCH = "KEY_LEFTALT + KEY_TAB"
# Tap Tab once, then wait for the button release inside the Alt modifier.
WINDOW_SWITCH_MACRO = "m(KEY_LEFTALT,k(KEY_TAB).h())"

ACTIONS = {
    "": "既定",
    "BTN_LEFT": "左クリック", "BTN_RIGHT": "右クリック", "BTN_MIDDLE": "中央クリック",
    "BTN_SIDE": "戻る", "BTN_EXTRA": "進む",
    "KEY_LEFTCTRL + KEY_C": "コピー",
    "KEY_LEFTCTRL + KEY_V": "貼り付け", "KEY_LEFTCTRL + KEY_X": "切り取り",
    "KEY_LEFTCTRL + KEY_Z": "元に戻す", "KEY_LEFTCTRL + KEY_S": "保存",
    "KEY_LEFTCTRL + KEY_W": "タブを閉じる", "KEY_LEFTCTRL + KEY_T": "新しいタブ",
    "KEY_LEFTCTRL + KEY_TAB": "次のタブ",
    "KEY_LEFTCTRL + KEY_LEFTSHIFT + KEY_TAB": "前のタブ",
    WINDOW_SWITCH: "ウィンドウ切替", "KEY_LEFTMETA": "Super",
    "KEY_ENTER": "Enter", "KEY_ESC": "Esc", "KEY_SPACE": "スペース",
    "KEY_PAGEUP": "Page Up", "KEY_PAGEDOWN": "Page Down",
    "KEY_VOLUMEDOWN": "音量を下げる", "KEY_VOLUMEUP": "音量を上げる",
    "KEY_MUTE": "ミュート", "KEY_PLAYPAUSE": "再生 / 一時停止",
    "disable": "無効",
}


def connected(name=DEVICE):
    for path in Path("/sys/class/input").glob("event*/device/name"):
        try:
            if path.read_text().strip() == name:
                return True
        except OSError:  # Bluetooth disconnect during enumeration
            continue
    return False


def read(path, default):
    try:
        return json.loads(path.read_text())
    except FileNotFoundError:
        return default


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as out:
        json.dump(data, out, ensure_ascii=False, indent=4)
        out.write("\n")
    os.replace(out.name, path)


def preset_path(root=ROOT):
    return root / "presets" / DEVICE / (PRESET + ".json")


def output_device(action):
    return "mouse" if action.startswith("BTN_") else "keyboard"


def encode_preset(mapping):
    # Input Remapper 1.4 indexes every output as (symbol, target_uinput).
    preset = {}
    for key, action in normalize(mapping).items():
        symbol = WINDOW_SWITCH_MACRO if action == WINDOW_SWITCH else action
        preset[key] = [symbol, output_device(action)]
    return preset


def decode_preset(mapping):
    # Earlier releases of this app and portable profiles store plain strings.
    if not isinstance(mapping, dict):
        raise ValueError("mapping の形式が正しくありません。")
    result = {}
    for key, value in mapping.items():
        if isinstance(value, list):
            if (len(value) != 2 or not isinstance(value[0], str)
                    or value[1] != output_device(value[0])):
                raise ValueError("割り当ての出力先が正しくありません。")
            value = WINDOW_SWITCH if value[0] == WINDOW_SWITCH_MACRO else value[0]
        result[key] = value
    validate(result)
    return result


def load(root=ROOT):
    return decode_preset(read(preset_path(root), {"mapping": {}})["mapping"])


def verify_saved(mapping, root=ROOT):
    if read(preset_path(root), {}).get("mapping") != encode_preset(mapping):
        raise ValueError("保存した割り当てと出力先を確認できません。もう一度保存してください。")


MODIFIERS = {f"KEY_{side}{key}" for side in ("LEFT", "RIGHT")
             for key in ("SHIFT", "ALT", "CTRL", "META")}


def ordered(value):
    # Stable sort keeps the order of ordinary keys.
    return " + ".join(sorted(value.split(" + "), key=lambda key: key not in MODIFIERS))


def normalize(mapping):
    validate(mapping)
    return {key: ordered(value) for key, value in mapping.items()}


def validate(mapping):
    if not isinstance(mapping, dict):
        raise ValueError("mapping はボタンと割り当ての組で指定してください。")
    if mapping.get("1,272,1", "BTN_LEFT") != "BTN_LEFT" and not any(
        k.startswith("1,") and v == "BTN_LEFT" for k, v in mapping.items()
    ):
        raise ValueError("左クリックを別のボタンに割り当ててください。")
    for key, value in mapping.items():
        if key not in {b[2] for b in BUTTONS} or not isinstance(value, str) or not value:
            raise ValueError("未対応のボタンまたは割り当てです。")
        if value in ACTIONS:
            continue
        keys = value.split(" + ")
        if (len(keys) > 16 or len(set(keys)) != len(keys) or
                any(not k.startswith("KEY_") or ecodes.ecodes.get(k) not in ecodes.KEY
                    for k in keys)):
            raise ValueError("キー名または組み合わせが正しくありません。")


def save(mapping, root=ROOT):
    mapping = normalize(mapping)
    config = read(root / "config.json", {"version": "1.4.0"})
    auto = config.setdefault("autoload", {})
    if auto.get(DEVICE) not in (None, PRESET):
        raise ValueError("別のプリセットが自動適用中です。Input Remapper で解除してください。")
    if mapping:
        auto[DEVICE] = PRESET
    else:
        auto.pop(DEVICE, None)
    write(preset_path(root), {"mapping": encode_preset(mapping)})
    verify_saved(mapping, root)
    write(root / "config.json", config)


def enabled():
    return subprocess.run(["systemctl", "is-enabled", "--quiet", SERVICE]).returncode == 0


def apply(mapping):
    from pydbus import SystemBus
    verify_saved(mapping)
    if mapping and (not enabled() or subprocess.run(
            ["systemctl", "is-active", "--quiet", SERVICE]).returncode):
        subprocess.run(["pkexec", "/usr/bin/systemctl", "enable", "--now", SERVICE],
                       check=True)
    bus = SystemBus()
    if not mapping and not bus.get("org.freedesktop.DBus").NameHasOwner("inputremapper.Control"):
        return "標準設定に戻しました"
    daemon = bus.get("inputremapper.Control", timeout=4)
    daemon.set_config_dir(str(ROOT), timeout=3)
    if not mapping:
        daemon.stop_injecting(DEVICE, timeout=4)
        return "標準設定に戻しました"
    if not connected():
        return "保存済み • 接続時に自動適用します"
    if daemon.start_injecting(DEVICE, PRESET, timeout=6):
        for _ in range(30):
            time.sleep(.15)
            state = daemon.get_state(DEVICE, timeout=2)
            if state == 4:
                return "適用済み • ログイン時と再接続時に自動適用します"
            if state in (3, 5, 6):
                break
    raise RuntimeError("適用できません。接続を確認して再試行してください。")
