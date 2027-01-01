"""Percorsi, impostazioni, segreti e piccole utilità di sistema (Windows, Mac e Linux)."""
import json
import os
import sys

from tkdesk import APP_TITLE, VERSION
from tkdesk import tk_linux  # libreria comune dei software TK (su Windows e Mac non fa niente)
from tkdesk.store import da_store

APP_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IS_MAC = sys.platform == "darwin"
IS_WIN = sys.platform == "win32"
IS_LINUX = sys.platform.startswith("linux")
LINUX_DESKTOP_ID = "tk-desk"   # nome del file .desktop = app_id della finestra su Wayland (icona nella barra)


def mac_bundle_path():
    """Percorso di «tk-desk.app» se il programma gira dal bundle macOS."""
    exe = os.path.abspath(sys.executable)
    marker = ".app/Contents/MacOS/"
    i = exe.find(marker)
    return exe[:i + 4] if i >= 0 else None


def is_installed():
    """True se gira dal pacchetto portatile (Windows: cartella «app» con il Python incluso; Mac: bundle .app;
    Linux: pacchetto .deb in /usr/lib/tk-desk, o il vecchio file AppImage)."""
    if IS_MAC:
        return bool(getattr(sys, "frozen", False) and mac_bundle_path())
    if IS_LINUX:
        return bool(tk_linux.appimage_path())
    bundled = os.path.join(APP_ROOT, "python")
    return os.path.isfile(os.path.join(bundled, "pythonw.exe")) and \
        os.path.normcase(os.path.abspath(sys.base_prefix)) == os.path.normcase(bundled)


def _writable_dir(path):
    try:
        os.makedirs(path, exist_ok=True)
        probe = os.path.join(path, ".prova")
        open(probe, "w").close()
        os.remove(probe)
        return True
    except OSError:
        return False


def data_dir():
    """Impostazioni e rubrica. Windows: «Dati» accanto ad «app» (portatile). Mac: Application Support.
    Linux: ~/.local/share/tk-desk. Gli aggiornamenti non la toccano. TKDESK_DATA la sostituisce (test)."""
    if os.environ.get("TKDESK_DATA"):
        path = os.environ["TKDESK_DATA"]
    elif IS_WIN and da_store():
        # Microsoft Store: la cartella del programma non si può scrivere. In %LOCALAPPDATA% Windows tiene i dati
        # in una cartella privata del pacchetto, che si toglie con la disinstallazione.
        path = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), APP_TITLE)
        _dati_dal_sito(path)
    elif IS_MAC:
        path = os.path.join(os.path.expanduser("~"), "Library", "Application Support", APP_TITLE)
    elif IS_LINUX:
        path = tk_linux.cartella_dati(APP_TITLE)
    else:
        base = os.path.dirname(APP_ROOT) if is_installed() else APP_ROOT
        path = os.path.join(base, "Dati")
    if not _writable_dir(path):
        path = os.path.join(os.path.expanduser("~"), "Documents", APP_TITLE)
        os.makedirs(path, exist_ok=True)
    return path


# dove installa tk-desk lo ZIP «Installa» scaricato dal sito (vedi tk_installa.py): %LOCALAPPDATA%\Programs\tk-desk\Dati
DATI_SITO = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "Programs", APP_TITLE, "Dati")
_NON_COPIARE = {"aperto.lock", "mostra.richiesta", "in-arrivo", "crash.log", "diagnosi.log", "update-test.log",
                "avvio-con-windows.segno"}
# lasciato dalla versione del sito quando passa allo Store con l'avvio con il computer acceso (tk_passa_store)
SEGNO_AVVIO = "avvio-con-windows.segno"


def _dati_dal_sito(path):
    """Prima apertura della versione dello Store: impostazioni, rubrica e password fissa della versione installata dal
    sito (cifrate con l'utente di Windows, restano leggibili). Si copiano una volta sola: la versione del sito resta
    com'è e si può disinstallare quando si vuole."""
    try:
        if os.path.isfile(os.path.join(path, "impostazioni.json")) or \
                not os.path.isfile(os.path.join(DATI_SITO, "impostazioni.json")):
            return
        import shutil
        os.makedirs(path, exist_ok=True)
        for nome in os.listdir(DATI_SITO):
            da = os.path.join(DATI_SITO, nome)
            if nome in _NON_COPIARE or nome.endswith(".part"):
                continue
            if os.path.isdir(da):
                shutil.copytree(da, os.path.join(path, nome), dirs_exist_ok=True)
            else:
                shutil.copy2(da, os.path.join(path, nome))
    except OSError as exc:
        print("tk-desk: dati della versione del sito non copiati:", exc)
        return
    _riprendi_avvio_dal_sito()


def _riprendi_avvio_dal_sito():
    """Chi usava la versione del sito con l'avvio con il computer acceso (accesso non presidiato) lo ritrova acceso:
    segno lasciato dal passaggio allo Store, oppure il collegamento in Esecuzione automatica ancora presente.
    In un thread a parte: l'operazione di Windows (StartupTask) è asincrona e qui siamo ancora all'avvio."""
    lnk = os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Start Menu", "Programs", "Startup",
                       f"{APP_TITLE}.lnk")
    if not (os.path.isfile(os.path.join(DATI_SITO, SEGNO_AVVIO)) or os.path.isfile(lnk)):
        return
    import threading

    def accendi():
        try:
            _avvio_store(True)
        except Exception as exc:   # noqa: BLE001
            print("tk-desk: avvio con il computer non riacceso:", exc)
    threading.Thread(target=accendi, daemon=True, name="avvio-dal-sito").start()


