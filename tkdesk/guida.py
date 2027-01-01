"""Guide passo passo per chi è davanti al computer controllato, quando manca un permesso del sistema.

Restano in primo piano senza bloccare il resto («Termina» si può sempre premere), e si aggiornano da sole: appena un
permesso è concesso il passo diventa verde. Compaiono anche nello schermo trasmesso: chi aiuta può dire cosa premere.
"""
# Copyright (C) 2026 Pietro De Filippis (TecnikGeek) — AGPL-3.0-or-later, vedi COPYING
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from tkdesk import util
from tkdesk.kit import ACCENT, TkDialog, ic, render_icon, text_btn
from tkdesk.lingua import T
from tkdesk.store import da_store


class DisegnoInterruttore(QWidget):
    """Com'è fatta la riga da accendere nelle Impostazioni: icona, tk-desk, interruttore e freccia."""

    def __init__(self, titolo, sopra=T("Privacy e sicurezza")):
        super().__init__()
        self.titolo, self.sopra = titolo, sopra
        self.setFixedHeight(104)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = self.width()
        p.setPen(QPen(QColor("#cbd5e1"), 1))
        p.setBrush(QColor("#f8fafc"))
        p.drawRoundedRect(QRectF(.5, .5, w - 1, 103), 10, 10)
        p.setPen(Qt.PenStyle.NoPen)
        for i, c in enumerate(("#ff5f57", "#febc2e", "#28c840")):
            p.setBrush(QColor(c))
            p.drawEllipse(QPointF(16 + i * 14, 15), 4.5, 4.5)
        f = QFont(self.font())
        f.setPixelSize(12)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor("#334155"))
        p.drawText(QRectF(64, 4, w - 76, 22), Qt.AlignmentFlag.AlignVCenter, f"{self.sopra}  ›  {self.titolo}")
        p.setPen(QPen(QColor("#e2e8f0"), 1))
        p.setBrush(QColor("#ffffff"))
        p.drawRoundedRect(QRectF(12, 34, w - 24, 56), 9, 9)
        p.drawPixmap(QRectF(24, 46, 32, 32).toRect(), render_icon(64))
        f.setPixelSize(14)
        p.setFont(f)
        p.setPen(QColor("#0f172a"))
        p.drawText(QRectF(68, 34, 150, 56), Qt.AlignmentFlag.AlignVCenter, "tk-desk")
        x = w - 72
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#34c759"))
        p.drawRoundedRect(QRectF(x, 50, 42, 24), 12, 12)
        p.setBrush(QColor("#ffffff"))
        p.drawEllipse(QPointF(x + 30, 62), 10, 10)
        p.setPen(QPen(QColor(ACCENT), 3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawLine(QPointF(x - 66, 62), QPointF(x - 12, 62))
        punta = QPainterPath(QPointF(x - 20, 54))
        punta.lineTo(x - 11, 62)
        punta.lineTo(x - 20, 70)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(punta)
        p.end()


class Guida(TkDialog):
    """Base: finestra non modale, in primo piano, con passi numerati."""
    nella_cattura = True      # chi aiuta deve vederla (kit.TkDialog.showEvent)

    def __init__(self, titolo, sotto, largo=520):
        super().__init__(None, largo)
        self.setModal(False)
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.head(ic("alert", "#fbbf24", 40).pixmap(44, 44), titolo, sotto)

    def passo(self, numero, testo, dove=None):
        riga = QHBoxLayout()
        riga.setSpacing(12)
        n = QLabel(str(numero))
        n.setFixedSize(28, 28)
        n.setAlignment(Qt.AlignmentFlag.AlignCenter)
        n.setStyleSheet(f"background:{ACCENT}; color:#fff; border-radius:14px; font-size:14px; font-weight:800;")
        riga.addWidget(n, 0, Qt.AlignmentFlag.AlignTop)
        lab = QLabel(testo)
        lab.setWordWrap(True)
        lab.setStyleSheet("font-size:14px; color:#e2e8f0;")
        riga.addWidget(lab, 1)
        (dove if dove is not None else self.body).addLayout(riga)
        return lab

    def scheda(self, titolo):
        card = QFrame(objectName="acard")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(16, 14, 16, 14)
        cl.setSpacing(10)
        t = QLabel(titolo, objectName="atitle")
        cl.addWidget(t)
        self.body.addWidget(card)
        return card, cl, t

    def pulsanti(self, *bottoni):
        riga = QHBoxLayout()
        riga.addStretch(1)
        for b in bottoni:
            riga.addWidget(b)
        self.body.addLayout(riga)
        # pulsanti che non ci stanno (sono quattro, o in altre lingue più lunghi): la finestra si allarga quanto serve
        serve = 52 + sum(b.sizeHint().width() + 18 for b in bottoni)
        if serve > self.card.width():
            self.card.setFixedWidth(serve)


def chiudi_e_riapri(win):
    """Dopo riavvia(): chiude questa copia, quella nuova aspetta che abbia finito."""
    win.uscita = True
    QTimer.singleShot(300, win.close)


class PermessiMac(Guida):
    """Mac: un permesso alla volta. Accessibilità vale subito; Registrazione schermo solo dopo aver riaperto tk-desk.
    Da Impostazioni si apre anche con i permessi già concessi (`tutte`)."""

    VOCI = (("accessibilita", T("Accessibilità"), T("MOUSE E TASTIERA"),
             T("Senza questo permesso chi ti aiuta vede lo schermo ma non può cliccare, scrivere o incollare.")),
            ("schermo", T("Registrazione schermo"), T("VEDERE LO SCHERMO"),
             T("Senza questo permesso chi ti aiuta vede solo lo sfondo della scrivania. Sui Mac più nuovi la voce si "
               "chiama «Registrazione schermo e audio di sistema».")))

    def __init__(self, win, schermo, accesso, tutte=False, durante=False):
        super().__init__(T("Il Mac chiede il tuo permesso") if not (schermo and accesso) else T("Permessi del Mac"),
                         T("Si danno una volta sola e servono solo per farti aiutare: per controllare un altro computer no."))
        self.win, self.durante, self.mai = win, durante, False
        self.stati = {"accessibilita": accesso, "schermo": schermo}
        self.chiesto = set()
        self.schede = {}
        for quale, nome, titolo, perche in self.VOCI:
            if self.stati[quale] and not tutte:
                continue
            card, cl, t = self.scheda(titolo)
            dentro = QWidget()
            d = QVBoxLayout(dentro)
            d.setContentsMargins(0, 0, 0, 0)
            d.setSpacing(10)
            lab = QLabel(perche)
            lab.setObjectName("asub")
            lab.setWordWrap(True)
            d.addWidget(lab)
            self.passo(1, T("Premi il pulsante verde qui sotto: si aprono le Impostazioni del Mac nel punto giusto."), d)
            d.addWidget(text_btn("gear", T("Apri «{0}»", nome), lambda _=False, q=quale: self._apri(q), "#fff", "accent"))
            self.passo(2, T("Cerca tk-desk nell'elenco e accendi il suo interruttore. Se non c'è, premi «+» sotto "
                            "l'elenco e scegli tk-desk dalla cartella Applicazioni."), d)
            d.addWidget(DisegnoInterruttore(nome))
            self.passo(3, T("Conferma con la password del Mac o con il dito sul Touch ID.") + (
                T(" Se il Mac propone «Esci e riapri», accetta.") if quale == "schermo" else
                T(" Torna qui: questa casella diventa verde da sola.")), d)
            cl.addWidget(dentro)
            self.schede[quale] = (t, titolo, dentro)
        self.b_riapri = text_btn("refresh", T("Riapri tk-desk"), self._riapri, "#fff", "accent")
        self.nota = QLabel("")
        self.nota.setWordWrap(True)
        self.nota.setStyleSheet("background:#fef3c7; color:#92400e; border-radius:10px; padding:8px 10px; "
                                "font-size:13px; font-weight:700;")
        self.body.addWidget(self.nota)
        aiuto = QLabel(T("L'interruttore è già acceso ma qui non cambia niente? Succede dopo un aggiornamento: premi "
                         "«Ripristina i permessi» e riaccendilo."))
        aiuto.setObjectName("asub")
        aiuto.setWordWrap(True)
        self.body.addWidget(aiuto)
        self.err = QLabel("", objectName="err")
        self.err.setWordWrap(True)
        self.err.hide()
        self.body.addWidget(self.err)
        altri = [text_btn("", T("Ripristina i permessi"), self._ripristina, "#fff", "ghost")]
        if not tutte and not durante:
            altri.append(text_btn("", T("Non chiedere più"), self._mai, "#fff", "ghost"))
        self.pulsanti(*altri, text_btn("", T("Chiudi") if tutte or durante else T("Più tardi"), self.accept, "#fff", "ghost"),
                      self.b_riapri)
        self._aggiorna()
        self._timer = QTimer(self, interval=1000, timeout=self._guarda)
        self._timer.start()

    def _apri(self, quale):
        # la richiesta del sistema mette tk-desk nell'elenco: senza, l'interruttore da accendere non ci sarebbe
        if quale not in self.chiesto:
            self.chiesto.add(quale)
            util.mac_chiedi_permesso(quale)
        util.apri_impostazioni_mac(quale)

    def _guarda(self):
        schermo, accesso = util.mac_permessi()
        nuovi = {"accessibilita": accesso, "schermo": schermo}
        if nuovi != self.stati:
            self.stati = nuovi
            self._aggiorna()
            self.win.permessi_cambiati()
            if all(nuovi.values()) and self.durante:
                QTimer.singleShot(2500, self.accept)

    def _aggiorna(self):
        primo = True
        for quale, (t, titolo, dentro) in self.schede.items():
            ok = self.stati[quale]
            t.setText(titolo + ("  ·  " + T("TUTTO OK") if ok else ""))
            dentro.setVisible(not ok and primo)      # un passo alla volta: il secondo si apre finito il primo
            if not ok:
                primo = False
        manca = not self.stati["schermo"]
        self.b_riapri.setVisible(manca)
        self.nota.setVisible(manca and (self.stati["accessibilita"] or "accessibilita" not in self.schede))
        self.nota.setText(T("«Registrazione schermo» vale solo dopo aver riaperto tk-desk: quando l'hai accesa premi "
                            "«Riapri tk-desk».") + (T(" Il collegamento si chiude: detta a chi ti aiuta la password nuova "
                                                   "(l'ID resta lo stesso).") if self.durante else ""))

    def _mai(self):
        self.win.settings.setValue("permessi_mai", True)
        self.accept()

    def _riapri(self):
        util.riavvia()
        self.accept()
        chiudi_e_riapri(self.win)

    def _ripristina(self):
        errore = util.mac_ripristina_permessi()
        self.chiesto.clear()
        self.err.setText(T("Non sono riuscito a togliere le voci vecchie: toglile tu con «−» nelle Impostazioni. ")
                         + errore if errore else T("Fatto: ora ripeti i passi qui sopra."))
        self.err.show()
        self._guarda()


class AppuntiMac(Guida):
    def __init__(self, win):
        super().__init__(T("Copia e incolla: serve un permesso"),
                         T("Chi ti aiuta ha copiato qualcosa su questo Mac, ma il Mac non lo lascia leggere a tk-desk."))
        _, cl, _ = self.scheda(T("INCOLLA DA ALTRE APP"))
        self.passo(1, T("Se compare la domanda del Mac «tk-desk vuole incollare…», premi «Consenti»."), cl)
        self.passo(2, T("Per non farla più comparire premi il pulsante verde e scegli la voce «Incolla da altre app»."), cl)
        cl.addWidget(text_btn("gear", T("Apri «Privacy e sicurezza»"), lambda: util.apri_impostazioni_mac("privacy"),
                              "#fff", "accent"))
        self.passo(3, T("Accanto a tk-desk scegli «Consenti», poi fai ripetere la copia."), cl)
        self.pulsanti(text_btn("", T("Chiudi"), self.accept, "#fff", "ghost"))


class AmministratoreWindows(Guida):
    def __init__(self, win):
        super().__init__(T("Qui chi ti aiuta non può cliccare"),
                         T("Il programma in primo piano è aperto come amministratore e Windows lo protegge dai comandi "
                           "a distanza."))
        self.win = win
        _, cl, _ = self.scheda(T("IL MODO PIÙ VELOCE"))
        self.passo(1, T("Fai tu i clic in quel programma, con il tuo mouse: chi ti aiuta vede lo schermo e ti dice dove."), cl)
        if da_store():      # la versione del Microsoft Store non si può aprire come amministratore
            self.pulsanti(text_btn("", T("Chiudi"), self.accept, "#fff", "ghost"))
            return
        _, c2, _ = self.scheda(T("SE DEVE FARLO CHI TI AIUTA"))
        self.passo(1, T("Premi «Riapri come amministratore» qui sotto."), c2)
        self.passo(2, T("Windows chiede «Vuoi consentire a questa app di apportare modifiche?»: premi «Sì»."), c2)
        self.passo(3, T("Il collegamento si chiude. Detta a chi ti aiuta la password nuova (l'ID resta lo stesso) e "
                        "premi di nuovo «Accetta»."), c2)
        self.err = QLabel("", objectName="err")
        self.err.setWordWrap(True)
        self.err.hide()
        self.body.addWidget(self.err)
        self.pulsanti(text_btn("", T("Chiudi"), self.accept, "#fff", "ghost"),
                      text_btn("lock", T("Riapri come amministratore"), self._riapri, "#fff", "accent"))

    def _riapri(self):
        if util.riavvia_amministratore():
            self.accept()
            chiudi_e_riapri(self.win)
        else:
            self.err.setText(T("Windows non ha dato il permesso: premi di nuovo il pulsante e poi «Sì»."))
            self.err.show()


class CondivisioneLinux(Guida):
    """Linux con Wayland: lo schermo e i comandi li concede la finestra del sistema. Sparisce quando è fatto."""

    def __init__(self, win):
        super().__init__(T("Linux chiede il tuo permesso"),
                         T("Il sistema sta per mostrare (o mostra già) la sua finestra per condividere lo schermo."))
        _, cl, _ = self.scheda(T("COSA PREMERE"))
        self.passo(1, T("Nella finestra del sistema scegli lo schermo da mostrare."), cl)
        self.passo(2, T("Accendi «Consenti interazione remota»: senza, chi ti aiuta vede ma non può usare mouse e tastiera."), cl)
        self.passo(3, T("Premi «Condividi»."), cl)
        self.pulsanti(text_btn("", T("Chiudi"), self.accept, "#fff", "ghost"))
        self._timer = QTimer(self, interval=500, timeout=self._guarda)
        self._timer.start()

    def _guarda(self):
        from tkdesk.portale import portale_attivo
        p = portale_attivo()
        if p is not None and p.pronto and p.remoto:
            self.accept()
