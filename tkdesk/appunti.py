"""Copia e incolla tra i due computer: testo (anche formattato), immagini, file e cartelle.

Chi CONTROLLA: i suoi appunti partono solo quando incolla nella finestra della sessione. Con Ctrl+V prima passa il
contenuto, poi, quando l'altro computer dice che è pronto, il tasto; così non si incolla mai la roba di prima.
Chi è CONTROLLATO: parte solo quello che viene copiato subito dopo un clic o un tasto di chi controlla.
«nuovo_di» di ogni sessione dice da che parte sta la cosa copiata per ultima: se è già di là, Ctrl+V passa e basta
(copiare un file da una cartella all'altra dello stesso computer non lo fa viaggiare due volte).
"""
# Copyright (C) 2026 Pietro De Filippis (TecnikGeek) — AGPL-3.0-or-later, vedi COPYING
import json
import os
import secrets
import time

from PySide6.QtCore import QMimeData, QObject, QTimer, QUrl
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

from tkdesk import util
from tkdesk.sessione import LIMITE_APPUNTI, LIMITE_MESSAGGIO
from tkdesk.lingua import N, T, ricevuto

MARCA = "application/x-tk-desk"       # contenuto messo da tk-desk: non si rimanda indietro
RISERVATI = ("ExcludeClipboardContentFromMonitorProcessing", "org.nspasteboard.ConcealedType",
             "x-kde-passwordManagerHint")     # i gestori di password segnano così quello che copiano
TROPPO_LUNGO = N("Il testo copiato è troppo lungo per il copia e incolla: salvalo in un file e manda quello.")
ATTESA_COPIA = 3.0                    # secondi: dopo Ctrl+C di là si aspetta quello che arriva


def leggi(mime):
    """{"tipo": "file", percorsi} · {"tipo": "testo", s, h} · {"tipo": "immagine", img} · None"""
    if mime is None:
        return None
    percorsi = _file_mac(mime)
    if percorsi:
        return {"tipo": "file", "percorsi": percorsi}
    if mime.hasUrls():
        urls = mime.urls()
        percorsi = [u.toLocalFile() for u in urls if u.isLocalFile() and os.path.exists(u.toLocalFile())]
        if percorsi and len(percorsi) == len(urls):
            return {"tipo": "file", "percorsi": percorsi}
    if mime.hasText() and mime.text():
        return {"tipo": "testo", "s": mime.text(), "h": mime.html() if mime.hasHtml() else ""}
    if mime.hasImage():
        img = QImage(mime.imageData())
        if not img.isNull():
            return {"tipo": "immagine", "img": img}
    return None


def _file_mac(mime):
    """Mac: file copiati, letti dal sistema. Il Finder e altri programmi li indicano con un riferimento interno
    (file:///.file/id=…) che Qt non sempre traduce nel percorso vero."""
    if not util.IS_MAC or QApplication.platformName() != "cocoa" or mime.hasFormat(MARCA):
        return []
    try:
        from AppKit import NSURL, NSPasteboard
        url = NSPasteboard.generalPasteboard().readObjectsForClasses_options_(
            [NSURL], {"NSPasteboardURLReadingFileURLsOnlyKey": True}) or []
        percorsi = [str((u.filePathURL() or u).path()) for u in url]
        return percorsi if all(os.path.exists(p) for p in percorsi) else []
    except Exception as exc:
        print("tk-desk: file copiati non letti:", exc)
        return []


def riservato(mime):
    return any(r in f for f in mime.formats() for r in RISERVATI)


def _metti(riempi, chiave):
    """Negli appunti, con la marca. Su Windows un altro programma può tenerli occupati un attimo: si riprova."""
    marca = f"{chiave}|{secrets.token_hex(4)}".encode()
    cb = QApplication.clipboard()
    for _ in range(4):
        m = QMimeData()
        riempi(m)
        m.setData(MARCA, marca)
        cb.setMimeData(m)
        adesso = cb.mimeData()
        if adesso is not None and bytes(adesso.data(MARCA)) == marca:
            return True
        time.sleep(0.05)
    return False


def metti_testo(s, h, chiave):
    def riempi(m):
        m.setText(s)
        if h:
            m.setHtml(h)
    return _metti(riempi, chiave)


def metti_file(percorsi, chiave):
    urls = [QUrl.fromLocalFile(p) for p in percorsi]

    def riempi(m):
        m.setUrls(urls)
        if util.IS_LINUX:       # Nautilus e simili vogliono anche il loro formato
            m.setData("x-special/gnome-copied-files", b"copy\n" + b"\n".join(bytes(u.toEncoded()) for u in urls))
    return _metti(riempi, chiave)


def metti_immagine(percorso, chiave):
    img = QImage(percorso)
    return not img.isNull() and _metti(lambda m: m.setImageData(img), chiave)


class _Stato:
    """Copia e incolla di una sessione in uscita."""

    def __init__(self):
        self.nuovo_di = "qui"
        self.copiato_di_la = -1e9     # Ctrl+C mandato, si aspetta che arrivi il contenuto
        self.mandato = -1             # numero di serie dei miei appunti già di là
        self.attesa = None            # {"n" o "g", "tasti", "scade"}: incolla in corso