def log_dir():
    return data_dir()


def cartella_utente(chiave, riserva):
    """Cartelle dell'utente. Linux: quelle di ~/.config/user-dirs.dirs (in italiano «Scrivania», «Scaricati»,
    «Video», «Documenti»), chiave = DESKTOP, DOWNLOAD, VIDEOS, DOCUMENTS. Altrove (o se manca): ~/<riserva>.
    "" se non esiste."""
    if IS_LINUX and chiave:
        trovata = tk_linux.cartella_utente(chiave)
        if trovata:
            return trovata
    path = os.path.join(os.path.expanduser("~"), riserva)
    return path if os.path.isdir(path) else ""


def export_dir():
    """Dove proporre il salvataggio delle esportazioni."""
    return cartella_utente("DOCUMENTS", "Documents") or os.path.expanduser("~")


def open_path(path):
    import subprocess
    if IS_WIN:
        os.startfile(path)
    elif IS_MAC:
        subprocess.Popen(["open", path])
    else:
        tk_linux.apri(path)


def human_size(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else decimale(f"{n:.1f}") + f" {unit}"
        n /= 1024


class Settings:
    """Impostazioni in un file JSON nella cartella dei dati."""

    def __init__(self):
        self.path = os.path.join(data_dir(), "impostazioni.json")
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                self.data = json.load(fh)
        except Exception:
            self.data = {}

    def value(self, key, default=None):
        return self.data.get(key, default)

    def setValue(self, key, value):
        self.data[key] = value
        if not self.path:
            return
        try:
            with open(self.path, "w", encoding="utf-8") as fh:
                json.dump(self.data, fh, ensure_ascii=False, indent=1)
        except OSError:
            pass


def _make_shortcut(folder_expr, argomenti=""):
    """Collegamento «tk-desk»: avvia il Python incluso (stesso pythonw.exe già accettato da Windows)."""
    import subprocess
    exe = os.path.join(APP_ROOT, "python", "pythonw.exe")
    if not os.path.isfile(exe):
        exe = sys.executable
    icon = os.path.join(APP_ROOT, "assets", "tk-desk.ico")
    # ogni percorso tra apici singoli con gli apostrofi raddoppiati (cartelle come «Documenti di Dell'Acqua»)
    run_py = '"' + os.path.join(APP_ROOT, "run.py") + '"' + (" " + argomenti if argomenti else "")
    ps = (
        f"$d={folder_expr};"
        f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $d '{APP_TITLE}.lnk'));"
        f"$s.TargetPath={_ps_literal(exe)};"
        f"$s.Arguments={_ps_literal(run_py)};"
        f"$s.WorkingDirectory={_ps_literal(APP_ROOT)};"
        f"$s.IconLocation={_ps_literal(icon + ',0')};"
        f"$s.Description='{APP_TITLE} - controllo remoto e assistenza';$s.Save();"
        f"Write-Output (Join-Path $d '{APP_TITLE}.lnk')"
    )
    ps_exe = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "WindowsPowerShell", "v1.0",
                          "powershell.exe")
    r = subprocess.run([ps_exe, "-NoProfile", "-NonInteractive", "-Command", ps], capture_output=True, text=True,
                       stdin=subprocess.DEVNULL, creationflags=0x08000000, timeout=30)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip()[-300:])
    return r.stdout.strip()


def create_desktop_shortcut():
    if not IS_WIN:
        raise RuntimeError("disponibile solo su Windows")
    return _make_shortcut("[Environment]::GetFolderPath('Desktop')")


def ensure_folder_shortcut():
    """Collegamento con icona nella cartella del programma (accanto ad «app» e «Dati»). Solo Windows."""
    if not IS_WIN:
        return ""
    return _make_shortcut(_ps_literal(os.path.dirname(APP_ROOT)))


def _ps_literal(path):
    return "'" + path.replace("'", "''") + "'"


def _shell_folder(csidl):
    import ctypes
    buf = ctypes.create_unicode_buffer(260)
    if ctypes.windll.shell32.SHGetFolderPathW(None, csidl, None, 0, buf) != 0:
        return ""
    return buf.value


def downloads_dir():
    """Dove salvare i file ricevuti dall'altro computer: Download/tk-desk."""
    base = cartella_utente("DOWNLOAD", "Downloads") or os.path.expanduser("~")
    path = os.path.join(base, APP_TITLE)
    os.makedirs(path, exist_ok=True)
    return path


def cartella_ricevuti():
    """File ricevuti dall'altro computer: sulla Scrivania (passaggio da desktop a desktop); di riserva Download/tk-desk."""
    try:
        cartella = _shell_folder(0x10) if IS_WIN else cartella_utente("DESKTOP", "Desktop")
        if cartella and os.path.isdir(cartella) and _writable_dir(cartella):
            return cartella
    except Exception:
        pass
    return downloads_dir()


LIMITE_FILE = 2 * 1024 ** 3     # 2 GB: oltre, un file in arrivo si rifiuta


