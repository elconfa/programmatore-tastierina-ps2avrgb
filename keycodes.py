"""Codici tasto del firmware ps2avrGB (non sono gli usage HID oltre 101) e mappe dei caratteri."""

NAMES = {}
for i in range(26):
    NAMES[4 + i] = chr(ord("a") + i)
for i in range(9):
    NAMES[30 + i] = str(i + 1)
NAMES[39] = "0"
NAMES.update({
    40: "invio", 41: "esc", 42: "backspace", 43: "tab", 44: "spazio", 57: "bloc_maiusc",
    70: "stamp", 71: "bloc_scorr", 72: "pausa", 73: "ins", 74: "inizio", 75: "pagsu", 76: "canc",
    77: "fine", 78: "paggiu", 79: "destra", 80: "sinistra", 81: "giu", 82: "su", 83: "bloc_num",
    84: "num/", 85: "num*", 86: "num-", 87: "num+", 88: "num_invio", 98: "num0", 99: "num.",
    101: "menu", 103: "ctrl", 104: "shift", 105: "alt", 106: "win", 107: "ctrl_dx",
    108: "shift_dx", 109: "altgr", 110: "win_dx",
    113: "spegni", 114: "sospendi", 115: "risveglia", 116: "email", 117: "cerca_web",
    118: "home_web", 119: "web_indietro", 120: "web_avanti", 121: "web_stop", 122: "web_aggiorna",
    123: "preferiti", 124: "traccia_succ", 125: "traccia_prec", 126: "stop", 127: "play",
    128: "muto", 129: "volume_su", 130: "volume_giu", 131: "media", 132: "calcolatrice",
    133: "risorse_pc", 134: "screensaver", 135: "rec", 136: "riavvolgi", 137: "riduci",
    138: "espelli", 144: "num=",
})
for i in range(12):
    NAMES[58 + i] = "f%d" % (i + 1)
    NAMES[145 + i] = "f%d" % (i + 13)
for i in range(9):
    NAMES[89 + i] = "num%d" % (i + 1)

# Tasti speciali assegnabili solo come "tasto singolo" (non nelle macro)
SPECIAL = {
    254: "FN", 248: "FN2", 246: "FN3", 252: "FN2_fisso", 247: "FN3_fisso",
    243: "blocca_win", 244: "blocca_tastiera", 245: "led_on_off", 249: "led_meno",
    250: "led_piu", 253: "led_modo",
}

ALIASES = {
    "enter": "invio", "return": "invio", "space": "spazio", "delete": "canc", "del": "canc",
    "insert": "ins", "home": "inizio", "end": "fine", "pgup": "pagsu", "page_up": "pagsu",
    "pgdn": "paggiu", "page_down": "paggiu", "up": "su", "down": "giu", "left": "sinistra",
    "right": "destra", "maiusc": "shift", "control": "ctrl", "cmd": "win", "gui": "win",
    "command": "win", "option": "alt", "ralt": "altgr", "play_pause": "play", "mute": "muto",
    "vol_su": "volume_su", "vol_giu": "volume_giu", "escape": "esc", "printscreen": "stamp",
    "capslock": "bloc_maiusc", "numlock": "bloc_num", "calc": "calcolatrice",
}

MODIFIERS = set(range(103, 111))
SHIFT, ALTGR = 104, 109
MOD_ORDER = [103, 107, 105, 109, 104, 108, 106, 110]

BY_NAME = {v: k for k, v in NAMES.items()}
SPECIAL_BY_NAME = {v.lower(): k for k, v in SPECIAL.items()}


def name_of(code):
    if code in NAMES:
        return NAMES[code]
    if code in SPECIAL:
        return SPECIAL[code]
    return "k%d" % code


def code_of(name, allow_special=False):
    """Nome -> codice. Accetta anche 'k45'. Ritorna None se sconosciuto."""
    n = name.strip().lower()
    n = ALIASES.get(n, n)
    if n in BY_NAME:
        return BY_NAME[n]
    if n.startswith("k") and n[1:].isdigit() and 1 <= int(n[1:]) <= 188:
        return int(n[1:])
    if allow_special and n in SPECIAL_BY_NAME:
        return SPECIAL_BY_NAME[n]
    return None


# --------------------------------------------------------------------------
# Carattere -> (codice, modificatori) secondo la disposizione del PC che riceve
# --------------------------------------------------------------------------

def _base_map():
    m = {}
    for i in range(26):
        c = chr(ord("a") + i)
        m[c] = (4 + i, ())
        m[c.upper()] = (4 + i, (SHIFT,))
    for i, c in enumerate("1234567890"):
        m[c] = (30 + i, ())
    m[" "] = (44, ())
    m["\n"] = (40, ())
    m["\t"] = (43, ())
    return m


def _add(m, code, plain, shifted=None, altgr=None, altgr_shift=None):
    if plain:
        m[plain] = (code, ())
    if shifted:
        m[shifted] = (code, (SHIFT,))
    if altgr:
        m[altgr] = (code, (ALTGR,))
    if altgr_shift:
        m[altgr_shift] = (code, (ALTGR, SHIFT))


def _italian():
    m = _base_map()
    for i, c in enumerate('!"£$%&/()='):
        m[c] = (30 + i, (SHIFT,))
    _add(m, 45, "'", "?")
    _add(m, 46, "ì", "^")
    _add(m, 47, "è", "é", "[", "{")
    _add(m, 48, "+", "*", "]", "}")
    _add(m, 50, "ù", "§")
    _add(m, 51, "ò", "ç", "@")
    _add(m, 52, "à", "°", "#")
    _add(m, 53, "\\", "|")
    _add(m, 54, ",", ";")
    _add(m, 55, ".", ":")
    _add(m, 56, "-", "_")
    _add(m, 100, "<", ">")
    m["€"] = (8, (ALTGR,))
    return m


def _us():
    m = _base_map()
    for i, c in enumerate("!@#$%^&*()"):
        m[c] = (30 + i, (SHIFT,))
    for code, a, b in [(45, "-", "_"), (46, "=", "+"), (47, "[", "{"), (48, "]", "}"),
                       (49, "\\", "|"), (51, ";", ":"), (52, "'", '"'), (53, "`", "~"),
                       (54, ",", "<"), (55, ".", ">"), (56, "/", "?")]:
        _add(m, code, a, b)
    return m


LAYOUTS = {"Italiano": _italian(), "US (inglese)": _us()}
