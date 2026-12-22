#!/usr/bin/env python3
"""
Programmatore per la tastierina ps2avrGB (23 tasti).
Le macro vengono SCRITTE NELLA TASTIERINA: poi funziona su qualsiasi PC/Mac senza programmi.
"""

import json
import os
import queue
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import keycodes as K
import macros as M
import ps2avr

def _data_dir():
    """Cartella per progetto e backup: accanto al programma (o all'exe); se non e' scrivibile
    (es. PC aziendale senza permessi) usa %APPDATA%\\ProgrammatoreTastierina."""
    import sys
    base = os.path.dirname(sys.executable if getattr(sys, "frozen", False) else os.path.abspath(__file__))
    try:
        test = os.path.join(base, ".scrivibile")
        with open(test, "w"):
            pass
        os.remove(test)
        return base
    except OSError:
        alt = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "ProgrammatoreTastierina")
        os.makedirs(alt, exist_ok=True)
        return alt


APP_DIR = _data_dir()
PROJECT_PATH = os.path.join(APP_DIR, "progetto.json")

# Tasto fisico -> (riga, colonna) nella matrice del firmware (rilevato con la mappa di test)
PHYS = [(0, 0), (0, 1), (0, 2), (0, 3),
        (1, 0), (1, 1), (1, 2), (1, 3),
        (2, 0), (2, 1), (2, 2), (2, 3),
        (3, 0), (3, 1), (3, 2), (3, 3),
        (0, 4), (1, 4), (2, 4),
        (0, 5), (1, 5), (2, 5),
        (3, 5)]
# Posizione nel disegno (riga, colonna, colonne occupate): blocco 4x4, a destra due colonne
# da 3 (17-19 e 20-22), sotto di esse, centrato, il tasto 23.
DRAW = [(r, c, 1) for r in range(4) for c in range(4)] + \
       [(r, 5, 1) for r in range(3)] + [(r, 6, 1) for r in range(3)] + [(3, 5, 2)]
LAYER_NAMES = ["Normale", "Con FN", "FN2", "FN3"]
SHOWN_LAYERS = 2          # nell'interfaccia: livello normale e livello con FN
FN_CODE = 254
NKEYS = len(PHYS)
CUSTOM_FIRST, QUICK_FIRST = 189, 201

HELP = """Comandi (uno per riga):
 scrivi Buongiorno!     scrive il testo
 tasti ctrl+c           una combinazione
 tasti ctrl+a ctrl+c    più combinazioni
 attendi 500            pausa (ms, passi da 100)
 tieni shift            tiene premuto
 rilascia shift         rilascia
 ripeti 3 … fine        ripete un blocco
 # commento

Tasti: ctrl shift alt altgr win invio esc tab
spazio backspace canc ins inizio fine pagsu
paggiu su giu sinistra destra f1…f24 stamp
num0…num9 volume_su volume_giu muto play
traccia_succ traccia_prec calcolatrice email
a…z 0…9 e caratteri (es. ctrl++)"""


def empty_key():
    return {"name": "", "type": "none", "key": "", "macro": ""}


def empty_project():
    return {"layout": "Italiano", "keys": [[empty_key() for _ in range(NKEYS)] for _ in range(4)]}


def project_from_raw(keymap, custom, quick, layout):
    """Dati letti dalla tastierina (o da un backup) -> progetto modificabile."""
    proj = empty_project()
    proj["layout"] = layout
    for L in range(4):
        for k, (r, c) in enumerate(PHYS):
            code = keymap[L][r * 8 + c]
            item = proj["keys"][L][k]
            if code in (0, 255):
                continue
            if CUSTOM_FIRST <= code < CUSTOM_FIRST + 12:
                ev = M.decode_custom(custom[code - CUSTOM_FIRST])
            elif QUICK_FIRST <= code < QUICK_FIRST + 12:
                ev = M.decode_quick(quick[code - QUICK_FIRST])
            else:
                item.update(type="key", key=K.name_of(code))
                continue
            item.update(type="macro", macro=M.decompile(ev, layout))
    return proj


class BuildError(Exception):
    pass