def cartella_in_arrivo():
    """File in arrivo non ancora accettati: restano qui (nella cartella dei dati) finché chi è davanti non dice sì;
    solo allora vanno sulla Scrivania."""
    path = os.path.join(data_dir(), "in-arrivo")
    os.makedirs(path, exist_ok=True)
    return path


def pulisci_in_arrivo():
    """All'avvio: via i resti di file mai accettati (programma chiuso a metà di un passaggio)."""
    import shutil
    path = os.path.join(data_dir(), "in-arrivo")
    if os.path.isdir(path):
        shutil.rmtree(path, ignore_errors=True)


def cartella_appunti():
    """File e immagini arrivati con copia e incolla: restano qui finché non li si incolla dove si vuole.
    Nella versione dello Store la cartella dei dati la vede solo tk-desk: agli altri programmi serve il percorso vero."""
    path = os.path.join(data_dir(), "appunti")
    os.makedirs(path, exist_ok=True)
    return os.path.realpath(path) if IS_WIN and da_store() else path


def pulisci_appunti(piu_vecchi_di=0):
    """Toglie i file del copia e incolla: all'avvio tutti, durante il lavoro solo quelli di ore fa."""
    import shutil
    import time
    path = os.path.join(data_dir(), "appunti")
    try:
        for nome in os.listdir(path):
            voce = os.path.join(path, nome)
            if time.time() - os.path.getmtime(voce) >= piu_vecchi_di:
                shutil.rmtree(voce, ignore_errors=True)
    except OSError:
        pass


def segna_cartella_come_scaricata(cartella):
    """segna_come_scaricato() per tutto quello che c'è in una cartella."""
    if IS_MAC:
        try:
            import subprocess
            import time
            subprocess.run(["/usr/bin/xattr", "-r", "-w", "com.apple.quarantine", f"0081;{int(time.time()):x};tk-desk;",
                            cartella], capture_output=True, timeout=120)
        except Exception as exc:
            print("tk-desk: cartella non segnata come scaricata:", exc)
        return
    if IS_WIN:
        for radice, _, file in os.walk(cartella):
            for f in file:
                segna_come_scaricato(os.path.join(radice, f))


def segna_come_scaricato(percorso):
    """Un file arrivato da un altro computer è trattato come scaricato da internet: Windows lo apre con l'avviso
    di sicurezza (Mark-of-the-Web, ZoneId=3), il Mac con la quarantena di Gatekeeper. Linux non ha un segno
    così: il file arriva senza il permesso di esecuzione, quindi un programma non parte con un doppio clic."""
    try:
        if IS_WIN:
            with open(percorso + ":Zone.Identifier", "w", encoding="ascii") as fh:
                fh.write("[ZoneTransfer]\r\nZoneId=3\r\nHostUrl=about:internet\r\n")
        elif IS_MAC:
            import subprocess
            import time
            subprocess.run(["/usr/bin/xattr", "-w", "com.apple.quarantine", f"0081;{int(time.time()):x};tk-desk;",
                            percorso], capture_output=True, timeout=10)
    except Exception as exc:   # chiavetta FAT, disco di rete: il file resta comunque
        print("tk-desk: file non segnato come scaricato:", exc)


def cartella_licenze():
    """Testi delle licenze del pacchetto: Windows app\\licenze (accanto a run.py), Mac Contents/Resources/licenze,
    Linux _internal/licenze in /usr/lib/tk-desk; da sorgente la cartella licenze del progetto."""
    candidati = [os.path.join(APP_ROOT, "licenze")]
    if getattr(sys, "_MEIPASS", ""):
        candidati.append(os.path.join(sys._MEIPASS, "licenze"))
    bundle = mac_bundle_path()
    if bundle:
        candidati.append(os.path.join(bundle, "Contents", "Resources", "licenze"))
    for c in candidati:
        if os.path.isdir(c):
            return c
    return candidati[0]


# ───────────────────────────────────────────── segreti (chiave della password fissa, password della rubrica)
# Windows: DPAPI dell'utente («dpapi:…», si legge solo da questo utente su questo computer).
# Mac: Portachiavi («portachiavi:<nome>», il segreto passa a `security` dallo stdin, mai come argomento).
# Linux: portachiavi del sistema via Secret Service (stesso «portachiavi:<nome>», voce service=tk-desk,
# account=<nome>; GNOME «Password e chiavi», KDE Wallet…), con secretstorage incluso nel pacchetto.
# Se nessuno funziona il valore resta com'era (esadecimale), come nelle versioni di prima.
SERVIZIO_PORTACHIAVI = os.environ.get("TKDESK_PORTACHIAVI_SERVIZIO", "tk-desk")   # i test usano un nome loro


