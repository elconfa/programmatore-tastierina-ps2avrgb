"""
Accesso a basso livello alle tastiere ps2avrGB (winkeyless.kr / Bootmapper).
VID 0x20A0 PID 0x422D in modalita' normale, 0x16C0:0x05DF (HIDBoot) in bootloader.

Protocollo (da showjean/ps2avrU vusb.c e 66v/Bootmapper-Rust):
  - GET_FEATURE report 1: la LUNGHEZZA del buffer e' il comando.
      100 info, 121..124 keymap layer 1..4, 150 dual action,
      168..179 custom macro 1..12 (flash), 180..191 quick macro 1..12 (EEPROM, 48 B),
      192..203 quick macro extra (28 B).  101 = TOGGLE bootmapper: MAI usarlo per leggere.
  - SET_FEATURE report 1 (esattamente 8 byte): opzioni / [1,0,0xFF,...] = entra nel bootloader.
  - Bootloader: GET report 1 (132) = info, SET report 2 (132) = scrive pagina 128 B,
    SET report 1 (7 byte) = esci.
"""

import ctypes
import ctypes.wintypes as wt
import sys
import time

VID, PID = 0x20A0, 0x422D
BOOT_VID, BOOT_PID = 0x16C0, 0x05DF

ROWS, COLS, LAYERS = 15, 8, 4
LAYER_SIZE = ROWS * COLS                       # 120
KEYMAP_ADDR = 0x6600                           # 4 x 120 = 480 B -> pagine 0x6600..0x67FF
CUSTOM_MACRO_ADDR = 0x6800                     # 12 x 168
CUSTOM_MACRO_SIZE = 168
DUAL_ADDR = 0x6580
BOOTLOADER_ADDR = 0x7000
PAGE = 128

LEN_INFO = 100
LEN_TOGGLE_BOOTMAPPER = 101                    # pericoloso come "lettura"
LEN_KEYMAP1 = 121
LEN_DUAL = 150
LEN_MACRO1 = 168
LEN_QMACRO1 = 180
LEN_QMACRO_EXTRA1 = 192

if not sys.platform.startswith("win"):
    raise ImportError("ps2avr.py: per ora solo Windows (hid.dll)")

hid = ctypes.WinDLL("hid.dll")
setupapi = ctypes.WinDLL("setupapi.dll")
kernel32 = ctypes.WinDLL("kernel32.dll", use_last_error=True)


class GUID(ctypes.Structure):
    _fields_ = [("d1", wt.DWORD), ("d2", wt.WORD), ("d3", wt.WORD), ("d4", ctypes.c_ubyte * 8)]


class SP_DEVICE_INTERFACE_DATA(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("guid", GUID), ("flags", wt.DWORD), ("reserved", ctypes.c_void_p)]


class HIDD_ATTRIBUTES(ctypes.Structure):
    _fields_ = [("Size", wt.ULONG), ("VendorID", wt.USHORT), ("ProductID", wt.USHORT), ("Version", wt.USHORT)]


class HIDP_CAPS(ctypes.Structure):
    _fields_ = [("Usage", wt.USHORT), ("UsagePage", wt.USHORT), ("InputReportByteLength", wt.USHORT),
                ("OutputReportByteLength", wt.USHORT), ("FeatureReportByteLength", wt.USHORT),
                ("Reserved", wt.USHORT * 17), ("rest", wt.USHORT * 10)]


setupapi.SetupDiGetClassDevsW.restype = ctypes.c_void_p
setupapi.SetupDiGetClassDevsW.argtypes = [ctypes.POINTER(GUID), wt.LPCWSTR, wt.HWND, wt.DWORD]
setupapi.SetupDiEnumDeviceInterfaces.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(GUID),
                                                 wt.DWORD, ctypes.POINTER(SP_DEVICE_INTERFACE_DATA)]
setupapi.SetupDiGetDeviceInterfaceDetailW.argtypes = [ctypes.c_void_p, ctypes.POINTER(SP_DEVICE_INTERFACE_DATA),
                                                      ctypes.c_void_p, wt.DWORD, ctypes.POINTER(wt.DWORD),
                                                      ctypes.c_void_p]
