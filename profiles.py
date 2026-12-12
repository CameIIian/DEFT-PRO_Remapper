"""Local library and portable DEFT PRO profiles."""
from pathlib import Path

import remap

LIBRARY = Path.home() / ".config/deft-pro-remapper/profiles.json"
DEFAULT = "デフォルト"


def check_name(name):
    if (not isinstance(name, str) or not name.strip() or len(name) > 32
            or not name.isprintable() or "/" in name or "\\" in name):
        raise ValueError("名前は / と逆斜線を除く32文字以内で指定してください。")
    return name.strip()


def unique(name, items):
    candidate = check_name(name)
    i = 2
    while candidate in items:
        suffix = f" ({i})"
        candidate = name[:32-len(suffix)] + suffix
        i += 1
    return candidate


def unpack(data, fallback):
    # Also accept input-remapper 1.4's plain {"mapping": ...} presets.
    if not isinstance(data, dict) or "mapping" not in data:
        raise ValueError("mapping のある JSON ファイルを選んでください。")
    if data.get("version", 1) != 1 or data.get("device", remap.DEVICE) != remap.DEVICE:
        raise ValueError("プロファイルの形式または機器が異なります。")
    name = check_name(data.get("name", fallback))
    return name, remap.normalize(remap.decode_preset(data["mapping"]))


def export(path, name, mapping):
    remap.write(path, {"version": 1, "device": remap.DEVICE,
                       "name": check_name(name), "mapping": remap.normalize(mapping)})


def load(current):
    data = remap.read(LIBRARY, {"profiles": {}, "selected": DEFAULT})
    items = {check_name(k): remap.normalize(v) for k, v in data["profiles"].items()}
    selected = data["selected"]
    # Keep an externally modified preset instead of overwriting the library.
    if items.get(selected) != current:
        selected = unique(DEFAULT if not items else "現在の設定", items)
        items[selected] = current
    return selected, items


def save(selected, items):
    remap.write(LIBRARY, {"selected": selected, "profiles": items})