def _dpapi(dati, cifra):
    import ctypes
    from ctypes import wintypes

    class BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]
    buf = ctypes.create_string_buffer(dati, len(dati))
    ingresso = BLOB(len(dati), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    uscita = BLOB()
    crypt32 = ctypes.windll.crypt32
    fn = crypt32.CryptProtectData if cifra else crypt32.CryptUnprotectData
    if not fn(ctypes.byref(ingresso), None, None, None, None, 0x01, ctypes.byref(uscita)):   # UI_FORBIDDEN
        raise OSError("DPAPI non disponibile")
    try:
        return ctypes.string_at(uscita.pbData, uscita.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(uscita.pbData)


def _portachiavi(comando):
    import subprocess
    r = subprocess.run(["/usr/bin/security", "-i"], input=comando + "\n", capture_output=True, text=True, timeout=15)
    return r.returncode == 0


def _portachiavi_leggi(nome):
    import subprocess
    r = subprocess.run(["/usr/bin/security", "find-generic-password", "-a", nome, "-s", SERVIZIO_PORTACHIAVI, "-w"],
                       capture_output=True, text=True, timeout=15)
    return r.stdout.strip() if r.returncode == 0 else ""


def proteggi(valore, nome):
    """`valore` (esadecimale, anche «v2:…») → testo da salvare in impostazioni.json. `nome` = voce nel Portachiavi."""
    if not valore:
        return ""
    try:
        if IS_WIN:
            import base64
            return "dpapi:" + base64.b64encode(_dpapi(valore.encode("ascii"), True)).decode("ascii")
        # solo «v2:» e cifre esadecimali: nella riga per `security -i` non servono virgolette
        if IS_MAC and all(c in "0123456789abcdefv:" for c in valore) and nome.replace("-", "").isalnum():
            _portachiavi(f"add-generic-password -U -a {nome} -s {SERVIZIO_PORTACHIAVI} -w {valore}")
            if _portachiavi_leggi(nome) == valore:
                return "portachiavi:" + nome
        if IS_LINUX and nome:
            tk_linux.scrivi_segreto(SERVIZIO_PORTACHIAVI, nome, valore.encode("utf-8"), f"tk-desk: {nome}")
            if tk_linux.leggi_segreto(SERVIZIO_PORTACHIAVI, nome) == valore.encode("utf-8"):
                return "portachiavi:" + nome
    except Exception as exc:
        print("tk-desk: segreto non protetto:", exc)
    return valore


def svela(salvato):
    """Contrario di proteggi(); "" se il segreto non si legge (altro utente, altro computer, voce tolta)."""
    salvato = str(salvato or "")
    try:
        if salvato.startswith("dpapi:"):
            import base64
            return _dpapi(base64.b64decode(salvato[6:]), False).decode("ascii") if IS_WIN else ""
        if salvato.startswith("portachiavi:"):
            if IS_LINUX:
                return (tk_linux.leggi_segreto(SERVIZIO_PORTACHIAVI, salvato[12:]) or b"").decode("utf-8", "replace")
            return _portachiavi_leggi(salvato[12:]) if IS_MAC else ""
    except Exception as exc:
        print("tk-desk: segreto non leggibile:", exc)
        return ""
    return salvato


def protetto(salvato):
    return str(salvato or "").startswith(("dpapi:", "portachiavi:"))


def dimentica(salvato):
    """Toglie la voce dal Portachiavi (Mac) o dal portachiavi di Linux. Con DPAPI basta cancellare il testo."""
    salvato = str(salvato or "")
    if IS_LINUX and salvato.startswith("portachiavi:"):
        tk_linux.cancella_segreto(SERVIZIO_PORTACHIAVI, salvato[12:])
        return
    if IS_MAC and salvato.startswith("portachiavi:"):
        try:
            import subprocess
            subprocess.run(["/usr/bin/security", "delete-generic-password", "-a", salvato[12:], "-s",
                            SERVIZIO_PORTACHIAVI], capture_output=True, timeout=15)
        except Exception:
            pass


def cancella_tutto(impostazioni):
    """Mac e Linux (non c'è un disinstallatore): toglie l'avvio automatico (LaunchAgent / autostart), le voci nel
    portachiavi, la cartella dei dati (impostazioni, rubrica, licenza) e su Linux la voce nel menu.
    Il programma va chiuso subito dopo."""
    import shutil
    try:
        avvio_automatico(False)
    except Exception:
        pass
    voci = [impostazioni.value("chiave_fissa", "")] + [v.get("chiave", "") for v in (impostazioni.value("rubrica", []) or [])]
    for v in voci:
        dimentica(v)
    if IS_LINUX:
        tk_linux.togli_menu(LINUX_DESKTOP_ID)
    shutil.rmtree(data_dir(), ignore_errors=True)


cancella_tutto_mac = cancella_tutto   # nome di prima


def videos_dir():
    """Dove salvare le registrazioni delle sessioni: Video/tk-desk (Filmati su Mac)."""
    for chiave, nome in (("VIDEOS", "Videos"), ("", "Movies"), ("DOCUMENTS", "Documents")):
        base = cartella_utente(chiave, nome)
        if base:
            break
    else:
        base = os.path.expanduser("~")
    path = os.path.join(base, APP_TITLE)
    os.makedirs(path, exist_ok=True)
    return path


def avvio_automatico(acceso=None):
    """Avvio insieme al computer (accesso non presidiato). Senza argomento dice se è attivo.
    Windows: collegamento nella cartella Esecuzione automatica; Mac: LaunchAgent nell'utente;
    Linux: ~/.config/autostart/tk-desk.desktop che avvia il programma installato (/usr/bin/tk-desk)."""
    if IS_LINUX:
        return _avvio_linux(acceso)
    if IS_WIN and da_store():
        return _avvio_store(acceso)
    if IS_WIN:
        cartella = os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Start Menu", "Programs", "Startup")
        lnk = os.path.join(cartella, f"{APP_TITLE}.lnk")
        if acceso is None:
            return os.path.isfile(lnk)
        if acceso:
            _make_shortcut(_ps_literal(cartella), argomenti="--in-sottofondo")
        elif os.path.isfile(lnk):
            os.remove(lnk)
        return acceso
    if IS_MAC:
        plist = os.path.join(os.path.expanduser("~"), "Library", "LaunchAgents", "com.tecnikgeek.tkdesk.plist")
        if acceso is None:
            return os.path.isfile(plist)
        if acceso:
            bundle = mac_bundle_path()
            if not bundle:
                raise RuntimeError(T("disponibile solo con tk-desk installato in Applicazioni"))
            os.makedirs(os.path.dirname(plist), exist_ok=True)
            with open(plist, "w", encoding="utf-8") as fh:
                fh.write(f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>com.tecnikgeek.tkdesk</string>
<key>ProgramArguments</key><array><string>{bundle}/Contents/MacOS/tk-desk</string><string>--in-sottofondo</string></array>
<key>RunAtLoad</key><true/>
</dict></plist>
""")
        elif os.path.isfile(plist):
            os.remove(plist)
        return acceso
    raise RuntimeError(T("non disponibile su questo sistema"))


# Microsoft Store: l'avvio con Windows è dichiarato nel pacchetto (windows.startupTask, spento finché non lo accendi)
ID_AVVIO_STORE = "TkDeskAvvio"


def _attendi(operazione):
    import asyncio

    async def aspetta():
        return await operazione
    return asyncio.run(aspetta())


def _avvio_store(acceso):
    """Acceso/spento con StartupTask (WinRT). Se l'hai spento dalle Impostazioni di Windows, si riaccende solo lì."""
    from winrt.windows.applicationmodel import StartupTask, StartupTaskState
    compito = _attendi(StartupTask.get_async(ID_AVVIO_STORE))
    attivo = compito.state in (StartupTaskState.ENABLED, StartupTaskState.ENABLED_BY_POLICY)
    if acceso is None or bool(acceso) == attivo:
        return attivo
    if acceso:
        stato = _attendi(compito.request_enable_async())
        if stato not in (StartupTaskState.ENABLED, StartupTaskState.ENABLED_BY_POLICY):
            raise RuntimeError(T("l'avvio con il computer è spento nelle Impostazioni di Windows (App → Avvio): "
                                 "riaccendilo da lì"))
        return True
    compito.disable()
    return False


def avviato_da_windows():
    """Microsoft Store: True se tk-desk l'ha aperto Windows all'accesso (avvio con il computer), cioè va in sottofondo."""
    if not (IS_WIN and da_store()):
        return False
    try:
        import winrt.windows.applicationmodel.activation as attivazione
        from winrt.windows.applicationmodel import AppInstance
        args = AppInstance.get_activated_event_args()
        return args is not None and args.kind == attivazione.ActivationKind.STARTUP_TASK
    except Exception as exc:   # noqa: BLE001
        print("tk-desk: tipo di avvio non letto:", exc)
        return False


def comandi_bloccati():
    """Microsoft Store, computer controllato: «elevata» se in primo piano c'è una finestra aperta come amministratore,
    «protetto» se Windows mostra il desktop protetto (Controllo dell'account utente, Ctrl+Alt+Canc, blocco).
    La versione dello Store gira senza privilegi: lì mouse e tastiera dell'altro non arrivano. "" se va tutto bene."""
    if not (IS_WIN and da_store()):
        return ""
    import ctypes
    from ctypes import wintypes
    u = ctypes.WinDLL("user32", use_last_error=True)
    k = ctypes.windll.kernel32
    a = ctypes.WinDLL("advapi32", use_last_error=True)
    try:
        u.OpenInputDesktop.restype = wintypes.HANDLE
        desk = u.OpenInputDesktop(0, False, 0x0001)
        if not desk:
            return "protetto" if ctypes.get_last_error() == 5 else ""   # 5 = accesso negato: desktop di Winlogon
        u.CloseDesktop(wintypes.HANDLE(desk))
        u.GetForegroundWindow.restype = wintypes.HWND
        hwnd = u.GetForegroundWindow()
        if not hwnd:
            return ""
        pid = wintypes.DWORD()
        u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if not pid.value or pid.value == os.getpid():
            return ""
        k.OpenProcess.restype = wintypes.HANDLE
        proc = k.OpenProcess(0x1000, False, pid.value)      # PROCESS_QUERY_LIMITED_INFORMATION
        if not proc:
            return ""
        try:
            tok = wintypes.HANDLE()
            if not a.OpenProcessToken(wintypes.HANDLE(proc), 0x0008, ctypes.byref(tok)):   # TOKEN_QUERY
                return "elevata" if ctypes.get_last_error() == 5 else ""
            try:
                elevata, n = wintypes.DWORD(), wintypes.DWORD()
                if a.GetTokenInformation(tok, 20, ctypes.byref(elevata), 4, ctypes.byref(n)) and elevata.value:
                    return "elevata"   # TokenElevation
            finally:
                k.CloseHandle(tok)
        finally:
            k.CloseHandle(wintypes.HANDLE(proc))
    except Exception:   # noqa: BLE001
        return ""
    return ""


def _avvio_linux(acceso):
    return tk_linux.avvio_automatico(LINUX_DESKTOP_ID, APP_TITLE,
                                     T("Accesso non presidiato di tk-desk (resta vicino all'orologio)"), acceso,
                                     "--in-sottofondo")


def installa_menu_linux():
    """Linux: voce «tk-desk» nel menu delle applicazioni con l'icona; se l'avvio automatico è acceso lo si
    riallinea al programma installato (/usr/bin/tk-desk col .deb)."""
    icona = os.path.join(getattr(sys, "_MEIPASS", APP_ROOT), "assets", "tk-desk-512.png")
    fatto = tk_linux.installa_menu(LINUX_DESKTOP_ID, APP_TITLE, T("Assistenza remota: schermo, mouse, tastiera, file e "
                                   "chat (TecnikGeek)"), "Network;RemoteAccess;", icona,
                                   nome_generico=T("Assistenza remota"), parole="assistenza;remoto;desktop;controllo;")
    if _avvio_linux(None):
        _avvio_linux(True)
    return fatto


def mac_permessi(chiedi=False):
    """Mac: (registrazione schermo, accessibilità) concessi DAVVERO a questa versione di tk-desk?
    Con chiedi=True macOS mostra le sue due richieste. Senza «Registrazione schermo» l'altro vede solo lo sfondo;
    senza «Accessibilità» mouse e tastiera dell'altro vengono ignorati (senza errori).
    Prima pyobjc (Quartz e HIServices, gli stessi che usa pynput), poi ctypes."""
    if not IS_MAC:
        return True, True
    schermo = accesso = True
    try:
        import Quartz
        schermo = bool(Quartz.CGPreflightScreenCaptureAccess())
        if chiedi and not schermo:
            Quartz.CGRequestScreenCaptureAccess()
    except Exception:
        try:
            import ctypes
            import ctypes.util
            cg = ctypes.cdll.LoadLibrary(ctypes.util.find_library("CoreGraphics"))
            cg.CGPreflightScreenCaptureAccess.restype = ctypes.c_bool
            schermo = bool(cg.CGPreflightScreenCaptureAccess())
            if chiedi and not schermo:
                cg.CGRequestScreenCaptureAccess()
        except Exception:
            pass
    try:
        import HIServices
        if chiedi:
            accesso = bool(HIServices.AXIsProcessTrustedWithOptions({HIServices.kAXTrustedCheckOptionPrompt: True}))
        else:
            accesso = bool(HIServices.AXIsProcessTrusted())
    except Exception:
        try:
            import ctypes
            import ctypes.util
            ax = ctypes.cdll.LoadLibrary(ctypes.util.find_library("ApplicationServices"))
            ax.AXIsProcessTrusted.restype = ctypes.c_bool
            accesso = bool(ax.AXIsProcessTrusted())
        except Exception:
            pass
    return schermo, accesso


def mac_chiedi_permesso(quale):
    """Mac: la richiesta del sistema per UN permesso ("schermo" o "accessibilita"); mette tk-desk nell'elenco."""
    try:
        if quale == "schermo":
            import Quartz
            Quartz.CGRequestScreenCaptureAccess()
        else:
            import HIServices
            HIServices.AXIsProcessTrustedWithOptions({HIServices.kAXTrustedCheckOptionPrompt: True})
    except Exception as exc:
        print("tk-desk: permesso non richiesto:", exc)


def mac_ripristina_permessi():
    """Toglie le voci di tk-desk da «Registrazione schermo», «Accessibilità» e «Microfono» (quelle delle versioni
    vecchie restano ACCESE nelle Impostazioni ma non valgono per questa) e richiede subito i permessi.
    Ritorna il testo degli errori di tccutil, vuoto se tutto bene."""
    import subprocess
    errori = []
    for servizio in ("ScreenCapture", "Accessibility", "Microphone"):
        r = subprocess.run(["/usr/bin/tccutil", "reset", servizio, "com.tecnikgeek.tkdesk"],
                           capture_output=True, text=True, timeout=15)
        if r.returncode != 0:
            errori.append(f"{servizio}: {(r.stderr or r.stdout).strip()[:120]}")
    mac_permessi(chiedi=True)
    return " · ".join(errori)


def riavvia():
    """Chiude e riapre tk-desk (Mac: il permesso Accessibilità vale solo dal riavvio)."""
    import subprocess
    bundle = mac_bundle_path() if IS_MAC else None
    if bundle:
        subprocess.Popen(["/bin/sh", "-c", f'sleep 1; open -n "{bundle}"'], start_new_session=True)
    elif IS_LINUX and tk_linux.appimage_path():
        tk_linux.avvia(["/bin/sh", "-c", 'sleep 1; exec "$0"', tk_linux.appimage_path()])
    elif IS_WIN and is_installed():
        subprocess.Popen([os.path.join(APP_ROOT, "python", "pythonw.exe"), os.path.join(APP_ROOT, "run.py")],
                         creationflags=0x00000008)


def mac_appunti_bloccati():
    """Mac recenti (dal 15.4): il sistema chiede conferma quando un programma legge gli appunti. Vero se per tk-desk
    è su «Chiedi» o «Nega»: il copia e incolla verso l'altro computer si ferma lì. NSPasteboard.accessBehavior:
    0 = predefinito, 1 = chiedi, 2 = consenti sempre, 3 = nega sempre."""
    if not IS_MAC:
        return False
    try:
        from AppKit import NSPasteboard
        pb = NSPasteboard.generalPasteboard()
        return bool(pb.respondsToSelector_("accessBehavior")) and int(pb.accessBehavior()) in (1, 3)
    except Exception:
        return False


def win_comandi_bloccati(punto=None):
    """Windows non lascia usare mouse e tastiera di un programma normale su quelli aperti come amministratore, né
    sulla finestra di conferma del sistema. «amministratore», «sistema» (conferma o schermo bloccato) o "".
    `punto` = dove si sta cliccando; senza, conta la finestra in primo piano."""
    if not IS_WIN:
        return ""
    import ctypes
    from ctypes import wintypes
    u, k = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
    a = ctypes.WinDLL("advapi32", use_last_error=True)
    u.OpenInputDesktop.restype = ctypes.c_void_p
    u.CloseDesktop.argtypes = [ctypes.c_void_p]
    d = u.OpenInputDesktop(0, False, 0x0001)
    if not d:
        return "sistema"
    u.CloseDesktop(d)
    if ctypes.windll.shell32.IsUserAnAdmin():
        return ""
    u.WindowFromPoint.argtypes, u.WindowFromPoint.restype = [wintypes.POINT], ctypes.c_void_p
    u.GetForegroundWindow.restype = ctypes.c_void_p
    u.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD)]
    hwnd = u.WindowFromPoint(wintypes.POINT(int(punto[0]), int(punto[1]))) if punto else u.GetForegroundWindow()
    if not hwnd:
        return ""
    pid = wintypes.DWORD()
    u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    k.OpenProcess.restype = ctypes.c_void_p
    k.CloseHandle.argtypes = [ctypes.c_void_p]
    a.OpenProcessToken.argtypes = [ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(ctypes.c_void_p)]
    a.GetTokenInformation.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
                                      ctypes.POINTER(wintypes.DWORD)]
    a.GetSidSubAuthorityCount.argtypes, a.GetSidSubAuthorityCount.restype = [ctypes.c_void_p], ctypes.POINTER(ctypes.c_ubyte)
    a.GetSidSubAuthority.argtypes, a.GetSidSubAuthority.restype = [ctypes.c_void_p, wintypes.DWORD], ctypes.POINTER(wintypes.DWORD)
    processo = k.OpenProcess(0x1000, False, pid.value)      # PROCESS_QUERY_LIMITED_INFORMATION
    if not processo:
        return ""
    token = ctypes.c_void_p()
    try:
        if not a.OpenProcessToken(processo, 0x0008, ctypes.byref(token)):
            # accesso negato (5): il programma ha più diritti di noi
            return "amministratore" if ctypes.get_last_error() == 5 else ""
        # livello di integrità: 0x3000 = alto (amministratore)
        buf, serve = ctypes.create_string_buffer(256), wintypes.DWORD()
        if not a.GetTokenInformation(token, 25, buf, 256, ctypes.byref(serve)):
            return ""
        sid = ctypes.cast(buf, ctypes.POINTER(ctypes.c_void_p))[0]
        livello = a.GetSidSubAuthority(sid, a.GetSidSubAuthorityCount(sid)[0] - 1)[0]
        return "amministratore" if livello >= 0x3000 else ""
    finally:
        if token:
            k.CloseHandle(token)
        k.CloseHandle(processo)


