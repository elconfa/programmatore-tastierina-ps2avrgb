"""Scrive una mappa di test: ogni posizione (righe 0-5, colonne 0-7) del layer 1 manda un tasto
diverso (a-z, 1-0, F13-F24), cosi' premendo i tasti fisici si scopre la loro posizione nella matrice.
Gli altri layer restano quelli del backup."""
import json
import sys

import ps2avr

CODES = list(range(4, 30)) + list(range(30, 40)) + list(range(145, 157))   # 26 + 10 + 12 = 48
NAMES = [chr(ord("a") + i) for i in range(26)] + list("1234567890") + ["f%d" % n for n in range(13, 25)]

backup = json.load(open(sys.argv[1]))
layers = [bytearray(bytes.fromhex(l)) for l in backup["keymap"]]
layer0 = bytearray(ps2avr.LAYER_SIZE)
for i, code in enumerate(CODES):
    layer0[i] = code          # posizione i -> riga i//8, colonna i%8
layers[0] = layer0

ps2avr.write_config(layers=layers)
print("MAPPA:", {NAMES[i]: (i // 8, i % 8) for i in range(48)})
