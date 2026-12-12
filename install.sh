#!/bin/sh
set -eu
cd "$(dirname "$0")"
dir="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
mkdir -p "$dir"
launcher="$dir/deft-pro-remapper.desktop"
cat > "$launcher" <<EOF
[Desktop Entry]
Type=Application
Name=DEFT PRO Remapper
Comment=ELECOM DEFT PRO のボタン割り当て
Exec=/usr/bin/python3 "$PWD/app.py"
Icon=input-mouse
Terminal=false
Categories=Settings;HardwareSettings;
Keywords=ELECOM;Trackball;Mouse;
EOF
desktop-file-validate "$launcher"