def riavvia_amministratore():
    """Windows: riapre tk-desk come amministratore (Windows chiede conferma). Vero se chi è davanti ha detto sì."""
    import ctypes
    exe = os.path.join(APP_ROOT, "python", "pythonw.exe")
    if not os.path.isfile(exe):
        exe = sys.executable
    sh = ctypes.WinDLL("shell32").ShellExecuteW
    sh.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_int]
    sh.restype = ctypes.c_void_p
    return (sh(None, "runas", exe, '"' + os.path.join(APP_ROOT, "run.py") + '"', APP_ROOT, 1) or 0) > 32


def apri_impostazioni_mac(quale):
    """Apre Impostazioni di Sistema → Privacy e sicurezza alla voce giusta ("schermo" o "accessibilita"; "privacy" =
    l'elenco di tutte le voci)."""
    import subprocess
    voce = {"schermo": "Privacy_ScreenCapture", "accessibilita": "Privacy_Accessibility"}.get(quale, "Privacy")
    subprocess.Popen(["open", f"x-apple.systempreferences:com.apple.preference.security?{voce}"])


PASSANTE = None        # passante.Passante mentre qualcuno controlla questo computer


def _objc():
    """(libreria objc, indirizzo di objc_msgSend, NSWindow di un winId)"""
    import ctypes
    import ctypes.util
    objc = ctypes.cdll.LoadLibrary(ctypes.util.find_library("objc"))
    objc.sel_registerName.restype = ctypes.c_void_p
    objc.sel_registerName.argtypes = [ctypes.c_char_p]
    return objc, ctypes.cast(objc.objc_msgSend, ctypes.c_void_p).value


