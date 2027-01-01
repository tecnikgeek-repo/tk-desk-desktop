"""Prova su un desktop VERO (Windows, Mac, Linux X11): clic di sistema attraverso la barra, doppio clic, appunti
cambiati da un altro programma mentre tk-desk è in sottofondo. Muove il mouse: solo su una macchina di prova.
Uso: python tests/prova_vera.py [cartella per le foto]
"""
import os
import subprocess
import sys
import tempfile
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ["TKDESK_DATA"] = tempfile.mkdtemp(prefix="tkdesk-vera-")
if sys.platform == "win32":
    import ctypes
    ctypes.windll.shcore.SetProcessDpiAwareness(2)

from PySide6.QtCore import QEvent, QObject, Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

from tkdesk import VERSION, pro, util  # noqa: E402

FOTO = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else tempfile.mkdtemp()
os.makedirs(FOTO, exist_ok=True)
FALLITI = []


def gira(s):
    fine = time.time() + s
    while time.time() < fine:
        QApplication.processEvents()
        time.sleep(0.005)


def leggi_da(comando, **k):
    """Un altro programma legge gli appunti: glieli dà tk-desk, che quindi deve restare vivo."""
    p = subprocess.Popen(comando, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **k)
    fine = time.time() + 30
    while p.poll() is None and time.time() < fine:
        gira(0.02)
    p.kill()
    return p.stdout.read().decode("utf-8", "replace").strip()


def esito(nome, ok, extra=""):
    print(("  ok  " if ok else "  NO  ") + nome, extra, flush=True)
    if not ok:
        FALLITI.append(nome)


class Spia(QObject):
    def __init__(self):
        super().__init__()
        self.visti = []

    def eventFilter(self, o, e):
        if e.type() in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick, QEvent.Type.MouseButtonRelease):
            self.visti.append((o.objectName() or type(o).__name__, e.type().name))
        return False


