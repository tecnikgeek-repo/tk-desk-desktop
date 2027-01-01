"""Passaggio al Microsoft Store (Windows): la copia installata dal sito si toglie da sola, senza domande.

Fa quello che fa «Disinstalla tk-desk.cmd» (scritto da tk_installa.py) più l'avvio con il computer, ma senza
finestre: toglie il programma (cartella «app»), i collegamenti, l'avvio con il computer e la voce in «App installate».
La cartella «Dati» (impostazioni, rubrica, password fissa cifrata, licenza) resta SEMPRE: la versione dello Store la
riprende da %LOCALAPPDATA%\\Programs\\tk-desk\\Dati al primo avvio.
"""
# Copyright (C) 2026 Pietro De Filippis (TecnikGeek) — AGPL-3.0-or-later, vedi COPYING
import os
import shutil
import subprocess

from tkdesk import APP_TITLE
from tkdesk.util import APP_ROOT, data_dir

CHIAVE = r"Software\Microsoft\Windows\CurrentVersion\Uninstall" + "\\" + APP_TITLE
LNK = APP_TITLE + ".lnk"
# dove la versione dello Store cerca i dati della versione del sito (DATI_SITO nel ramo «store»)
DATI_SITO = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "Programs", APP_TITLE, "Dati")


def _stesso(a, b):
    return os.path.normcase(os.path.abspath(a)).rstrip("\\") == os.path.normcase(os.path.abspath(b)).rstrip("\\")


def _cartella():
    """La cartella del programma: quella con dentro «app», «Dati» e «Disinstalla tk-desk.cmd»."""
    return os.path.dirname(APP_ROOT)


def installata():
    """True se QUESTA copia è quella installata (voce in «App installate» che punta qui), False per la portatile."""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CHIAVE) as k:
            dove = winreg.QueryValueEx(k, "InstallLocation")[0]
        return bool(dove) and _stesso(dove, _cartella())
    except OSError:
        return False


def porta_i_dati():
    """Copia installata altrove o portatile: i dati vanno dove la versione dello Store li cerca, se lì non c'è niente.
    Non sovrascrive mai: se lì ci sono già delle impostazioni (un'altra copia installata) restano quelle."""
    try:
        mia = data_dir()
        if _stesso(mia, DATI_SITO) or os.path.isfile(os.path.join(DATI_SITO, "impostazioni.json")) or \
                not os.path.isfile(os.path.join(mia, "impostazioni.json")):
            return
        os.makedirs(DATI_SITO, exist_ok=True)
        for nome in os.listdir(mia):
            if nome in ("aperto.lock", "mostra.richiesta", "in-arrivo") or nome.endswith(".part"):
                continue
            da = os.path.join(mia, nome)
            if os.path.isdir(da):
                shutil.copytree(da, os.path.join(DATI_SITO, nome), dirs_exist_ok=True)
            else:
                shutil.copy2(da, os.path.join(DATI_SITO, nome))
    except OSError as exc:
        print("tk-desk: dati non copiati per la versione dello Store:", exc)


# segno lasciato nei dati: la versione dello Store, quando li riprende, riaccende l'avvio con il computer
SEGNO_AVVIO = "avvio-con-windows.segno"


def segna_avvio(acceso):
    """Prima del passaggio: se l'avvio con il computer è acceso lo segna dove la versione dello Store riprende i dati."""
    segno = os.path.join(DATI_SITO, SEGNO_AVVIO)
    try:
        if acceso:
            os.makedirs(DATI_SITO, exist_ok=True)
            with open(segno, "w", encoding="utf-8") as fh:
                fh.write("1")
        elif os.path.isfile(segno):
            os.remove(segno)
    except OSError as exc:
        print("tk-desk: avvio con il computer non segnato per la versione dello Store:", exc)


def _cartella_speciale(csidl):
    import ctypes
    buf = ctypes.create_unicode_buffer(260)
    if ctypes.windll.shell32.SHGetFolderPathW(None, csidl, None, 0, buf) != 0:
        return ""
    return buf.value


def _togli(percorso):
    try:
        if percorso and os.path.isfile(percorso):
            os.remove(percorso)
    except OSError:
        pass


def togli_in_silenzio():
    """Toglie la copia installata dal sito. I dati (cartella «Dati») restano. Solo per la copia installata."""
    if not installata():
        return
    import winreg
    root = _cartella()
    # collegamenti: menu Start, desktop, cartella del programma, avvio con il computer
    _togli(os.path.join(_cartella_speciale(0x0002), LNK))   # menu Start\Programmi
    _togli(os.path.join(_cartella_speciale(0x0010), LNK))   # desktop
    _togli(os.path.join(_cartella_speciale(0x0007), LNK))   # Esecuzione automatica
    _togli(os.path.join(root, LNK))
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, CHIAVE)
    except OSError:
        pass
    # il programma si cancella dopo che questo processo si è chiuso: mai la cartella intera (dentro c'è «Dati»).
    # Fino a 5 tentativi, a distanza di qualche secondo, se pythonw.exe è ancora aperto.
    q = lambda p: f'"{p}"'
    app, disinstalla = os.path.join(root, "app"), os.path.join(root, f"Disinstalla {APP_TITLE}.cmd")
    prova = f"rmdir /s /q {q(app)} 2>nul"
    attesa = "ping 127.0.0.1 -n 4 >nul"
    cmd = (f"{attesa} & {prova} & (if exist {q(app)} {attesa} & {prova})"
           f" & (if exist {q(app)} {attesa} & {prova}) & (if exist {q(app)} {attesa} & {prova})"
           f" & (if exist {q(app)} {attesa} & {prova})"
           f" & del /f /q {q(disinstalla)} 2>nul & rmdir {q(os.path.join(root, 'Dati'))} 2>nul & rmdir {q(root)} 2>nul")
    # riga di comando intera (non una lista): da una lista Python passerebbe le virgolette come \" e cmd non
    # riconoscerebbe i percorsi; con /s cmd toglie solo le virgolette esterne
    subprocess.Popen(f'cmd.exe /d /s /c "{cmd}"', cwd=os.environ.get("TEMP", "C:\\"),
                     creationflags=0x08000000 | 0x00000008, close_fds=True)