def _mac_senza_schermo():
    """Mac con Qt «offscreen» (prove): le finestre non sono vere, chiamare il sistema chiude il programma."""
    from PySide6.QtGui import QGuiApplication
    return IS_MAC and QGuiApplication.platformName() != "cocoa"


def clic_attraverso(widget, si):
    """I clic passano (o non passano più) a quello che c'è sotto la finestra, che resta visibile."""
    if _mac_senza_schermo():
        return
    if IS_WIN:
        import ctypes
        u = ctypes.WinDLL("user32")
        u.GetWindowLongPtrW.argtypes, u.GetWindowLongPtrW.restype = [ctypes.c_void_p, ctypes.c_int], ctypes.c_ssize_t
        u.SetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_ssize_t]
        u.SetWindowLongPtrW.restype = ctypes.c_ssize_t
        u.SetLayeredWindowAttributes.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_ubyte, ctypes.c_uint]
        h, TRASPARENTE, STRATI = int(widget.winId()), 0x20, 0x80000
        stile = u.GetWindowLongPtrW(h, -20)
        if si:
            u.SetWindowLongPtrW(h, -20, stile | TRASPARENTE | STRATI)
            if not stile & STRATI:            # senza, una finestra appena resa «a strati» sparirebbe
                u.SetLayeredWindowAttributes(h, 0, 255, 2)
        else:
            u.SetWindowLongPtrW(h, -20, stile & ~TRASPARENTE)
    elif IS_MAC:
        import ctypes
        objc, invio = _objc()
        finestra = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)(invio)(
            int(widget.winId()), objc.sel_registerName(b"window"))
        if finestra:
            ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_bool)(invio)(
                finestra, objc.sel_registerName(b"setIgnoresMouseEvents:"), bool(si))
    else:
        from PySide6.QtCore import Qt
        if widget.windowHandle() is not None:
            widget.windowHandle().setFlag(Qt.WindowType.WindowTransparentForInput, bool(si))


