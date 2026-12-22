"""Linguaggio delle macro <-> eventi della tastierina.

Script (una istruzione per riga, # = commento):
    scrivi Ciao a tutti!      scrive il testo (secondo la disposizione scelta)
    tasti ctrl+c alt+tab      combinazioni in fila
    attendi 500               pausa in millisecondi (multipli di 100, max 12700)
    tieni shift / rilascia shift
    ripeti 3 ... fine

Il firmware memorizza una sequenza di tasti: ogni volta che un tasto compare cambia stato
(premuto <-> rilasciato).  Le macro "custom" (flash) hanno 84 passi con pausa, le
"quick" (EEPROM) 76 passi senza pause.
"""

import keycodes as K

CUSTOM_STEPS = 84
QUICK_STEPS = 76
MAX_DELAY_UNITS = 0x7F   # x 100 ms


class MacroError(Exception):
    pass


COMMANDS = {
    "scrivi": "type", "testo": "type", "type": "type",
    "tasti": "keys", "tasto": "keys", "keys": "keys",
    "attendi": "wait", "pausa": "wait", "wait": "wait",
    "tieni": "hold", "hold": "hold",
    "rilascia": "release", "release": "release",
    "ripeti": "repeat", "repeat": "repeat",
    "fine": "end", "end": "end",
}


class _Builder:
    def __init__(self, layout):
        self.layout = K.LAYOUTS[layout]
        self.events = []          # [code, down, delay]
        self.held = []            # tasti tenuti con 'tieni'
        self.auto = []            # modificatori premuti automaticamente (combinazioni/testo)

    def ev(self, code, down):
        self.events.append([code, down, 0])

    def need(self, mods):
        """Lascia premuti solo i modificatori richiesti (oltre a quelli 'tieni')."""
        for m in reversed(list(self.auto)):
            if m not in mods:
                self.ev(m, False)
                self.auto.remove(m)
        for m in mods:
            if m not in self.auto and m not in self.held:
                self.ev(m, True)
                self.auto.append(m)

    def press(self, code):
        self.need([])
        if code in self.held:
            raise MacroError("'%s' e' gia' tenuto premuto" % K.name_of(code))
        self.ev(code, True)
        self.held.append(code)

    def release(self, code):
        self.need([])
        if code not in self.held:
            raise MacroError("'%s' non e' tenuto premuto" % K.name_of(code))
        self.ev(code, False)
        self.held.remove(code)

    def combo(self, mods, key):
        """Preme mods+key e rilascia key; i modificatori restano finche' servono."""
        if key in K.MODIFIERS:
            self.need([m for m in mods if m != key])
        else:
            self.need(mods)
        if key in self.held or key in self.auto:
            raise MacroError("'%s' e' tenuto premuto" % K.name_of(key))
        self.ev(key, True)
        self.ev(key, False)

    def text(self, s):
        for ch in s:
            if ch not in self.layout:
                raise MacroError("il carattere '%s' non si puo' scrivere con questa disposizione" % ch)
            code, mods = self.layout[ch]
            self.combo(list(mods), code)

    def finish(self):
        self.need([])

    def wait(self, ms):
        self.need([])
        if not self.events:
            raise MacroError("una macro non puo' iniziare con 'attendi'")
        units = int(round(ms / 100.0))
        last = self.events[-1]
        if last[2] + units > MAX_DELAY_UNITS:
            raise MacroError("pausa troppo lunga in quel punto (max 12,7 s tra due tasti)")
        last[2] += units


def parse_key_token(tok, layout):
    """'ctrl+shift+a' -> (mods, key). Un carattere singolo usa la disposizione (es. '+', '@')."""
    parts = tok.split("+")
    if tok.endswith("++"):
        parts = parts[:-2] + ["+"]
    parts = [p for p in parts if p != ""] or (["+"] if tok == "+" else [])
    if not parts:
        raise MacroError("combinazione vuota")
    codes = []
    extra_mods = []
    for p in parts:
        c = K.code_of(p)
        if c is None and len(p) == 1 and p in K.LAYOUTS[layout]:
            c, mods = K.LAYOUTS[layout][p]
            extra_mods += list(mods)
        if c is None:
            raise MacroError("tasto sconosciuto: '%s'" % p)
        codes.append(c)
    key = codes[-1]
    mods = []
    for m in codes[:-1] + extra_mods:
        if m not in K.MODIFIERS:
            raise MacroError("in '%s' solo l'ultimo tasto puo' non essere un modificatore" % tok)
        if m not in mods:
            mods.append(m)
    return mods, key