class CopiaIncolla(QObject):
    def __init__(self, principale):
        super().__init__(principale)
        self.p = principale
        self.m = principale.motore
        self.serie = 0                # cambia a ogni cosa nuova copiata qui
        self.stati = {}               # chiave della sessione in uscita → _Stato
        self._n = 0
        self._conta_mac = None
        self._fine_cambio = QTimer(self, singleShot=True, interval=150, timeout=self._manda_dal_controllato)
        QApplication.clipboard().dataChanged.connect(self._cambiati)
        self._giro = QTimer(self, interval=400, timeout=self._controlla)
        self._giro.start()
        s = self.m.s
        s.appunti.connect(self._arrivato_testo)
        s.appunti_pronti.connect(lambda k, n, ok: self._pronto(k, "n", n, ok, N("l'altro computer non lo permette")))
        s.gruppo_ricevuto.connect(self._arrivato_gruppo)
        s.gruppo_esito.connect(self._esito_gruppo)

    # ───── appunti di questo computer
    def _controlla(self):
        """Mac: Qt si accorge degli appunti cambiati solo quando tk-desk è davanti. Il contatore del sistema si può
        leggere sempre, e senza che il Mac chieda il permesso. Poi: incolla rimasti senza risposta."""
        if util.IS_MAC and (self.p.sessioni or self.m.sessioni_entrata()):
            try:
                from AppKit import NSPasteboard
                n = int(NSPasteboard.generalPasteboard().changeCount())
                if self._conta_mac is not None and n != self._conta_mac:
                    self._cambiati()
                self._conta_mac = n
            except Exception:
                pass
        for k, st in list(self.stati.items()):
            if k not in self.p.sessioni:
                del self.stati[k]
            elif st.attesa and time.monotonic() > st.attesa["scade"]:
                self._pronto(k, None, None, False, N("l'altro computer non ha risposto"))

    def _cambiati(self):
        if not self.m.appunti_attivi():
            return
        entrate = [i for i in self.m.sessioni_entrata() if self.m.appunti_consentiti(i) and self.m.comandato_da_poco(i)]
        if util.IS_MAC and not entrate:
            # niente lettura inutile (il Mac potrebbe chiedere il permesso): basta sapere che sono cambiati. Quelli
            # messi da tk-desk si riconoscono perché siamo noi a possederli
            marca = self._marca() if QApplication.clipboard().ownsClipboard() else b""
        else:
            marca = self._marca()
        di_chi = marca.decode("utf-8", "replace").rsplit("|", 1)[0]
        for k in self.p.sessioni:
            if k != di_chi:
                self.stato(k).nuovo_di = "qui"
        self.serie += 1
        if not marca and entrate:
            self._fine_cambio.start()       # alcuni programmi cambiano gli appunti due o tre volte di fila

    @staticmethod
    def _marca():
        m = QApplication.clipboard().mimeData()
        return bytes(m.data(MARCA)) if m is not None and m.hasFormat(MARCA) else b""

    def _manda_dal_controllato(self):
        """Chi controlla ha copiato qualcosa su questo computer: glielo si manda."""
        mime = QApplication.clipboard().mimeData()
        if mime is None or mime.hasFormat(MARCA) or riservato(mime):
            return
        if util.mac_appunti_bloccati():
            self.p.guida_permessi("appunti")
        cosa = leggi(mime)
        for id_ in self.m.sessioni_entrata():
            if cosa and self.m.appunti_consentiti(id_) and self.m.comandato_da_poco(id_):
                if self._troppo_lungo(id_, cosa):
                    self.m.avviso(id_, TROPPO_LUNGO)
                else:
                    self._invia(id_, cosa)

    def _troppo_lungo(self, chiave, cosa):
        if cosa["tipo"] != "testo":
            return False
        if self.m.funzioni(chiave) >= 2:
            return len(cosa["s"]) > LIMITE_APPUNTI
        return len(json.dumps(cosa["s"])) > LIMITE_MESSAGGIO     # le versioni di prima non lo prendono a pezzi

    def _invia(self, chiave, cosa):
        """Manda un contenuto; ritorna ("n", numero) o ("g", gruppo) per riconoscere la conferma, None se niente."""
        if cosa["tipo"] == "testo":
            self._n += 1
            return ("n", self._n) if self.m.manda_appunti(chiave, cosa["s"], cosa["h"], self._n) else None
        if cosa["tipo"] == "immagine":
            cartella = os.path.join(util.cartella_appunti(), secrets.token_hex(6))
            os.makedirs(cartella)
            p = os.path.join(cartella, T("Immagine") + ".png")
            if not cosa["img"].save(p, "PNG"):
                return None
            return "g", self.m.manda_gruppo(chiave, [p], "immagine")
        return "g", self.m.manda_gruppo(chiave, cosa["percorsi"], "appunti")

    # ───── chi controlla
    def stato(self, chiave):
        return self.stati.setdefault(chiave, _Stato())

    def copiato(self, chiave, sicuro=True):
        """Ctrl+C / Ctrl+X (sicuro) o un clic nella sessione (dal menu «Copia» può arrivare qualcosa)."""
        self.m.copiato_di_la(chiave)
        if sicuro:
            self.stato(chiave).copiato_di_la = time.monotonic()

    def _gia_di_la(self, st):
        return st.nuovo_di == "la" or time.monotonic() - st.copiato_di_la < ATTESA_COPIA

    def incolla(self, sessione, tasti):
        """Ctrl+V nella sessione. Vero se il tasto lo manda poi questa classe, falso se deve passare adesso."""
        k, st = sessione.chiave, self.stato(sessione.chiave)
        if st.attesa:
            return True                     # premuto due volte mentre i file stanno ancora passando
        if not self.m.appunti_consentiti(k) or self._gia_di_la(st):
            return False
        cosa = leggi(QApplication.clipboard().mimeData())
        if cosa is None:
            return False
        vecchio = self.m.funzioni(k) < 2
        if self.m.info(k).get("appunti_qui") is False:
            sessione._avviso(T("Su quel computer (Linux con Wayland) il copia e incolla non passa: usa «Invia file» o la chat."))
            return False
        if vecchio and cosa["tipo"] != "testo":
            sessione._avviso(T("Per incollare file e immagini va aggiornata tk-desk sull'altro computer."))
            return True
        if self._troppo_lungo(k, cosa):
            sessione._avviso(T(TROPPO_LUNGO))
            return True
        if cosa["tipo"] != "testo" and st.mandato == self.serie:
            return False                    # già mandati: di là sono ancora negli appunti
        rif = self._invia(k, cosa)
        if rif is None:
            return False
        st.attesa = {rif[0]: rif[1], "tasti": tasti, "serie": self.serie, "tipo": cosa["tipo"],
                     "scade": time.monotonic() + (8 + len(cosa["s"]) / 20000 if cosa["tipo"] == "testo" else 4 * 3600)}
        if vecchio:
            QTimer.singleShot(300, lambda: self._pronto(k, "n", rif[1], True, ""))
        elif cosa["tipo"] == "file":
            sessione.avviso_stato(T("Mando i file copiati: li incollo appena arrivano…"))
        return True

    def prepara(self, chiave):
        """Tasto destro nella sessione: il testo (o l'immagine) copiato qui arriva prima che si scelga «Incolla»."""
        st = self.stato(chiave)
        if not self.m.appunti_consentiti(chiave) or self._gia_di_la(st) or st.attesa or st.mandato == self.serie:
            return
        cosa = leggi(QApplication.clipboard().mimeData())
        if cosa is None:
            return
        if cosa["tipo"] == "file":
            self.p.sessioni[chiave].avviso_stato(T("Per incollare di là i file copiati qui usa Ctrl+V o il tasto «Incolla»."))
            return
        if self._troppo_lungo(chiave, cosa) or cosa["tipo"] == "immagine" and self.m.funzioni(chiave) < 2:
            return
        if self._invia(chiave, cosa):
            st.mandato = self.serie

    def _pronto(self, chiave, quale, valore, ok, motivo):
        w, st = self.p.sessioni.get(chiave), self.stati.get(chiave)
        if w is None or st is None or not st.attesa or (quale and st.attesa.get(quale) != valore):
            return
        att, st.attesa = st.attesa, None
        if not ok:
            w._avviso(T("Non incollato: {0}.", ricevuto(motivo)))
            return
        if att["tipo"] != "testo":
            st.mandato = att["serie"]
            w.avviso_stato(T("Incollato sull'altro computer."))
        w.premi(att["tasti"])

    def _esito_gruppo(self, chiave, gid, scopo, ok, motivo):
        if scopo == "immagine" or scopo == "appunti":
            self._pronto(chiave, "g", gid, ok, motivo)

    # ───── quello che arriva dall'altro computer (da una parte o dall'altra)
    def _arrivato_testo(self, chiave, testo, altro):
        ok = bool(testo) and metti_testo(testo, altro.get("h", ""), chiave)
        self.m.appunti_messi(chiave, altro.get("n", 0), ok)
        if ok and chiave in self.p.sessioni:
            self.stato(chiave).nuovo_di = "la"
            self.p.sessioni[chiave].avviso_stato(T("Copiato dall'altro computer: lo puoi incollare anche qui."))

    def _arrivato_gruppo(self, chiave, gid, scopo, percorsi):
        if scopo == "scrivania" or not percorsi:
            return
        ok = metti_immagine(percorsi[0], chiave) if scopo == "immagine" else metti_file(percorsi, chiave)
        self.m.gruppo_negli_appunti(chiave, gid, ok)
        if ok and chiave in self.p.sessioni:
            self.stato(chiave).nuovo_di = "la"
            n = len(percorsi)
            self.p.sessioni[chiave].avviso_stato(
                T("L'immagine copiata di là ora si può incollare anche su questo computer.") if scopo == "immagine" else
                T("«{0}» copiato di là: ora lo puoi incollare anche su questo computer.", os.path.basename(percorsi[0]))
                if n == 1 else T("{0} elementi copiati di là: ora li puoi incollare anche su questo computer.", n))