def nascondi_dalla_cattura(widget):
    """La finestra resta visibile a chi è davanti al computer ma non compare nello schermo trasmesso
    (chat, barra «sei controllato», domande di tk-desk). Windows 10 2004+: WDA_EXCLUDEFROMCAPTURE;
    Mac: NSWindow.sharingType = NSWindowSharingNone. Linux: né X11 né Wayland hanno un modo per escludere una
    finestra dalla cattura (sul portale decide il compositore): non si fa niente e le finestre si vedono.
    Queste finestre sono solo per chi è davanti: i clic di chi controlla le attraversano (passante.py)."""
    widget.setProperty("tk_nascosta", True)
    if PASSANTE is not None and PASSANTE.attivo:
        PASSANTE.aggiungi(widget)
    if _mac_senza_schermo():
        return
    try:
        import ctypes
        wid = int(widget.winId())
        if IS_WIN:
            ctypes.windll.user32.SetWindowDisplayAffinity(ctypes.c_void_p(wid), 0x11)
        elif IS_MAC:
            objc, indirizzo = _objc()
            prendi = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)(indirizzo)
            imposta = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong)(indirizzo)
            finestra = prendi(wid, objc.sel_registerName(b"window"))   # winId su Mac = NSView
            if finestra:
                imposta(finestra, objc.sel_registerName(b"setSharingType:"), 0)
    except Exception as exc:
        print("tk-desk: finestra non esclusa dalla cattura:", exc)


