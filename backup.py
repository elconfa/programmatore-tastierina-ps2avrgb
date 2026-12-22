"""Legge (solo lettura) tutta la configurazione della tastierina e la salva in backup_*.json."""
import json
import os
import time

import ps2avr

with ps2avr.Keyboard() as kb:
    info = kb.info()
    data = {
        "info": info.hex(),
        "version": ps2avr.version_of(info),
        "keymap": [l.hex() for l in kb.keymap()],
        "dual_action": kb.dual_action().hex(),
        "custom_macros": [kb.custom_macro(i).hex() for i in range(12)],
        "quick_macros": [kb.quick_macro(i).hex() for i in range(12)],
    }
name = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                    time.strftime("backup_%Y%m%d_%H%M%S.json"))
with open(name, "w") as f:
    json.dump(data, f, indent=1)
print("firmware", data["version"], "info", info.hex())
for li, layer in enumerate(data["keymap"]):
    b = bytes.fromhex(layer)
    used = [(i // 8, i % 8, v) for i, v in enumerate(b) if v not in (0, 255)]
    print("layer %d:" % li, used)
for i, m in enumerate(data["custom_macros"]):
    b = bytes.fromhex(m)
    if b[0] not in (0, 255):
        print("custom %d:" % (i + 1), b.rstrip(b"\x00\xff").hex(" "))
for i, m in enumerate(data["quick_macros"]):
    b = bytes.fromhex(m)
    if b[0] not in (0, 255):
        print("quick %d:" % (i + 1), b.rstrip(b"\x00\xff").hex(" "))
print("backup:", name)