def build(proj):
    """Progetto -> (codici per [layer][tasto], 12 custom, 12 quick). Solleva BuildError."""
    layout = proj["layout"]
    codes = [[0] * NKEYS for _ in range(4)]
    errors = []
    macros = {}            # tuple(eventi) -> lista di (L, k)
    for L in range(4):
        for k in range(NKEYS):
            it = proj["keys"][L][k]
            where = "%s, tasto %d" % (LAYER_NAMES[L], k + 1)
            if it["type"] == "key":
                c = K.code_of(it["key"], allow_special=True)
                if c is None:
                    errors.append("%s: tasto '%s' sconosciuto" % (where, it["key"]))
                else:
                    codes[L][k] = c
            elif it["type"] == "macro":
                try:
                    ev = M.compile_macro(it["macro"], layout)
                except M.MacroError as e:
                    errors.append("%s: %s" % (where, e))
                    continue
                if not ev:
                    continue
                if len(ev) > M.CUSTOM_STEPS:
                    errors.append("%s: macro troppo lunga (%d passi, max %d)" % (where, len(ev), M.CUSTOM_STEPS))
                    continue
                macros.setdefault(tuple(tuple(e) for e in ev), []).append((L, k))
    if errors:
        raise BuildError("\n".join(errors))
    # Il tasto FN deve restare FN anche nel livello FN (altrimenti il livello si "perde").
    for k in range(NKEYS):
        if codes[0][k] == FN_CODE and codes[1][k] == 0:
            codes[1][k] = FN_CODE

    # Assegna gli slot: con pause o > 76 passi -> custom; le altre prima nelle quick.
    must_custom = [ev for ev in macros if M.has_delay(ev) or len(ev) > M.QUICK_STEPS]
    flexible = sorted((ev for ev in macros if ev not in must_custom), key=len)
    if len(must_custom) > 12 or len(macros) > 24:
        raise BuildError("Troppe macro diverse: %d (max 24, di cui al massimo 12 con pause o lunghe "
                         "più di 76 passi; ora sono %d)." % (len(macros), len(must_custom)))
    custom_list = list(must_custom)
    quick_list = []
    for ev in flexible:
        (quick_list if len(quick_list) < 12 else custom_list).append(ev)
    custom = [b"\x00" * 168] * 12
    quick = [b"\x00" * 76] * 12
    for i, ev in enumerate(custom_list):
        custom[i] = M.encode_custom([list(e) for e in ev])
        for L, k in macros[ev]:
            codes[L][k] = CUSTOM_FIRST + i
    for i, ev in enumerate(quick_list):
        quick[i] = M.encode_quick([list(e) for e in ev])
        for L, k in macros[ev]:
            codes[L][k] = QUICK_FIRST + i
    return codes, custom, quick, len(custom_list), len(quick_list)