def compile_macro(text, layout):
    """Testo -> lista di [codice, premuto, pausa_100ms]."""
    b = _Builder(layout)
    lines = text.splitlines()

    def run(start, depth):
        i = start
        while i < len(lines):
            raw = lines[i]
            line = raw.strip()
            n = i + 1
            i += 1
            if not line or line.startswith("#"):
                continue
            word, _, arg = line.partition(" ")
            cmd = COMMANDS.get(word.lower())
            try:
                if cmd is None:
                    raise MacroError("comando sconosciuto '%s'" % word)
                if cmd == "type":
                    b.text(raw.lstrip()[len(word) + 1:])
                elif cmd == "keys":
                    toks = arg.split()
                    if not toks:
                        raise MacroError("manca la combinazione")
                    for t in toks:
                        mods, key = parse_key_token(t, layout)
                        b.combo(mods, key)
                elif cmd == "wait":
                    b.wait(int(arg))
                elif cmd in ("hold", "release"):
                    c = K.code_of(arg)
                    if c is None:
                        raise MacroError("tasto sconosciuto: '%s'" % arg)
                    (b.press if cmd == "hold" else b.release)(c)
                elif cmd == "repeat":
                    count = int(arg)
                    if not 1 <= count <= 100:
                        raise MacroError("ripeti: da 1 a 100")
                    end = None
                    for _ in range(count):
                        end = run(i, depth + 1)
                    i = end
                elif cmd == "end":
                    if depth == 0:
                        raise MacroError("'fine' senza 'ripeti'")
                    return i
            except ValueError:
                raise MacroError("riga %d: serve un numero" % n)
            except MacroError as e:
                if str(e).startswith("riga"):
                    raise
                raise MacroError("riga %d: %s" % (n, e))
        if depth:
            raise MacroError("manca 'fine' per chiudere un 'ripeti'")
        return i

    run(0, 0)
    b.finish()
    for c in reversed(list(b.held)):   # rilascia quel che resta tenuto
        b.release(c)
    return b.events


def has_delay(events):
    return any(e[2] for e in events)


def encode_custom(events):
    if len(events) > CUSTOM_STEPS:
        raise MacroError("macro troppo lunga: %d passi (max %d)" % (len(events), CUSTOM_STEPS))
    out = bytearray()
    for code, down, delay in events:
        out += bytes([code, (0x80 if down else 0) | delay])
    return bytes(out).ljust(CUSTOM_STEPS * 2, b"\x00")


def encode_quick(events):
    if len(events) > QUICK_STEPS or has_delay(events):
        raise MacroError("non entra in una quick macro")
    return bytes(e[0] for e in events).ljust(QUICK_STEPS, b"\x00")


def _toggle(codes_delays):
    held = set()
    ev = []
    for code, delay in codes_delays:
        if code in (0, 255) or code >= 189:
            break
        down = code not in held
        (held.add if down else held.discard)(code)
        ev.append([code, down, delay])
    return ev


def decode_custom(data):
    return _toggle([(data[i], data[i + 1] & 0x7F) for i in range(0, len(data) - 1, 2)])


def decode_quick(data):
    return _toggle([(c, 0) for c in data])


def decompile(events, layout):
    """Eventi -> testo leggibile (approssimato ma equivalente)."""
    rev = {}
    for ch, (code, mods) in K.LAYOUTS[layout].items():
        if ch in "\n\t":
            continue
        rev.setdefault((code, frozenset(mods)), ch)
    lines, text, keys = [], [], []

    def flush():
        if text:
            s = "".join(text)
            lines.append("scrivi " + s)
            text.clear()
        if keys:
            lines.append("tasti " + " ".join(keys))
            keys.clear()

    held_mods = []        # modificatori premuti (in ordine)
    used = set()          # modificatori gia' usati in una combinazione
    held_keys = []        # tasti normali tenuti (tieni)
    i = 0
    while i < len(events):
        code, down, delay = events[i]
        nxt = events[i + 1] if i + 1 < len(events) else None
        if code in K.MODIFIERS:
            if down:
                held_mods.append(code)
            else:
                if code in held_mods:
                    held_mods.remove(code)
                if code not in used:
                    if keys or text:
                        flush()
                    keys.append(K.name_of(code))
                used.discard(code)
        elif down and nxt and nxt[0] == code and not nxt[1]:
            for m in held_mods:
                used.add(m)
            ch = rev.get((code, frozenset(held_mods)))
            if ch is not None:
                if keys:
                    flush()
                text.append(ch)
            else:
                if text:
                    flush()
                names = [K.name_of(m) for m in sorted(held_mods, key=K.MOD_ORDER.index)]
                kname = K.name_of(code)
                if code not in K.NAMES and (code, frozenset()) in rev:
                    kname = rev[(code, frozenset())]
                keys.append("+".join(names + [kname]))
            delay = nxt[2] or delay
            i += 1
        else:
            flush()
            lines.append(("tieni " if down else "rilascia ") + K.name_of(code))
            (held_keys.append if down else lambda c: c in held_keys and held_keys.remove(c))(code)
        if delay:
            flush()
            lines.append("attendi %d" % (delay * 100))
        i += 1
    flush()
    return "\n".join(lines)