setupapi.SetupDiDestroyDeviceInfoList.argtypes = [ctypes.c_void_p]
kernel32.CreateFileW.restype = wt.HANDLE
kernel32.CreateFileW.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD, ctypes.c_void_p, wt.DWORD, wt.DWORD, wt.HANDLE]
kernel32.CloseHandle.argtypes = [wt.HANDLE]
hid.HidD_GetFeature.argtypes = [wt.HANDLE, ctypes.c_void_p, wt.ULONG]
hid.HidD_SetFeature.argtypes = [wt.HANDLE, ctypes.c_void_p, wt.ULONG]
hid.HidD_GetAttributes.argtypes = [wt.HANDLE, ctypes.POINTER(HIDD_ATTRIBUTES)]
hid.HidD_GetPreparsedData.argtypes = [wt.HANDLE, ctypes.POINTER(ctypes.c_void_p)]
hid.HidD_FreePreparsedData.argtypes = [ctypes.c_void_p]
hid.HidP_GetCaps.argtypes = [ctypes.c_void_p, ctypes.POINTER(HIDP_CAPS)]

INVALID_HANDLE = wt.HANDLE(-1).value


class DeviceError(Exception):
    pass


def _hid_paths():
    guid = GUID()
    hid.HidD_GetHidGuid(ctypes.byref(guid))
    info = setupapi.SetupDiGetClassDevsW(ctypes.byref(guid), None, None, 0x12)  # PRESENT|DEVICEINTERFACE
    paths = []
    try:
        i = 0
        while True:
            ifd = SP_DEVICE_INTERFACE_DATA()
            ifd.cbSize = ctypes.sizeof(ifd)
            if not setupapi.SetupDiEnumDeviceInterfaces(info, None, ctypes.byref(guid), i, ctypes.byref(ifd)):
                break
            i += 1
            need = wt.DWORD()
            setupapi.SetupDiGetDeviceInterfaceDetailW(info, ctypes.byref(ifd), None, 0, ctypes.byref(need), None)
            buf = ctypes.create_string_buffer(need.value)
            ctypes.cast(buf, ctypes.POINTER(wt.DWORD))[0] = 8 if ctypes.sizeof(ctypes.c_void_p) == 8 else 6
            if setupapi.SetupDiGetDeviceInterfaceDetailW(info, ctypes.byref(ifd), buf, need, None, None):
                paths.append(ctypes.wstring_at(ctypes.addressof(buf) + 4))
    finally:
        setupapi.SetupDiDestroyDeviceInfoList(info)
    return paths


def _describe(path):
    h = kernel32.CreateFileW(path, 0, 3, None, 3, 0, None)
    if h == INVALID_HANDLE or h is None:
        return None
    try:
        attr = HIDD_ATTRIBUTES()
        attr.Size = ctypes.sizeof(attr)
        if not hid.HidD_GetAttributes(h, ctypes.byref(attr)):
            return None
        pp = ctypes.c_void_p()
        caps = HIDP_CAPS()
        if hid.HidD_GetPreparsedData(h, ctypes.byref(pp)):
            hid.HidP_GetCaps(pp, ctypes.byref(caps))
            hid.HidD_FreePreparsedData(pp)
        return attr.VendorID, attr.ProductID, caps.UsagePage, caps.FeatureReportByteLength
    finally:
        kernel32.CloseHandle(h)


def find(vid, pid, usage_page=None):
    for p in _hid_paths():
        d = _describe(p)
        if d and d[0] == vid and d[1] == pid and (usage_page is None or d[2] == usage_page):
            if d[3] > 0:
                return p
    return None


