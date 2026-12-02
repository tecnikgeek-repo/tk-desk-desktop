"""Una sola tk-desk aperta per ogni cartella dei dati.

Due copie con lo stesso ID si rubano i messaggi del centralino (chi legge per primo li cancella): la risposta finiva
alla copia sbagliata e compariva «Password sbagliata» anche con la password giusta.
Il blocco è del sistema operativo: se il programma si chiude male si libera da solo.
"""
# Copyright (C) 2026 Pietro De Filippis (TecnikGeek) — AGPL-3.0-or-later, vedi COPYING
import os
import time

PRESA, GIA_APERTA, NON_RISPONDE = "presa", "gia-aperta", "non-risponde"


class CopiaUnica:
    def __init__(self, cartella):
        self._blocco = os.path.join(cartella, "aperto.lock")
        self._richiesta = os.path.join(cartella, "mostra.richiesta")
        self._fh = None

    def _prova(self):
        """Vero se il blocco è nostro. OSError solo se il file non si può creare."""
        fh = open(self._blocco, "a+b")
        try:
            fh.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            fh.close()
            return False
        self._fh = fh
        return True

    def _togli_richiesta(self):
        try:
            os.remove(self._richiesta)
            return True
        except OSError:
            return False

    def prendi(self, mostra=True, attesa=12.0):
        """PRESA: si può partire. GIA_APERTA: la copia aperta ha ricevuto la richiesta di mostrarsi.
        NON_RISPONDE: c'è ma è ferma. Si aspetta `attesa` secondi perché dopo un aggiornamento o «Riapri» la copia
        di prima può essere ancora in chiusura."""
        try:
            if self._prova():
                self._togli_richiesta()
                return PRESA
            if mostra:
                with open(self._richiesta, "w", encoding="ascii"):
                    pass
        except OSError:
            return PRESA     # cartella non scrivibile: meglio partire che restare chiusi
        fine = time.monotonic() + attesa
        while time.monotonic() < fine:
            time.sleep(0.2)
            try:
                if self._prova():
                    self._togli_richiesta()
                    return PRESA
            except OSError:
                pass
            if mostra and not os.path.exists(self._richiesta):
                return GIA_APERTA
        self._togli_richiesta()
        return NON_RISPONDE if mostra else GIA_APERTA

    def chiesto_di_mostrare(self):
        """Dalla copia aperta: un'altra copia ha chiesto di portare davanti la finestra?"""
        return os.path.exists(self._richiesta) and self._togli_richiesta()

    def lascia(self):
        if self._fh is not None:
            self._fh.close()
            self._fh = None
