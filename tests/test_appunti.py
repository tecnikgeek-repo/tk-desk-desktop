"""Prove del copia e incolla, dei gruppi di file, dei permessi e dei clic attraverso la barra (dalla 1.3.8).

Un computer controllato (solo Motore) e uno che controlla (finestre vere, offscreen) nello stesso processo, sessione
WebRTC vera. Uso: python tests/test_appunti.py
"""
import os
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["TKDESK_DATA"] = tempfile.mkdtemp(prefix="tkdesk-appunti-")
os.environ["TKDESK_PORTACHIAVI_SERVIZIO"] = "tk-desk-prova"
for flusso in (sys.stdout, sys.stderr):
    if hasattr(flusso, "reconfigure"):
        flusso.reconfigure(errors="replace")

from PySide6.QtCore import QMimeData, QUrl  # noqa: E402
from PySide6.QtGui import QColor, QImage  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from tkdesk import VERSION, appunti, gruppi, pro, util  # noqa: E402
from tkdesk.audio import AudioFinto  # noqa: E402
from tkdesk.comandi import Esecutore  # noqa: E402
from tkdesk.prova import CentralinoFinto, Imp  # noqa: E402
from tkdesk.schermo import SorgenteFinta  # noqa: E402

RICEVUTI = tempfile.mkdtemp(prefix="tkdesk-ricevuti-")
util.cartella_ricevuti = lambda: RICEVUTI
FALLITI = []


def gira(secondi):
    fine = time.time() + secondi
    while time.time() < fine:
        QApplication.processEvents()
        time.sleep(0.01)


def aspetta(cond, cosa, timeout=25):
    fine = time.time() + timeout
    while time.time() < fine:
        QApplication.processEvents()
        v = cond()
        if v:
            return v
        time.sleep(0.01)
    raise AssertionError(f"non è successo in {timeout}s: {cosa}")


def prova(nome, fn):
    try:
        fn()
        print(f"  ok  {nome}", flush=True)
    except Exception as exc:
        FALLITI.append(nome)
        import traceback
        print(f"  NO  {nome}: {exc!r}\n{traceback.format_exc()[-700:]}", flush=True)


def scrivi(p, dati):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as fh:
        fh.write(dati)
    return p


def leggi(p):
    with open(p, "rb") as fh:
        return fh.read()