class App:
    def __init__(self, root):
        self.root = root
        self.q = queue.Queue()
        self.busy = False
        self.layer = 0
        self.sel = 0
        self.loading = False
        self.buttons = []
        self.history = []
        self._last_edit_key, self._last_edit_time = None, 0
        root.title("Programmatore tastierina")
        root.minsize(900, 600)
        self.proj = self._load_project()
        self._build()
        self._set_layer(0, 0)
        root.after(100, self._poll)
        root.protocol("WM_DELETE_WINDOW", self._close)
        if not os.path.exists(PROJECT_PATH):
            root.after(300, lambda: self.read_device(ask=False))

    # ------------------------------------------------------------- interfaccia
    def _build(self):
        st = ttk.Style()
        if "clam" in st.theme_names():
            st.theme_use("clam")
        st.configure("Key.TButton", width=15, padding=3, wraplength=112, font=("Segoe UI", 8))
        st.configure("Sel.TButton", width=15, padding=3, wraplength=112, font=("Segoe UI", 8, "bold"),
                     background="#4a7bd0", foreground="white")
        st.map("Sel.TButton", background=[("active", "#3a66b5")])

        bar = ttk.Frame(self.root, padding=(8, 8, 8, 0))
        bar.pack(fill="x")
        self.read_btn = ttk.Button(bar, text="⟲ Leggi dalla tastierina", command=self.read_device)
        self.read_btn.pack(side="left")
        self.write_btn = ttk.Button(bar, text="⬇ Scrivi nella tastierina", command=self.write_device)
        self.write_btn.pack(side="left", padx=6)
        self.undo_btn = ttk.Button(bar, text="↶ Annulla", command=self.undo, state="disabled")
        self.undo_btn.pack(side="left", padx=(16, 0))
        ttk.Button(bar, text="Apri…", command=self.open_file).pack(side="left", padx=(16, 0))
        ttk.Button(bar, text="Salva con nome…", command=self.save_as).pack(side="left", padx=4)
        ttk.Label(bar, text="Disposizione del PC:").pack(side="left", padx=(20, 4))
        self.layout_var = tk.StringVar(value=self.proj["layout"])
        cb = ttk.Combobox(bar, textvariable=self.layout_var, values=list(K.LAYOUTS), state="readonly", width=14)
        cb.pack(side="left")
        cb.bind("<<ComboboxSelected>>", lambda e: self._layout_changed())

        main = ttk.Frame(self.root, padding=8)
        main.pack(fill="both", expand=True)

        left = ttk.Frame(main)
        left.pack(side="left", fill="y")
        lf = ttk.Frame(left)
        lf.pack(fill="x", pady=(0, 6))
        self.layer_var = tk.IntVar(value=0)
        self.layer_btns = []
        for i, txt in enumerate(["NORMALE", "CON FN"]):
            b = tk.Button(lf, text=txt, font=("Segoe UI", 14, "bold"), width=12, relief="raised", bd=2,
                          cursor="hand2", command=lambda i=i: self._set_layer(i))
            b.pack(side="left", padx=(0, 8), ipady=4)
            self.layer_btns.append(b)
        st.configure("FN.TLabelframe", background="#ffd59a")
        st.configure("FN.TLabelframe.Label", background="#ffd59a", font=("Segoe UI", 10, "bold"))
        st.configure("Norm.TLabelframe.Label", font=("Segoe UI", 10, "bold"))
        self.pad = pad = ttk.LabelFrame(left, text="Tastierina", padding=6, style="Norm.TLabelframe")
        pad.pack()
        for k, (r, c, span) in enumerate(DRAW):
            b = ttk.Button(pad, style="Key.TButton", command=lambda k=k: self._select(k))
            b.grid(row=r, column=c, columnspan=span, padx=2, pady=2, ipady=10,
                   sticky="ns" if span > 1 else "nsew")
            self.buttons.append(b)
        ttk.Frame(pad, width=14).grid(row=0, column=4)      # spazio tra blocco e colonne
        self.usage = tk.StringVar()
        ttk.Label(left, textvariable=self.usage, foreground="#555").pack(anchor="w", pady=(6, 0))
        ttk.Label(left, text="Ogni tasto mostra la funzione normale e, sotto, quella con FN.\n"
                             "FN = tenere premuto il tasto impostato come 'FN' (di solito il tasto 1).",
                  foreground="#777").pack(anchor="w", pady=(4, 0))

        right = ttk.Frame(main, padding=(12, 0, 0, 0))
        right.pack(side="left", fill="both", expand=True)
        self.title_var = tk.StringVar()
        ttk.Label(right, textvariable=self.title_var, font=("Segoe UI", 11, "bold")).pack(anchor="w")
        r1 = ttk.Frame(right)
        r1.pack(fill="x", pady=6)
        ttk.Label(r1, text="Etichetta:").pack(side="left")
        self.name_var = tk.StringVar()
        ttk.Entry(r1, textvariable=self.name_var, width=28).pack(side="left", padx=6)
        self.name_var.trace_add("write", lambda *a: self._changed())

        r2 = ttk.Frame(right)
        r2.pack(fill="x")
        ttk.Label(r2, text="Funzione:").pack(side="left")
        self.type_var = tk.StringVar(value="none")
        for val, txt in (("none", "Nessuna"), ("key", "Tasto singolo"), ("macro", "Macro")):
            ttk.Radiobutton(r2, text=txt, value=val, variable=self.type_var,
                            command=self._type_changed).pack(side="left", padx=4)

        self.key_frame = ttk.Frame(right)
        ttk.Label(self.key_frame, text="Tasto:").pack(side="left")
        self.key_var = tk.StringVar()
        keys = sorted(set(K.NAMES.values()), key=lambda n: (len(n) > 1, n)) + list(K.SPECIAL.values())
        self.key_cb = ttk.Combobox(self.key_frame, textvariable=self.key_var, values=keys, width=20)
        self.key_cb.pack(side="left", padx=6)
        self.key_var.trace_add("write", lambda *a: self._changed())

        self.macro_frame = ttk.Frame(right)
        body = ttk.Frame(self.macro_frame)
        body.pack(fill="both", expand=True)
        self.text = tk.Text(body, width=46, height=16, undo=True, wrap="none", font=("Consolas", 11))
        self.text.pack(side="left", fill="both", expand=True)
        self.text.bind("<<Modified>>", self._text_modified)
        ttk.Label(body, text=HELP, justify="left", foreground="#555",
                  font=("Consolas", 9)).pack(side="left", anchor="n", padx=(10, 0))
        self.check_var = tk.StringVar()
        self.check_lbl = ttk.Label(self.macro_frame, textvariable=self.check_var)
        self.check_lbl.pack(anchor="w", pady=4)

        logf = ttk.LabelFrame(self.root, text="Registro", padding=4)
        logf.pack(fill="x", padx=8, pady=(0, 8))
        self.log_box = tk.Text(logf, height=6, state="disabled", font=("Consolas", 9), bg="#f6f6f6")
        self.log_box.pack(fill="x")

    # ------------------------------------------------------------- modello
    def item(self, k=None):
        return self.proj["keys"][self.layer][self.sel if k is None else k]

    @staticmethod
    def _summary(it, width):
        if it["name"]:
            s = it["name"]
        elif it["type"] == "key":
            s = it["key"].upper() if len(it["key"]) == 1 else it["key"]
        elif it["type"] == "macro":
            parts = []
            for line in it["macro"].splitlines():
                w, _, arg = line.strip().partition(" ")
                if not w or w.startswith("#"):
                    continue
                if w.lower() in ("scrivi", "testo", "type"):
                    parts.append("«%s»" % line.lstrip()[len(w) + 1:])
                elif w.lower() in ("tasti", "tasto", "keys"):
                    parts.append(arg)
                elif w.lower() in ("attendi", "pausa", "wait"):
                    parts.append("⏱")
                else:
                    parts.append(line.strip())
            s = "⚙ " + (" ".join(parts) or "(vuota)")
        else:
            return "—"
        return s[:width] + "…" if len(s) > width else s

    def _label(self, k):
        base = self._summary(self.proj["keys"][0][k], 30)
        fn_item = self.proj["keys"][1][k]
        if self.proj["keys"][0][k]["type"] == "key" and self.proj["keys"][0][k]["key"].upper() == "FN":
            fn = "(tasto FN)"
        else:
            fn = self._summary(fn_item, 16)
        if self.layer == 1:
            return "%d  FN: %s\n(normale: %s)" % (k + 1, fn, self._summary(self.proj["keys"][0][k], 14))
        return "%d  %s\nFN: %s" % (k + 1, base, fn)

    def _paint(self):
        for k, b in enumerate(self.buttons):
            b.configure(text=self._label(k), style="Sel.TButton" if k == self.sel else "Key.TButton")
        try:
            _, _, _, nc, nq = build(self.proj)
            self.usage.set("Memoria macro: %d/12 custom · %d/12 quick" % (nc, nq))
        except BuildError:
            self.usage.set("Ci sono errori da correggere (vedi tasti)")

    def _select(self, k):
        self.sel = k
        it = self.item()
        self.loading = True
        self.title_var.set("Tasto %d — %s" % (k + 1, ["funzione normale", "funzione con FN premuto"][self.layer]))
        self.name_var.set(it["name"])
        self.type_var.set(it["type"])
        self.key_var.set(it["key"])
        self.text.delete("1.0", "end")
        self.text.insert("1.0", it["macro"])
        self.text.edit_reset()
        self.text.edit_modified(False)
        self.loading = False
        self._show_type()
        self._check()
        self._paint()

    def _show_type(self):
        self.key_frame.pack_forget()
        self.macro_frame.pack_forget()
        t = self.type_var.get()
        if t == "key":
            self.key_frame.pack(fill="x", pady=10)
        elif t == "macro":
            self.macro_frame.pack(fill="both", expand=True, pady=10)

    def _type_changed(self):
        self._show_type()
        self._changed()

    def _text_modified(self, _e):
        if self.text.edit_modified():
            self.text.edit_modified(False)
            self._changed()

    def _snapshot(self):
        """Salva lo stato per 'Annulla' (le modifiche ravvicinate allo stesso tasto contano come una)."""
        key = (self.layer, self.sel)
        now = time.time()
        if key != self._last_edit_key or now - self._last_edit_time > 2:
            self.history.append((json.dumps(self.proj), self.layer, self.sel))
            del self.history[:-200]
            self.undo_btn.configure(state="normal")
        self._last_edit_key, self._last_edit_time = key, now

    def undo(self):
        if not self.history:
            return
        state, layer, sel = self.history.pop()
        self.proj = json.loads(state)
        self._last_edit_key = None
        self.layout_var.set(self.proj["layout"])
        self._save_project()
        self._set_layer(layer, sel)
        self.undo_btn.configure(state="normal" if self.history else "disabled")
        self.log("Annullata l'ultima modifica (tasto %d, %s)." % (sel + 1, ["normale", "con FN"][min(layer, 1)]))

    def _set_layer(self, layer, sel=None):
        self.layer = layer
        self.layer_var.set(layer)
        for i, b in enumerate(self.layer_btns):
            on = i == layer
            color = ["#4a7bd0", "#e8890c"][i]
            b.configure(bg=color if on else "#e4e4e4", fg="white" if on else "#444",
                        activebackground=color, relief="sunken" if on else "raised")
        self.pad.configure(style="FN.TLabelframe" if layer else "Norm.TLabelframe",
                           text="Tastierina — funzioni CON FN premuto" if layer else "Tastierina — funzioni NORMALI")
        self._select(self.sel if sel is None else sel)

    def _changed(self):
        if self.loading:
            return
        self._snapshot()
        it = self.item()
        it["name"] = self.name_var.get()
        it["type"] = self.type_var.get()
        it["key"] = self.key_var.get().strip()
        it["macro"] = self.text.get("1.0", "end-1c")
        self._check()
        self._paint()
        self._save_project()

    def _check(self):
        it = self.item()
        if it["type"] == "macro":
            try:
                ev = M.compile_macro(it["macro"], self.proj["layout"])
                kind = "con pause → slot custom" if M.has_delay(ev) else ""
                ok = len(ev) <= M.CUSTOM_STEPS
                self.check_var.set("✔ %d passi su %d %s" % (len(ev), M.CUSTOM_STEPS, kind) if ok else
                                   "✘ troppo lunga: %d passi su %d" % (len(ev), M.CUSTOM_STEPS))
                self.check_lbl.configure(foreground="#2a7a2a" if ok else "#b00020")
            except M.MacroError as e:
                self.check_var.set("✘ " + str(e))
                self.check_lbl.configure(foreground="#b00020")


    def _layout_changed(self):
        self.proj["layout"] = self.layout_var.get()
        self._save_project()
        self._select(self.sel)

    # ------------------------------------------------------------- file
    def _load_project(self):
        if os.path.exists(PROJECT_PATH):
            try:
                with open(PROJECT_PATH, encoding="utf-8") as f:
                    return self._normalize(json.load(f))
            except Exception as e:
                messagebox.showwarning("Programmatore", "progetto.json non leggibile:\n%s" % e)
        return empty_project()

    @staticmethod
    def _normalize(p):
        proj = empty_project()
        proj["layout"] = p.get("layout", "Italiano") if p.get("layout") in K.LAYOUTS else "Italiano"
        for L, layer in enumerate(p.get("keys", [])[:4]):
            for k, it in enumerate(layer[:NKEYS]):
                proj["keys"][L][k].update({x: str(it.get(x, "")) for x in ("name", "type", "key", "macro")})
                if proj["keys"][L][k]["type"] not in ("none", "key", "macro"):
                    proj["keys"][L][k]["type"] = "none"
        return proj

    def _save_project(self, path=PROJECT_PATH):
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.proj, f, ensure_ascii=False, indent=1)
        os.replace(tmp, path)

    def open_file(self):
        path = filedialog.askopenfilename(initialdir=APP_DIR, title="Apri progetto o backup",
                                          filetypes=[("JSON", "*.json")])
        if not path:
            return
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            if "custom_macros" in data:   # backup grezzo
                new = project_from_raw([bytes.fromhex(x) for x in data["keymap"]],
                                       [bytes.fromhex(x) for x in data["custom_macros"]],
                                       [bytes.fromhex(x) for x in data["quick_macros"]],
                                       self.proj["layout"])
            else:
                new = self._normalize(data)
        except Exception as e:
            messagebox.showerror("Programmatore", "File non valido:\n%s" % e)
            return
        self._replace_project(new)
        self.log("Aperto %s (non ancora scritto nella tastierina)." % os.path.basename(path))

    def _replace_project(self, new):
        self.history.append((json.dumps(self.proj), self.layer, self.sel))
        self.undo_btn.configure(state="normal")
        self._last_edit_key = None
        self.proj = new
        self.layout_var.set(new["layout"])
        self._save_project()
        self._select(self.sel)

    def save_as(self):
        path = filedialog.asksaveasfilename(initialdir=APP_DIR, defaultextension=".json",
                                            filetypes=[("JSON", "*.json")])
        if path:
            self._save_project(path)
            self.log("Salvato %s" % path)

    # ------------------------------------------------------------- dispositivo
    def log(self, msg):
        self.log_box.configure(state="normal")
        self.log_box.insert("end", time.strftime("%H:%M:%S  ") + msg + "\n")
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    def _set_busy(self, busy):
        self.busy = busy
        state = "disabled" if busy else "normal"
        self.read_btn.configure(state=state)
        self.write_btn.configure(state=state)

    def _worker(self, fn):
        def run():
            try:
                fn()
            except Exception as e:
                self.q.put(("error", str(e)))
            finally:
                self.q.put(("done", None))
        self._set_busy(True)
        threading.Thread(target=run, daemon=True).start()

    def _backup(self, kb):
        data = {"keymap": [l.hex() for l in kb.keymap()],
                "dual_action": kb.dual_action().hex(),
                "custom_macros": [kb.custom_macro(i).hex() for i in range(12)],
                "quick_macros": [kb.quick_macro(i).hex() for i in range(12)],
                "info": kb.info().hex()}
        name = os.path.join(APP_DIR, time.strftime("backup_%Y%m%d_%H%M%S.json"))
        with open(name, "w") as f:
            json.dump(data, f, indent=1)
        return data, name

    def read_device(self, ask=True):
        if self.busy:
            return
        if ask and not messagebox.askyesno(
                "Leggi dalla tastierina",
                "Il progetto attuale verrà sostituito da quello che c'è nella tastierina.\n"
                "(Si può tornare indietro con ↶ Annulla.)\n\nContinuare?"):
            return
        layout = self.proj["layout"]

        def job():
            self.q.put(("log", "Lettura dalla tastierina…"))
            with ps2avr.Keyboard() as kb:
                info = kb.info()
                raw = (kb.keymap(), [kb.custom_macro(i) for i in range(12)],
                       [kb.quick_macro(i) for i in range(12)])
            self.q.put(("project", project_from_raw(*raw, layout)))
            self.q.put(("log", "Letta (firmware %s)." % ps2avr.version_of(info)))
        self._worker(job)

    def write_device(self):
        if self.busy:
            return
        try:
            codes, custom, quick, nc, nq = build(self.proj)
        except BuildError as e:
            messagebox.showerror("Da correggere prima di scrivere", str(e))
            return
        if not messagebox.askyesno("Scrivi nella tastierina",
                                   "Scrivere la configurazione nella tastierina?\n\n"
                                   "Macro: %d custom + %d quick.\n"
                                   "La tastierina si riavvierà per qualche secondo: non scollegarla." % (nc, nq)):
            return

        def job():
            with ps2avr.Keyboard() as kb:
                if ps2avr.version_of(kb.info()) != "1.5.0":
                    raise ps2avr.DeviceError("firmware diverso da 1.5.0: scrittura annullata per sicurezza")
                cur, name = self._backup(kb)
                self.q.put(("log", "Backup salvato: %s" % os.path.basename(name)))
                layers = [bytearray(bytes.fromhex(l)) for l in cur["keymap"]]
                for L in range(4):
                    for k, (r, c) in enumerate(PHYS):
                        layers[L][r * 8 + c] = codes[L][k]
                layers = [bytes(l) for l in layers]
                if [bytes.fromhex(x) for x in cur["quick_macros"]] != quick:
                    self.q.put(("log", "Scrittura quick macro…"))
                    kb.write_quick_macros(quick)
                    self.q.put(("log", "Quick macro scritte e verificate."))
            need_flash = ([bytes.fromhex(x) for x in cur["keymap"]] != layers or
                          [bytes.fromhex(x) for x in cur["custom_macros"]] != custom)
            if need_flash:
                ps2avr.write_config(layers=layers, custom_macros=custom,
                                    log=lambda m: self.q.put(("log", m.strip())))
            self.q.put(("log", "✔ Tastierina programmata."))
            self.q.put(("info", "Fatto! La tastierina è programmata e funziona su qualsiasi computer."))
        self._worker(job)

    def _poll(self):
        try:
            while True:
                kind, val = self.q.get_nowait()
                if kind == "log":
                    self.log(val)
                elif kind == "error":
                    self.log("ERRORE: " + val)
                    messagebox.showerror("Errore", val)
                elif kind == "info":
                    messagebox.showinfo("Programmatore", val)
                elif kind == "project":
                    self._replace_project(val)
                elif kind == "done":
                    self._set_busy(False)
        except queue.Empty:
            pass
        self.root.after(100, self._poll)

    def _close(self):
        if self.busy and not messagebox.askyesno("Programmatore",
                                                 "Scrittura in corso: chiudere comunque? (sconsigliato)"):
            return
        self.root.destroy()


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
