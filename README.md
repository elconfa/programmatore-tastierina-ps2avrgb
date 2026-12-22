# Programmatore tastierina · ps2avrGB macro pad programmer

**Programma macro e tasti dentro le tastierine programmabili con firmware ps2avrGB / ps2avrU.**
Dopo la programmazione la tastierina funziona da sola su **qualsiasi PC Windows, Mac o Linux**,
senza installare niente: le macro sono salvate nel dispositivo.

> 🇬🇧 *English summary:* a small, dependency-free Windows GUI to program keys, FN layers and
> macros **into the memory** of ps2avrGB / ps2avrU based macro pads and keyboards
> (USB `20A0:422D`, firmware 1.5.0). Once programmed, the pad works on any computer
> with no software. Pure Python standard library (tkinter + ctypes/HID), also available as a
> single portable `.exe` that runs without admin rights. The UI is in Italian.

---

## Cosa fa

- 🖱️ **Disegno della tastierina**: clicchi un tasto e scegli cosa deve fare.
- ⌨️ **Tasto singolo**: lettere, F1–F24, tasti multimediali (volume, play…), FN, controllo luci.
- 📝 **Macro** scritte in parole semplici: `scrivi`, `tasti`, `attendi`, `ripeti`.
- 🔀 **Due livelli**: pulsanti grandi **NORMALE** e **CON FN** (tenendo premuto il tasto FN
  ogni tasto fa un'altra cosa).
- 💾 **Sicuro**: prima di ogni scrittura salva un backup, poi rilegge il dispositivo e verifica.
- ↶ **Annulla**, salvataggio automatico del progetto, apertura dei backup.
- 📦 **Eseguibile portatile**: un solo `.exe`, nessuna installazione, nessun permesso di amministratore.

## Tastiere compatibili

Tastierine e tastiere con firmware **ps2avrGB** (winkeyless.kr / ps2avrU di showjean),
molto diffuse nei macro pad economici a 12–23 tasti con chip ATmega32A.

| | |
|---|---|
| USB (normale) | `VID 0x20A0` · `PID 0x422D` |
| USB (bootloader) | `VID 0x16C0` · `PID 0x05DF` (bootloadHID) |
| Firmware | versione **1.5.0** (il programma controlla e rifiuta di scrivere su altre versioni) |

Il disegno è fatto per il modello a **23 tasti**:

```
┌───┬───┬───┬───┐   ┌───┬───┐
│ 1 │ 2 │ 3 │ 4 │   │17 │20 │
├───┼───┼───┼───┤   ├───┼───┤
│ 5 │ 6 │ 7 │ 8 │   │18 │21 │
├───┼───┼───┼───┤   ├───┼───┤
│ 9 │10 │11 │12 │   │19 │22 │
├───┼───┼───┼───┤   └─┬─┴─┬─┘
│13 │14 │15 │16 │     │23 │
└───┴───┴───┴───┘     └───┘
```

Altri modelli con lo stesso firmware dovrebbero funzionare cambiando la tabella `PHYS`
(tasto → riga/colonna della matrice) in `programmatore.py`; `test_map.py` aiuta a scoprirla
(vedi [Adattarlo a un'altra tastierina](#adattarlo-a-unaltra-tastierina)).

## Avvio rapido

### Con l'eseguibile (consigliato)
1. **[⬇️ Scarica Programmatore.tastierina.exe](https://github.com/elconfa/programmatore-tastierina-ps2avrgb/releases/latest/download/Programmatore.tastierina.exe)**
   (ultima versione, dalla pagina [Releases](https://github.com/elconfa/programmatore-tastierina-ps2avrgb/releases)),
   oppure crealo tu (vedi [Creare l'eseguibile](#creare-leseguibile)).
2. Collega la tastierina e fai doppio clic sull'exe. Non servono Python né driver.
3. Se compare *"Windows ha protetto il PC"*: **Ulteriori informazioni → Esegui comunque**.

### Con Python
Serve Python 3.8 o successivo per Windows (con tkinter, già incluso). Nessuna libreria esterna.

```bat
python programmatore.py
```

## Come si usa

1. Al primo avvio il programma **legge la tastierina** e mostra cosa fa ogni tasto.
2. Scegli il livello: **NORMALE** oppure **CON FN**.
3. Clicca un tasto nel disegno e scegli:
   - **Tasto singolo**, per esempio `f13`, `volume_su`, `muto`, `FN`;
   - **Macro**, e scrivi i comandi (vedi sotto).
4. Premi **Scrivi nella tastierina**. Il programma salva un backup, scrive, rilegge e verifica.
5. Stacca la tastierina e usala dove vuoi.

Il progetto si salva da solo in `progetto.json` (accanto all'exe; se la cartella non è
scrivibile, in `%APPDATA%\ProgrammatoreTastierina`).
**Leggi dalla tastierina** carica quello che c'è nel dispositivo;
**Apri…** carica un progetto o un `backup_*.json` da riscrivere.

## Il linguaggio delle macro

Un comando per riga:

| Comando | Cosa fa | Esempio |
|---|---|---|
| `scrivi <testo>` | scrive il testo | `scrivi Buongiorno!` |
| `tasti <combinazioni>` | preme tasti o combinazioni, separati da spazi | `tasti ctrl+c alt+tab ctrl+v invio` |
| `attendi <ms>` | pausa (multipli di 100 ms) | `attendi 500` |
| `tieni <tasto>` / `rilascia <tasto>` | tiene premuto / rilascia | `tieni shift` |
| `ripeti <n>` … `fine` | ripete un blocco | vedi sotto |

```text
tasti ctrl+a ctrl+c
attendi 500
tasti alt+tab ctrl+v invio
ripeti 3
  tasti giu
fine
```

**Nomi dei tasti** (italiano): `invio`, `spazio`, `tab`, `esc`, `canc`, `backspace`,
`su`, `giu`, `sinistra`, `destra`, `inizio`, `pagsu`, `paggiu`, `ins`, `stamp`, `f1`…`f24`,
`num0`…`num9`, `ctrl`, `shift`, `alt`, `altgr`, `win` (= Cmd su Mac),
`volume_su`, `volume_giu`, `muto`, `play`… L'elenco completo è in `keycodes.py`
e nel menu *Tasto singolo*. Si può usare anche un codice diretto, per esempio `k45`.

### Passi: quanto può essere lunga una macro
La tastierina non memorizza lettere ma **pressioni e rilasci** di tasti: ognuno è un *passo*.
Una lettera minuscola = 2 passi, una maiuscola o un simbolo con Shift ≈ 4.

| Tipo di spazio | Quanti | Passi | Pause |
|---|---|---|---|
| macro *custom* (flash) | 12 | 84 | sì |
| macro *quick* (EEPROM) | 12 | 76 | no |

Quindi al massimo **24 macro diverse** di circa 40 caratteri ciascuna. Il programma sceglie da
solo dove metterle, e le macro uguali su tasti diversi occupano un solo spazio.
Le pause vanno da 100 ms a 12,7 s tra due tasti.

### Disposizione della tastiera del computer
La tastierina invia *tasti*, non caratteri: è il computer che li trasforma in lettere secondo la
sua lingua. In alto scegli **Italiano** o **US** come il computer su cui userai la tastierina.
Su Mac la tastiera italiana è un po' diversa (per esempio `@`) e le scorciatoie usano `win`
(= Cmd) al posto di `ctrl`.

## Luci
Su molti di questi macro pad la retroilluminazione è **a colore fisso** anche se il firmware
prevede l'RGB. Si possono assegnare a un tasto `led_on_off`, `led_modo`, `led_piu`, `led_meno`
(per esempio nel livello CON FN). Tenere premuto FN **non** cambia il colore: è un limite del firmware.

## Sicurezza
- Prima di ogni scrittura viene creato un `backup_AAAAMMGG_HHMMSS.json`: con **Apri…** lo puoi
  riscrivere in qualsiasi momento. **Al primo uso conserva il backup della configurazione originale.**
- La mappa dei tasti e le macro custom si scrivono nella flash passando dal bootloader della
  tastierina; il programma scrive solo nell'area della configurazione (`0x6580`–`0x7000`),
  mai sul firmware, e alla fine rilegge e confronta.
- Se la scrittura si interrompe (cavo staccato), ricollega e scrivi di nuovo.

## Struttura del progetto

| File | Contenuto |
|---|---|
| `programmatore.py` | interfaccia grafica (tkinter) |
| `ps2avr.py` | comunicazione USB HID con la tastierina e con il bootloader |
| `macros.py` | linguaggio delle macro: compilazione e decompilazione |
| `keycodes.py` | codici dei tasti e disposizioni Italiano / US |
| `backup.py` | salva tutta la configurazione in un file JSON, in sola lettura |
| `test_map.py` | scrive una mappa di prova per scoprire la posizione dei tasti |
| `Programmatore tastierina.bat` | avvio con Python senza finestra di console |

## Creare l'eseguibile

```bat
python -m pip install pyinstaller
python -m PyInstaller --noconfirm --onefile --windowed --name "Programmatore tastierina" --distpath eseguibile programmatore.py
```

Il file viene creato in `eseguibile\`.

## Adattarlo a un'altra tastierina
1. Fai un backup: `python backup.py`.
2. Esegui `python test_map.py`: ogni tasto scriverà un carattere diverso (a–z, 1–0, F13–F24).
3. Premi i tasti in ordine in un editor di testo: dai caratteri ricavi riga e colonna di ogni tasto.
4. Aggiorna `PHYS` (posizioni nella matrice) e `DRAW` (disegno) in `programmatore.py`.
5. Riscrivi la tua configurazione dal programma o dal backup.

## Note tecniche sul protocollo
Per chi vuole studiarlo o portarlo su altri sistemi (dettagli in `ps2avr.py`):
- Le letture sono *GET_FEATURE* sul report 1, dove **la lunghezza della richiesta è il comando**
  (100 = info, 121–124 = livelli della mappa, 168–179 = macro custom, 180–191 / 192–203 = macro quick).
- Le opzioni si scrivono con *SET_FEATURE* di esattamente 8 byte `[0x01, indice, valore, 0…]`.
  ⚠️ La lunghezza 101 attiva il "bootmapper" e un pacchetto sbagliato può portare in bootloader.
- Le macro quick si scrivono a pezzi da 132 byte; la mappa e le macro custom sono pagine flash da
  128 byte scritte tramite bootloadHID.

## Limiti
- La programmazione funziona **solo da Windows** (la tastierina programmata funziona ovunque).
- Testato con firmware 1.5.0, variante 15 righe × 8 colonne.
- Progetto non ufficiale, senza legami con i produttori del firmware o delle tastiere.
  Usalo a tuo rischio.

## Licenza
[MIT](LICENSE)