class Veglia:
    """Mentre qualcuno controlla questo computer: niente salvaschermo, schermo spento o stop.
    Windows: SetThreadExecutionState (dal thread della finestra). Mac: caffeinate per la durata della sessione
    e ogni 30 secondi «utente attivo» (i comandi simulati non sempre azzerano il conto del salvaschermo).
    Linux: inibizione via D-Bus (org.gnome.SessionManager.Inhibit, altrimenti org.freedesktop.ScreenSaver),
    che vale finché resta aperta la nostra connessione al bus."""

    def __init__(self):
        self._proc = None
        self.attiva = False
        self._dbus = None             # Linux: (connessione, voce, cookie)

    def accendi(self):
        self.attiva = True
        try:
            if IS_WIN:
                import ctypes
                ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001 | 0x00000002)
            elif IS_MAC and self._proc is None:
                import subprocess
                self._proc = subprocess.Popen(["/usr/bin/caffeinate", "-d", "-i", "-s"],
                                              stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            elif IS_LINUX and self._dbus is None:
                self._dbus = tk_linux.inibisci(APP_TITLE, T("Assistenza remota in corso"))
            self.sveglia()
        except Exception:
            pass

    def sveglia(self):
        """Dichiara l'utente attivo (Mac: chiude anche il salvaschermo già partito)."""
        if not self.attiva:
            return
        try:
            if IS_MAC:
                import subprocess
                subprocess.Popen(["/usr/bin/caffeinate", "-u", "-t", "2"],
                                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            elif IS_WIN:
                import ctypes
                ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001 | 0x00000002)
        except Exception:
            pass

    def spegni(self):
        self.attiva = False
        try:
            if IS_WIN:
                import ctypes
                ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)
            if self._proc is not None:
                self._proc.terminate()
            if self._dbus is not None:
                tk_linux.togli_inibizione(self._dbus)
        except Exception:
            pass
        self._proc = None
        self._dbus = None


from tkdesk.lingua import T, decimale  # noqa: E402  (in fondo: lingua legge le impostazioni da qui)
