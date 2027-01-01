"""Clic che attraversano le finestre di tk-desk sul computer controllato.

La barra «sei controllato», la chat e le domande di tk-desk non compaiono nello schermo trasmesso: chi controlla non
le vede, ma i suoi clic ci finivano sopra (tutta la parte alta al centro dello schermo sembrava «morta») e poteva
premere alla cieca un «Accetta» destinato a chi è davanti. Mentre il mouse lo muove chi controlla quelle finestre
lasciano passare i clic; appena il mouse lo muove chi è davanti tornano normali.
"""
# Copyright (C) 2026 Pietro De Filippis (TecnikGeek) — AGPL-3.0-or-later, vedi COPYING
import threading
import time
from collections import deque

from PySide6.QtCore import QObject, Qt, QThread, QTimer, Signal
from PySide6.QtWidgets import QApplication

from tkdesk import util

# secondi senza mouse da lontano: le finestre tornano normali. Il Mac applica il cambio con un attimo di ritardo e il
# primo clic dopo una pausa finirebbe ancora sulla barra: lì tornano normali solo quando si muove chi è davanti
CODA_REMOTO = 3600 if util.IS_MAC else 1.5
ATTESA_MAC = 80        # millisecondi: il Mac applica il cambio solo quando il programma torna al suo ciclo
DIRITTO_LOCALE = 1.5   # chi è davanti ha mosso il mouse: per questo tempo le finestre restano sue
SCARTO = 4             # pixel di differenza tollerati tra dove è stato messo il mouse e dove lo si legge


class Passante(QObject):
    _chiedi = Signal(bool)

    def __init__(self, leggi_puntatore=None):
        super().__init__()
        if leggi_puntatore is None:
            from tkdesk.schermo import posizione_puntatore
            leggi_puntatore = posizione_puntatore
        self._leggi = leggi_puntatore
        self.attivo = False            # adesso i clic attraversano
        self._recenti = deque(maxlen=12)
        self._remoto_fino = 0.0
        self._locale_fino = 0.0
        self._ultima_pos = None
        self._fatto = threading.Event()
        self._toccate = []             # finestre rese attraversabili
        self._fila = []                # Mac: comandi che aspettano il cambio
        self._chiedi.connect(self._applica, Qt.ConnectionType.QueuedConnection)
        self._timer = QTimer(self, interval=100, timeout=self._controlla)

    def accendi(self):
        """Comincia un controllo in entrata."""
        self._ultima_pos = self._leggi()
        self._timer.start()
        util.PASSANTE = self

    def spegni(self):
        self._timer.stop()
        self._remoto_fino = self._locale_fino = 0.0
        self._recenti.clear()
        self._applica(False)
        util.PASSANTE = None

    def prima(self, punto=None):
        """Subito prima di un comando del mouse da lontano, da qualsiasi thread: torna quando le finestre lasciano
        passare (al massimo un quarto di secondo), così anche un clic improvviso arriva a quello che c'è sotto."""
        ora = time.monotonic()
        if punto is not None:
            self._recenti.append(punto)
        if ora < self._locale_fino:
            return
        self._remoto_fino = ora + CODA_REMOTO
        if self.attivo:
            return
        if QThread.currentThread() is self.thread():
            self._applica(True)
            return
        self._fatto.clear()
        self._chiedi.emit(True)
        self._fatto.wait(0.25)

    def esegui(self, fai, punto=None, mouse=True):
        """Mac (comandi dal thread della finestra): come prima() e poi il comando `fai`. Se le finestre hanno appena
        cominciato a lasciar passare, questo comando e quelli che arrivano intanto aspettano un attimo, in ordine."""
        if self._fila:
            self._fila.append((fai, punto))
            return
        era = self.attivo
        if mouse:
            self.prima(punto)
        if self.attivo and not era:
            self._fila.append((fai, punto))
            QTimer.singleShot(ATTESA_MAC, self._svuota_fila)
        else:
            fai()

    def _svuota_fila(self):
        fila, self._fila = self._fila, []
        for fai, punto in fila:
            if punto is not None:
                self._recenti.append(punto)
            fai()

    def _controlla(self):
        ora = time.monotonic()
        pos = self._leggi()
        if pos is not None:
            mossa = self._ultima_pos is not None and self._lontani(pos, self._ultima_pos)
            if mossa and not any(not self._lontani(pos, q) for q in list(self._recenti)):
                self._locale_fino = ora + DIRITTO_LOCALE
            self._ultima_pos = pos
        if self.attivo and (ora >= self._remoto_fino or ora < self._locale_fino):
            self._applica(False)

    @staticmethod
    def _lontani(a, b):
        return abs(a[0] - b[0]) > SCARTO or abs(a[1] - b[1]) > SCARTO

    def _applica(self, si):
        try:
            if si:
                for w in QApplication.topLevelWidgets():
                    self.aggiungi(w)
            else:
                toccate, self._toccate = self._toccate, []
                for w in toccate:
                    try:
                        util.clic_attraverso(w, False)
                    except RuntimeError:      # finestra già distrutta
                        pass
            self.attivo = si
        finally:
            self._fatto.set()

    def aggiungi(self, w):
        try:
            if w.property("tk_nascosta") and w.isVisible() and w not in self._toccate:
                util.clic_attraverso(w, True)
                self._toccate.append(w)
        except RuntimeError:
            pass