class Hid:
    def __init__(self, path):
        self.h = kernel32.CreateFileW(path, 0xC0000000, 3, None, 3, 0, None)  # GENERIC_READ|WRITE
        if self.h == INVALID_HANDLE or self.h is None:
            raise DeviceError("impossibile aprire il dispositivo (errore %d)" % ctypes.get_last_error())

    def close(self):
        if self.h:
            kernel32.CloseHandle(self.h)
            self.h = None

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()

    def get(self, report_id, length):
        buf = (ctypes.c_ubyte * length)()
        buf[0] = report_id
        if not hid.HidD_GetFeature(self.h, buf, length):
            raise DeviceError("lettura fallita (len %d, errore %d)" % (length, ctypes.get_last_error()))
        return bytes(buf)

    def set(self, data):
        buf = (ctypes.c_ubyte * len(data)).from_buffer_copy(bytes(data))
        if not hid.HidD_SetFeature(self.h, buf, len(data)):
            raise DeviceError("scrittura fallita (len %d, errore %d)" % (len(data), ctypes.get_last_error()))


# --------------------------------------------------------------------------
# Modalita' normale (firmware)
# --------------------------------------------------------------------------

class Keyboard(Hid):
    def __init__(self):
        p = find(VID, PID, 0xFF00)
        if not p:
            raise DeviceError("tastierina ps2avrGB non trovata")
        super().__init__(p)

    def _read(self, length):
        if length == LEN_TOGGLE_BOOTMAPPER:
            raise DeviceError("101 non e' una lettura")
        return self.get(1, length)

    def info(self):
        return self._read(LEN_INFO)[:53]

    def keymap_layer(self, layer):            # layer 0..3
        return self._read(LEN_KEYMAP1 + layer)[:LAYER_SIZE]

    def keymap(self):
        return [self.keymap_layer(i) for i in range(LAYERS)]

    def dual_action(self):
        return self._read(LEN_DUAL)[:128]

    def custom_macro(self, n):                # n 0..11
        return self._read(LEN_MACRO1 + n)[:CUSTOM_MACRO_SIZE]

    def quick_macro(self, n):                 # n 0..11 -> 76 byte
        return self._read(LEN_QMACRO1 + n)[:48] + self._read(LEN_QMACRO_EXTRA1 + n)[:28]

    def write_quick_macros(self, slots):
        """slots: 12 blocchi da 76 byte. Scrive in EEPROM (48 B base + 28 B extra per slot) come
        Bootmapper-Rust: ogni SET da 132 byte e' preceduto dal GET 'pronto' (report 2), il firmware
        limita le scritture alle due aree macro. Poi rilegge e verifica."""
        slots = [bytes(s).ljust(76, b"\x00")[:76] for s in slots]
        assert len(slots) == 12
        base = b"".join(s[:48] for s in slots)
        extra = b"".join(s[48:] for s in slots)
        for first_len, size, image in ((LEN_QMACRO1, 48, base), (LEN_QMACRO_EXTRA1, 28, extra)):
            per_write = 130 // size
            for first in range(0, 12, per_write):
                start = first * size
                chunk = image[start:start + 130]
                report = bytes([0x02, 0x00]) + chunk + b"\x00" * (130 - len(chunk))
                try:
                    self.get(2, first_len + first)          # "pronto": nessun dato di ritorno
                except DeviceError:
                    pass
                self.set(report)
                time.sleep(0.05)
        bad = [i + 1 for i in range(12) if self.quick_macro(i) != slots[i]]
        if bad:
            raise DeviceError("verifica quick macro fallita: slot %s" % bad)

    def enter_bootloader(self):
        # Esattamente 8 byte: [report 1, option BOOTLOADER(0), 0xFF = entra e resta]
        self.set(bytes([0x01, 0x00, 0xFF, 0, 0, 0, 0, 0]))


def version_of(info):
    return "%d.%d.%d" % (info[44], info[45], info[46])


# --------------------------------------------------------------------------
# Bootloader (scrittura flash: keymap e custom macro)
# --------------------------------------------------------------------------