def main():
    app = QApplication(sys.argv)
    app.licenza = pro.crea_licenza(VERSION)
    from tkdesk import app as finestre
    from tkdesk import guida
    from tkdesk.lingua import T
    from tkdesk.passante import Passante
    from tkdesk.sessione import Motore
    app.setStyleSheet(finestre.STYLE_DESK)
    cb = QApplication.clipboard()
    esec = Esecutore(finto=True)
    host = Motore(Imp(), sorgente_factory=SorgenteFinta, esecutore=esec, centralino=CentralinoFinto(), audio=AudioFinto())
    motore = Motore(Imp(), centralino=CentralinoFinto(), esecutore=Esecutore(finto=True), audio=AudioFinto())
    win = finestre.Principale(motore.imp, motore)
    win.show()
    ev = {"appunti": [], "annunci": [], "ricevuti": [], "esiti": []}
    dai = {"permessi": None, "gruppi": True, "sempre": False}
    host.s.richiesta_accesso.connect(lambda rid, *_: host.rispondi_accesso(rid, True, dai["permessi"]))

    def testo_arrivato(k, s, altro):
        ev["appunti"].append((s, altro, len(esec.registro)))
        host.appunti_messi(k, altro["n"], True)
    host.s.appunti.connect(testo_arrivato)

    def annuncio(k, g, info):
        ev["annunci"].append(info)
        host.accetta_gruppo(k, g, dai["gruppi"], dai["sempre"])
    host.s.gruppo_in_arrivo.connect(annuncio)

    def gruppo(k, g, scopo, percorsi):
        ev["ricevuti"].append((scopo, percorsi, len(esec.registro)))
        if scopo != "scrivania":
            host.gruppo_negli_appunti(k, g, True)
    host.s.gruppo_ricevuto.connect(gruppo)
    host.s.gruppo_esito.connect(lambda *a: ev["esiti"].append(a))
    host.avvia()
    motore.avvia()
    aspetta(lambda: host.id and motore.id, "centralino")

    def collega(password=None):
        win.collega(host.id, password or host.password)
        w = list(win.sessioni.values())[-1]
        aspetta(lambda: w.aperta and host.sessioni_entrata() and host.funzioni(motore.id) == 2, "sessione aperta", 40)
        w.video.messaggio = ""
        return w

    def chiudi(w):
        prima = host.password
        w.close()
        # la monouso cambia un attimo dopo la chiusura: si aspetta quella nuova
        aspetta(lambda: not host.sessioni_entrata() and host.password != prima, "sessione chiusa e password nuova")

    def tasto(w, k, d):
        w._dal_video({"t": "k", "k": k, "d": d})

    def combo(w, *tasti):
        for k in tasti:
            tasto(w, k, 1)
        for k in reversed(tasti):
            if not (util.IS_MAC and len(k) == 1):      # il Mac non dice quando si lascia una lettera con Cmd
                tasto(w, k, 0)

    def premuti(da=0):
        return [(x[1], x[2]) for x in esec.registro[da:] if x[0] == "tasto"]

    V = [("ctrl", 1), ("v", 1), ("v", 0), ("ctrl", 0)]
    w = collega()

    def testo():
        cb.setText("Perché così è più bello €")
        gira(0.3)
        assert not ev["appunti"], "copiare qui non deve mandare niente finché non si incolla"
        da = len(esec.registro)
        combo(w, "ctrl", "v")
        aspetta(lambda: ("v", 0) in premuti(da), "Ctrl+V di là")
        s, altro, prima = ev["appunti"][-1]
        assert s == "Perché così è più bello €" and altro["n"], (s, altro)
        assert ("v", 1) not in premuti(da)[:prima - da], "il tasto V è arrivato prima del testo"
        aspetta(lambda: ("ctrl", 0) in premuti(da)[-1:], "Ctrl rilasciato")
        giu = [k for k, d in premuti(da) if d]
        assert giu[-1] == "v" and "ctrl" in giu, premuti(da)
    prova("Ctrl+V: prima arriva il testo, poi il tasto, e Ctrl non resta premuto", testo)

    def testo_lungo():
        m = QMimeData()
        m.setText("à\"" * 350_000)
        m.setHtml("<b>grassetto</b>")
        cb.setMimeData(m)
        n = len(ev["appunti"])
        combo(w, "ctrl", "v")
        aspetta(lambda: len(ev["appunti"]) > n, "testo lungo")
        assert len(ev["appunti"][-1][0]) == 700_000 and "grassetto" in ev["appunti"][-1][1]["h"]
        aspetta(lambda: not win.copia_incolla.stato(w.chiave).attesa, "conferma")
    prova("testo lungo e formattato", testo_lungo)

    def di_la():
        # chi controlla copia di là: arriva qui, e Ctrl+V di là non rimanda indietro niente
        cb.setText("vecchio")
        combo(w, "ctrl", "c")
        n, da = len(ev["appunti"]), len(esec.registro)
        combo(w, "ctrl", "v")           # subito, prima che il contenuto sia arrivato
        aspetta(lambda: premuti(da)[-4:] == V, "Ctrl+V passa subito")
        assert len(ev["appunti"]) == n, "il «vecchio» di qui non deve sostituire quello copiato di là"
        assert host.comandato_da_poco(motore.id)
        host.manda_appunti(motore.id, "copiato di là", "<i>copiato di là</i>", 7)
        aspetta(lambda: cb.text() == "copiato di là", "testo copiato di là negli appunti di qui")
        assert "<i>" in cb.mimeData().html()
        gira(0.3)
        win.copia_incolla.stato(w.chiave).copiato_di_la = -1e9
        da = len(esec.registro)
        combo(w, "ctrl", "v")
        aspetta(lambda: premuti(da)[-4:] == V, "Ctrl+V")
        assert len(ev["appunti"]) == n
        cb.setText("nuovo di qui")      # copiato qui dopo: adesso vale questo
        combo(w, "ctrl", "v")
        aspetta(lambda: len(ev["appunti"]) == n + 1, "il testo nuovo parte")
        assert ev["appunti"][-1][0] == "nuovo di qui"
        gira(0.3)
    prova("copiare di là e incollare di qua, di là e di nuovo da qui", di_la)

    def destro():
        cb.setText("col tasto destro")
        gira(0.1)
        n = len(ev["appunti"])
        w._dal_video({"t": "mb", "b": "r", "d": 1, "x": .5, "y": .5})
        w._dal_video({"t": "mb", "b": "r", "d": 0, "x": .5, "y": .5})
        aspetta(lambda: len(ev["appunti"]) == n + 1, "testo col tasto destro")
        assert ev["appunti"][-1][0] == "col tasto destro"
    prova("tasto destro: il testo è già di là quando si sceglie «Incolla»", destro)

    base = tempfile.mkdtemp(prefix="tkdesk-da-")
    grande = os.urandom(3_000_000)
    scrivi(os.path.join(base, "Foto è belle", "sotto", "grande.bin"), grande)
    scrivi(os.path.join(base, "Foto è belle", "vuoto.txt"), b"")
    os.makedirs(os.path.join(base, "Foto è belle", "cartella vuota"))
    singolo = scrivi(os.path.join(base, "nota.txt"), b"ciao")

    def file():
        m = QMimeData()
        m.setUrls([QUrl.fromLocalFile(os.path.join(base, "Foto è belle")), QUrl.fromLocalFile(singolo)])
        cb.setMimeData(m)
        gira(0.1)
        da = len(esec.registro)
        combo(w, "ctrl", "v")
        aspetta(lambda: ev["ricevuti"], "file arrivati")
        aspetta(lambda: ("v", 1) in premuti(da), "Ctrl+V dopo i file")
        scopo, percorsi, prima = ev["ricevuti"][-1]
        assert scopo == "appunti" and [os.path.basename(p) for p in percorsi] == ["Foto è belle", "nota.txt"], percorsi
        assert ("v", 1) not in premuti(da)[:prima - da]
        assert leggi(os.path.join(percorsi[0], "sotto", "grande.bin")) == grande and leggi(percorsi[1]) == b"ciao"
        assert os.path.isdir(os.path.join(percorsi[0], "cartella vuota"))
        assert os.path.getsize(os.path.join(percorsi[0], "vuoto.txt")) == 0
        if util.IS_WIN:
            assert b"ZoneId=3" in leggi(os.path.join(percorsi[0], "sotto", "grande.bin") + ":Zone.Identifier")
        assert ev["annunci"][-1]["quanti"] == 3 and ev["annunci"][-1]["nomi"] == ["Foto è belle", "nota.txt"]
        n, da = len(ev["ricevuti"]), len(esec.registro)
        gira(0.2)
        combo(w, "ctrl", "v")          # incollati in un'altra cartella: non viaggiano di nuovo
        aspetta(lambda: premuti(da)[-4:] == V, "secondo Ctrl+V")
        assert len(ev["ricevuti"]) == n
    prova("file e cartelle copiati qui e incollati di là (una volta sola)", file)

    def file_di_la():
        combo(w, "ctrl", "c")
        host.manda_gruppo(motore.id, [singolo], "appunti")
        aspetta(lambda: cb.mimeData().hasUrls() and cb.mimeData().hasFormat(appunti.MARCA), "file copiati di là")
        p = cb.mimeData().urls()[0].toLocalFile()
        assert leggi(p) == b"ciao" and os.path.normcase(p) != os.path.normcase(singolo), p
        aspetta(lambda: ev["esiti"] and ev["esiti"][-1][3], "conferma a chi manda")
        win.copia_incolla.stato(w.chiave).copiato_di_la = -1e9
    prova("file copiati di là: pronti da incollare qui", file_di_la)

    def immagine():
        img = QImage(300, 200, QImage.Format.Format_RGB32)
        img.fill(QColor("#059669"))
        cb.setImage(img)
        gira(0.1)
        combo(w, "ctrl", "v")
        r = aspetta(lambda: ev["ricevuti"][-1][0] == "immagine" and ev["ricevuti"][-1], "immagine")
        arrivata = QImage(r[1][0])
        assert arrivata.width() == 300 and arrivata.pixelColor(5, 5).name() == "#059669"
        aspetta(lambda: not win.copia_incolla.stato(w.chiave).attesa, "conferma")
    prova("immagine copiata (schermata) incollata di là", immagine)

    def cartella():
        win.manda_file(w.chiave, [os.path.join(base, "Foto è belle")])
        aspetta(lambda: os.path.isdir(os.path.join(RICEVUTI, "Foto è belle")), "cartella sulla Scrivania")
        assert leggi(os.path.join(RICEVUTI, "Foto è belle", "sotto", "grande.bin")) == grande
        aspetta(lambda: T("Arrivati: sono sulla Scrivania dell'altro computer.") in w.stato.text(), "avviso a chi manda")
        dai["gruppi"] = False
        win.manda_file(w.chiave, [singolo, os.path.join(base, "Foto è belle")])
        aspetta(lambda: T("rifiutato") in w.stato.text(), "rifiuto detto a chi manda")
        assert not os.path.exists(os.path.join(RICEVUTI, "nota.txt"))
        dai["gruppi"] = True
    prova("«Invia cartella»: sulla Scrivania se accettata, niente se rifiutata", cartella)

    def permessi():
        host.consenti(motore.id, "appunti", False)
        aspetta(lambda: T("copia e incolla") in w.stato.text(), "chi controlla lo sa")
        assert not w.b_incolla.isEnabled()
        n = len(ev["appunti"])
        motore.manda(w.chiave, {"t": "appunti", "s": "di nascosto"})     # anche forzando
        host.consenti(motore.id, "file", False)
        motore.manda(w.chiave, {"t": "gruppo", "g": "12345678", "scopo": "scrivania", "n": 1, "size": 1, "nomi": ["x"]})
        a = len(ev["annunci"])
        host.consenti(motore.id, "comandi", False)
        gira(0.5)
        da = len(esec.registro)
        tasto(w, "f5", 1)
        motore.manda(w.chiave, {"t": "mm", "x": .1, "y": .1})
        gira(0.5)
        assert len(ev["appunti"]) == n and len(ev["annunci"]) == a and len(esec.registro) == da, esec.registro[da:]
        for k in ("comandi", "appunti", "file"):
            host.consenti(motore.id, k, True)
        aspetta(lambda: w.b_incolla.isEnabled() and T("Chi è davanti ora permette mouse e tastiera, copia e incolla e file.") in w.stato.text(), "permessi ridati")
    prova("permessi tolti e ridati da chi è davanti: valgono anche se l'altro insiste", permessi)

    def manomessi():
        c = tempfile.mkdtemp()
        for rel in ("../../fuori.txt", "..\\..\\fuori.txt", "C:\\Windows\\x.dll", "/etc/passwd", "a/../../b"):
            p = os.path.realpath(gruppi.percorso_sicuro(c, rel))
            assert p.startswith(os.path.realpath(c) + os.sep), (rel, p)
        sess = host._entrate[motore.id]
        for cattivo in ([{"n": 1, "size": 5}, {"p": "a.txt", "id": "abcdefgh", "size": 5}, b"abcdefgh123456789"],):
            host.loop.call_soon_threadsafe(host._messaggio_gruppo, sess,
                                           {"t": "gruppo", "g": "zzzz", "scopo": "immagine", "nomi": ["a.txt"], **cattivo[0]})
            aspetta(lambda: sess.gruppi_in.get("zzzz", {}).get("cartella"), "gruppo aperto")
            dove = sess.gruppi_in["zzzz"]["cartella"]
            host.loop.call_soon_threadsafe(host._messaggio_gruppo, sess, {"t": "gv", "g": "zzzz", **cattivo[1]})
            host.loop.call_soon_threadsafe(host._pezzo_file, sess, cattivo[2])
            aspetta(lambda: "zzzz" not in sess.gruppi_in and not os.path.exists(dove), "gruppo troppo lungo buttato")
    prova("percorsi che escono dalla cartella e più byte del dichiarato", manomessi)

    def alt_tab():
        tasto(w, "alt", 1)
        da = len(esec.registro)
        w.video.lasciato.emit()
        aspetta(lambda: ("alt", 0) in premuti(da), "Alt rilasciato")
    prova("passando a un altro programma i tasti non restano premuti di là", alt_tab)

    def non_presidiato():
        chiudi(w)
        host.imposta_password_fissa("Ufficio-2026!")
        w2 = collega("Ufficio-2026!")
        n = len(ev["annunci"])
        win.manda_file(w2.chiave, [singolo])
        aspetta(lambda: os.path.exists(os.path.join(RICEVUTI, "nota.txt")), "file senza conferma")
        win.manda_file(w2.chiave, [singolo, os.path.join(base, "Foto è belle")])
        aspetta(lambda: os.path.exists(os.path.join(RICEVUTI, "nota (2).txt")), "gruppo senza conferma")
        assert len(ev["annunci"]) == n
        chiudi(w2)
        host.imposta_password_fissa("")
    prova("accesso non presidiato: i file arrivano anche se davanti non c'è nessuno", non_presidiato)

    def vietato():
        dai["permessi"] = {"comandi": False, "appunti": False, "file": True}
        w3 = collega()
        aspetta(lambda: T("mouse e tastiera") + ", " + T("copia e incolla") in w3.stato.text(), "permessi dall'inizio")
        da = len(esec.registro)
        motore.manda(w3.chiave, {"t": "mm", "x": .1, "y": .1})
        gira(0.4)
        assert len(esec.registro) == da
        chiudi(w3)
    prova("permessi scelti nella finestra «Accetta»", vietato)

    def passante():
        chiamate, qui = [], {"p": (10, 10)}
        vera, util.clic_attraverso = util.clic_attraverso, lambda w, si: chiamate.append((w, si))
        try:
            ps = Passante(lambda: qui["p"])
            ps.accendi()
            b = win.barra
            b.mostra("Questo computer è controllato da prova")
            assert b.property("tk_nascosta"), "la barra non è nello schermo trasmesso"
            import threading
            t = threading.Thread(target=ps.prima, args=((500, 5),))
            t.start()
            qui["p"] = (500, 5)
            aspetta(lambda: not t.is_alive(), "il clic aspetta la finestra")
            assert ps.attivo and (b, True) in chiamate and (win, True) not in chiamate, chiamate
            qui["p"] = (300, 300)                     # il mouse lo muove chi è davanti
            aspetta(lambda: not ps.attivo, "barra di nuovo cliccabile", 1)
            assert chiamate[-1] == (b, False)
            ps.prima((500, 5))
            assert not ps.attivo, "chi è davanti ha la precedenza"
            ps._locale_fino = 0
            fatti = []      # Mac: il primo comando aspetta il cambio e quelli dopo restano in ordine
            for n in range(3):
                ps.esegui(lambda n=n: fatti.append(n), (500, 5), mouse=n < 2)
            assert ps.attivo and not fatti, fatti
            aspetta(lambda: fatti == [0, 1, 2], "comandi in ordine dopo il cambio", 2)
            ps.esegui(lambda: fatti.append(3), (500, 5))
            assert fatti[-1] == 3, "già attraversabili: subito"
            ps.spegni()
            b.hide()
        finally:
            util.clic_attraverso = vera
    prova("i clic da lontano attraversano la barra, quelli di chi è davanti no", passante)

    def guide():
        util.mac_permessi, vero = lambda chiedi=False: stato["ora"], util.mac_permessi
        stato = {"ora": (False, False)}
        try:
            d = guida.PermessiMac(win, False, False, durante=True)
            d.show()
            gira(0.2)
            (_, _, acc), (_, _, sch) = d.schede["accessibilita"], d.schede["schermo"]
            assert acc.isVisible() and not sch.isVisible() and not d.isModal(), "un permesso alla volta"
            stato["ora"] = (False, True)
            aspetta(lambda: sch.isVisible() and not acc.isVisible(), "passa da sola al secondo", 4)
            assert T("TUTTO OK") in d.schede["accessibilita"][0].text() and d.b_riapri.isVisible()
            stato["ora"] = (True, True)
            aspetta(lambda: not d.isVisible(), "finiti i permessi si chiude", 6)
        finally:
            util.mac_permessi = vero
        for g in (guida.AppuntiMac(win), guida.AmministratoreWindows(win), guida.CondivisioneLinux(win)):
            g.show()
            gira(0.1)
            assert g.isVisible()
            g.accept()
    prova("guide passo passo sui permessi: si aggiornano da sole", guide)

    host.ferma()
    motore.ferma()
    print("TUTTO OK" if not FALLITI else f"FALLITE: {FALLITI}", flush=True)
    codice = 1 if FALLITI else 0
    if sys.platform == "win32":      # vedi test_finestre.py
        import ctypes
        k32 = ctypes.windll.kernel32
        k32.GetCurrentProcess.restype = ctypes.c_void_p
        k32.TerminateProcess.argtypes = [ctypes.c_void_p, ctypes.c_uint]
        k32.TerminateProcess(k32.GetCurrentProcess(), codice)
    os._exit(codice)


if __name__ == "__main__":
    main()