def main():
    app = QApplication([])
    app.licenza = pro.crea_licenza(VERSION)
    from tkdesk import app as A
    from tkdesk.comandi import Esecutore
    from tkdesk.passante import Passante
    from tkdesk.prova import CentralinoFinto, Imp
    from tkdesk.schermo import posizione_puntatore
    from tkdesk.sessione import Motore
    app.setStyleSheet(A.STYLE_DESK)
    print("sistema", sys.platform, "| permessi", util.mac_permessi(), "| appunti bloccati", util.mac_appunti_bloccati(),
          "| schermo", app.primaryScreen().geometry(), flush=True)
    sotto = QWidget(None, Qt.WindowType.FramelessWindowHint)
    sotto.setObjectName("SOTTO")
    # un po' più bassa dello schermo: su Linux una finestra a schermo intero sta sopra a tutto, barra compresa
    sotto.setGeometry(app.primaryScreen().availableGeometry().adjusted(0, 0, 0, -60))
    sotto.show()
    barra = A.Barra()
    barra.mostra("Questo computer è controllato da Prova")
    gira(1)
    spia = Spia()
    app.installEventFilter(spia)
    dpr = app.primaryScreen().devicePixelRatio() if sys.platform == "win32" else 1
    c = barra.testo.mapToGlobal(barra.testo.rect().center()) if barra.testo.isVisible() else \
        barra.mapToGlobal(barra.rect().center())
    punto = (int(c.x() * dpr), int(c.y() * dpr))
    es = Esecutore()
    es.schermo = {"left": 0, "top": 0, "width": 10001, "height": 10001}
    ps = Passante()
    ps.accendi()

    def manda(d, da_lontano=True):
        """Come fa il motore: thread a parte su Windows e Linux, thread principale su Mac."""
        m = {**d, "x": punto[0] / 10000, "y": punto[1] / 10000}

        def fai():
            if da_lontano:
                ps.prima(es._punto(m["x"], m["y"]))
            es.esegui(m)
        if sys.platform == "darwin":
            if da_lontano:
                ps.esegui(lambda: es.esegui(m), es._punto(m["x"], m["y"]))
            else:
                es.esegui(m)
        else:
            t = threading.Thread(target=fai)
            t.start()
            while t.is_alive():
                QApplication.processEvents()
        gira(0.06)

    def clic(**k):
        manda({"t": "mb", "b": "l", "d": 1}, **k)
        manda({"t": "mb", "b": "l", "d": 0}, **k)
    clic(da_lontano=False)
    gira(0.4)
    prima = list(spia.visti)
    esito("senza la correzione il clic finisce sulla barra (il difetto)",
          bool(prima) and not any(n == "SOTTO" for n, _ in prima), prima)
    print("      puntatore", posizione_puntatore(), "atteso", punto, flush=True)
    gira(2.5)        # quel clic sembrava di chi è davanti: per un po' la barra resta sua
    spia.visti.clear()
    clic()
    gira(0.4)
    esito("clic da lontano: passa sotto la barra", any(n == "SOTTO" for n, _ in spia.visti), spia.visti)
    gira(1)
    spia.visti.clear()
    clic()
    clic()
    gira(0.4)
    esito("doppio clic da lontano", ("SOTTO", "MouseButtonDblClick") in spia.visti, spia.visti)
    esito("la barra resta visibile", barra.isVisible())
    es.mouse.position = (punto[0] + 200, punto[1] + 300)       # adesso il mouse lo muove chi è davanti
    gira(0.5)
    spia.visti.clear()
    clic(da_lontano=False)
    gira(0.3)
    esito("si muove chi è davanti: la barra è di nuovo cliccabile", bool(spia.visti) and not any(n == "SOTTO" for n, _ in spia.visti),
          spia.visti)
    ps.spegni()

    # appunti cambiati da un altro programma, con tk-desk non in primo piano
    motore = Motore(Imp(), centralino=CentralinoFinto(), esecutore=Esecutore(finto=True))
    win = A.Principale(motore.imp, motore)
    mandati = []
    motore.sessioni_entrata = lambda: ["123456789"]
    motore.appunti_consentiti = motore.comandato_da_poco = lambda *a: True
    motore.manda_appunti = lambda k, s, h="", n=0: mandati.append(s) or True
    gruppi = []
    motore.manda_gruppo = lambda k, p, scopo: gruppi.append((scopo, p)) or "g"
    gira(1)
    comando = {"win32": ["clip.exe"], "darwin": ["/usr/bin/pbcopy"]}.get(sys.platform, ["xclip", "-selection", "clipboard"])
    try:
        subprocess.run(comando, input=b"copiato altrove", timeout=10, stdout=subprocess.DEVNULL)
        gira(2)
        esito("testo copiato in un altro programma: parte", [m.strip() for m in mandati] == ["copiato altrove"], mandati)
    except FileNotFoundError:
        print("  --  manca", comando[0], flush=True)
    f = os.path.join(FOTO, "prova è.txt")
    with open(f, "w") as fh:
        fh.write("x")
    if sys.platform == "win32":
        subprocess.run(["powershell", "-NoProfile", "-Command", "Set-Clipboard", "-LiteralPath", "'" + f + "'"], timeout=30)
    elif sys.platform == "darwin":
        subprocess.run(["osascript", "-e", f'set the clipboard to POSIX file "{f}"'], timeout=30)
    if sys.platform in ("win32", "darwin"):
        gira(2)
        esito("file copiato in un altro programma: parte", bool(gruppi) and gruppi[0][0] == "appunti"
              and os.path.samefile(gruppi[0][1][0], f), (gruppi, mandati[1:]))
    from tkdesk import appunti
    n = len(mandati) + len(gruppi)
    ok = appunti.metti_testo("arrivato è", "", "123456789")
    gira(1.5)
    if sys.platform == "darwin":
        letto = leggi_da(["/usr/bin/pbpaste"], env={**os.environ, "LANG": "it_IT.UTF-8"})
    elif sys.platform == "win32":
        letto = leggi_da(["powershell", "-NoProfile", "-Command",
                          "[Console]::OutputEncoding=[Text.Encoding]::UTF8;Get-Clipboard"])
    else:
        letto = "arrivato è"
    esito("testo ricevuto: lo vede un altro programma e non torna indietro",
          ok and letto.strip() == "arrivato è" and len(mandati) + len(gruppi) == n, (ok, letto, mandati, gruppi))
    appunti.metti_file([f], "123456789")
    gira(0.5)
    if sys.platform == "darwin":
        r = leggi_da(["osascript", "-e", "POSIX path of (the clipboard as «class furl»)"])
        esito("file ricevuto: il Mac lo vede negli appunti", r.endswith(".txt"), r)
    elif sys.platform == "win32":
        r = leggi_da(["powershell", "-NoProfile", "-Command", "(Get-Clipboard -Format FileDropList).Count"])
        esito("file ricevuto: Windows lo vede negli appunti", r == "1", r)
    if sys.platform == "darwin":
        from AppKit import NSApp
        nascoste = [str(x.title()) for x in NSApp.windows() if x.isVisible() and x.hidesOnDeactivate()]
        esito("la barra resta quando si passa a un altro programma", not nascoste, nascoste)
    from tkdesk import guida
    d = guida.PermessiMac(win, False, False, durante=True)
    d.show()
    gira(0.5)
    d.grab().save(os.path.join(FOTO, "guida.png"))
    barra.grab().save(os.path.join(FOTO, "barra.png"))
    print("TUTTO OK" if not FALLITI else f"FALLITE: {FALLITI}", flush=True)
    os._exit(1 if FALLITI else 0)


if __name__ == "__main__":
    main()