class Bootloader(Hid):
    def __init__(self, path):
        super().__init__(path)

    @staticmethod
    def wait(timeout=30):
        t0 = time.time()
        while time.time() - t0 < timeout:
            p = find(BOOT_VID, BOOT_PID)
            if p:
                time.sleep(0.5)
                return Bootloader(p)
            time.sleep(0.5)
        raise DeviceError("la tastierina non e' entrata nel bootloader")

    def info(self):
        r = self.get(1, 132)
        page = r[1] | r[2] << 8
        flash = int.from_bytes(r[3:7], "little")
        return page, flash

    def write_pages(self, pages, progress=None):
        """pages: lista di (indirizzo, 128 byte)."""
        page, flash = self.info()
        if page != PAGE or flash != 32768:
            raise DeviceError("bootloader inatteso (pagina %d, flash %d): annullato" % (page, flash))
        for addr, data in pages:
            if addr % PAGE or addr < DUAL_ADDR or addr + PAGE > BOOTLOADER_ADDR or len(data) != PAGE:
                raise DeviceError("pagina 0x%04X fuori dall'area consentita: annullato" % addr)
        for i, (addr, data) in enumerate(pages):
            self.set(bytes([0x02, addr & 0xFF, (addr >> 8) & 0xFF, 0]) + bytes(data))
            if progress:
                progress(i + 1, len(pages))
        last_addr, last = pages[-1]
        self.set(bytes([0x01, last_addr & 0xFF, (last_addr >> 8) & 0xFF, 0, last[0], last[1], last[2]]))

    def leave(self):
        self.set(bytes([0x01, 0x01, 0, 0, 0, 0, 0]))


# --------------------------------------------------------------------------
# Procedure complete
# --------------------------------------------------------------------------

def wait_keyboard(timeout=60):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if find(VID, PID, 0xFF00):
            time.sleep(1.0)
            return Keyboard()
        time.sleep(0.5)
    raise DeviceError("la tastierina non e' tornata in modalita' normale")


def keymap_pages(layers):
    blob = b"".join(bytes(l) for l in layers)
    assert len(blob) == LAYERS * LAYER_SIZE
    blob += b"\xff" * (4 * PAGE - len(blob))
    return [(KEYMAP_ADDR + i * PAGE, blob[i * PAGE:(i + 1) * PAGE]) for i in range(4)]


def custom_macro_pages(macros):
    """macros: 12 blocchi da 168 byte -> 16 pagine da 0x6800 a 0x6FFF (resto 0xFF)."""
    blob = b"".join(bytes(m).ljust(CUSTOM_MACRO_SIZE, b"\x00")[:CUSTOM_MACRO_SIZE] for m in macros)
    assert len(blob) == 12 * CUSTOM_MACRO_SIZE
    blob += b"\xff" * (16 * PAGE - len(blob))
    return [(CUSTOM_MACRO_ADDR + i * PAGE, blob[i * PAGE:(i + 1) * PAGE]) for i in range(16)]


def flash(pages, log=print):
    """Entra nel bootloader, scrive le pagine e torna al firmware. Ritorna la Keyboard riaperta."""
    with Keyboard() as kb:
        log("Riavvio della tastierina in modalita' programmazione...")
        try:
            kb.enter_bootloader()
        except DeviceError:
            pass  # il dispositivo si stacca subito: normale
    boot = Bootloader.wait(30)
    try:
        log("Scrittura di %d pagine..." % len(pages))
        boot.write_pages(pages, lambda i, n: log("  pagina %d/%d" % (i, n)))
    finally:
        boot.close()
    log("Attendo il riavvio...")
    return wait_keyboard(60)


def write_config(layers=None, custom_macros=None, log=print):
    """Scrive keymap e/o custom macro, poi verifica rileggendo."""
    pages = []
    if layers is not None:
        pages += keymap_pages(layers)
    if custom_macros is not None:
        pages += custom_macro_pages(custom_macros)
    kb = flash(pages, log)
    with kb:
        errors = []
        if layers is not None and kb.keymap() != [bytes(l) for l in layers]:
            errors.append("mappa tasti")
        if custom_macros is not None:
            for i, m in enumerate(custom_macros):
                want = bytes(m).ljust(CUSTOM_MACRO_SIZE, b"\x00")[:CUSTOM_MACRO_SIZE]
                if kb.custom_macro(i) != want:
                    errors.append("macro %d" % (i + 1))
    if errors:
        raise DeviceError("verifica fallita: " + ", ".join(errors))
    log("Scritto e verificato.")
