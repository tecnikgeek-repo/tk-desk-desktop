"""Rete lenta: mentre passa un file il collegamento non deve cadere e mouse e tastiera devono restare svelti.

Due tk-desk nello stesso processo, WebRTC vero, ma ogni pacchetto passa da una strada stretta (120 KB al secondo, 40 ms)
che mette in coda tutto quello che arriva in più, come fanno i router di casa. Prove da lanciare insieme, circa un minuto l'una:
  python tests/test_rete_lenta.py gruppo | singolo | morta | interrotta
«morta» = la rete sparisce del tutto: il collegamento deve chiudersi da solo, non restare appeso.
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_appunti as base  # noqa: E402  (prepara cartelle e percorsi)
from aioice import ice  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from tkdesk import VERSION, pro, schermo  # noqa: E402

BANDA, ANDATA = 120_000, 0.04
QUALE = sys.argv[1] if len(sys.argv) > 1 else "gruppo"
MORTA = [False]
MEGA = 5


def strada_stretta():
    """Tutto quello che esce passa in fila, alla velocità BANDA."""
    originale = ice.StunProtocol.connection_made

    def connection_made(self, transport):
        originale(self, transport)
        libero, vero = [0.0], transport.sendto

        class Stretto:
            def __getattr__(self, nome):
                return getattr(transport, nome)

            def sendto(self, dati, addr=None):
                import asyncio
                loop = asyncio.get_event_loop()
                libero[0] = max(libero[0], loop.time()) + len(dati) / BANDA
                loop.call_at(libero[0] + ANDATA, lambda: None if MORTA[0] or transport.is_closing() else vero(dati, addr))
        self.transport = Stretto()
    ice.StunProtocol.connection_made = connection_made


def main():
    strada_stretta()
    schermo.FPS = 1             # conta il file, non il video
    app = QApplication(sys.argv)
    app.licenza = pro.crea_licenza(VERSION)
    from tkdesk.sessione import Motore
    esec = base.Esecutore(finto=True)
    host = Motore(base.Imp(), sorgente_factory=base.SorgenteFinta, esecutore=esec, centralino=base.CentralinoFinto(),
                  audio=base.AudioFinto())
    motore = Motore(base.Imp(), centralino=base.CentralinoFinto(), esecutore=base.Esecutore(finto=True),
                    audio=base.AudioFinto())
    aperte, chiuse, esiti, ricevuti, offerti = [], [], [], [], []
    host.s.richiesta_accesso.connect(lambda rid, *_: host.rispondi_accesso(rid, True, None))
    host.s.gruppo_in_arrivo.connect(lambda k, g, info: host.accetta_gruppo(k, g, True))
    host.s.gruppo_ricevuto.connect(lambda k, g, scopo, p: ricevuti.append(p))
    host.s.file_in_arrivo.connect(lambda k, fid, nome, tot: (offerti.append(nome), host.accetta_file(k, fid, True)))
    motore.s.sessione_aperta.connect(lambda *a: aperte.append(a))
    motore.s.sessione_chiusa.connect(lambda *a: chiuse.append(a))
    motore.s.gruppo_esito.connect(lambda *a: esiti.append(a))
    host.avvia()
    motore.avvia()
    base.aspetta(lambda: host.id and motore.id, "centralino")
    chiave = motore.connetti(host.id, host.password)
    base.aspetta(lambda: host.sessioni_entrata() and host.funzioni(motore.id) == 2, "sessione aperta", 60)
    dati = os.urandom(MEGA * 1_000_000)

    def svelto(finito, limite):
        """Ogni tanto un tasto: quanto ci mette ad arrivare di là? Restituisce i ritardi."""
        ritardi, fine = [], time.time() + limite
        while not finito():
            assert not chiuse and host.sessioni_entrata(), f"collegamento caduto: {chiuse}"
            assert time.time() < fine, "troppo tempo"
            da, t0 = len(esec.registro), time.time()
            motore.manda(chiave, {"t": "k", "k": "a", "d": 1})
            base.aspetta(lambda: any(x[0] == "tasto" for x in esec.registro[da:]) or chiuse, "tasto di là", 20)
            ritardi.append(time.time() - t0)
            motore.manda(chiave, {"t": "k", "k": "a", "d": 0})
            base.gira(1)
        ritardi.sort()
        print(f"      tasti: metà entro {ritardi[len(ritardi) // 2]:.2f} s, il peggiore {ritardi[-1]:.2f} s", flush=True)
        return ritardi

    def incollati():
        p = base.scrivi(os.path.join(base.RICEVUTI, "da", "grande.bin"), dati)
        t0 = time.time()
        motore.manda_gruppo(chiave, [p], "scrivania")
        r = svelto(lambda: esiti, 150)
        print(f"      {MEGA} MB in {time.time() - t0:.0f} s", flush=True)
        assert esiti[-1][3], esiti
        assert base.leggi(ricevuti[-1][0]) == dati
        assert r[len(r) // 2] < 0.9, "mouse e tastiera troppo lenti"

    def singolo():
        p = base.scrivi(os.path.join(base.RICEVUTI, "da", "singolo.bin"), dati)
        dove = os.path.join(base.RICEVUTI, "singolo.bin")
        motore.manda_file(chiave, p)
        r = svelto(lambda: os.path.exists(dove) and os.path.getsize(dove) == len(dati), 150)
        assert base.leggi(dove) == dati
        assert r[len(r) // 2] < 0.9, "mouse e tastiera troppo lenti"

    def morta():
        MORTA[0] = True
        t0 = time.time()
        base.aspetta(lambda: chiuse and not host.sessioni_entrata(), "chiusura da tutte e due le parti", 75)
        print(f"      chiuso dopo {time.time() - t0:.0f} s", flush=True)

    def interrotta():
        import asyncio

        from tkdesk.gruppi import ErroreGruppo, Ritmo

        async def muto():
            r = Ritmo(lambda d: None)           # nessuno risponde all'eco
            r.SILENZIO = 0.6
            while True:
                await r.posto(16 * 1024, lambda: False)
                r.spedito()
        try:
            asyncio.run(asyncio.wait_for(muto(), 10))
        except ErroreGruppo as exc:
            assert str(exc) == "l'altro computer non ha confermato", exc
        p = base.scrivi(os.path.join(base.RICEVUTI, "da", "grande.bin"), dati)
        motore.manda_gruppo(chiave, [p], "scrivania")
        base.gira(6)
        assert not esiti, esiti
        host.chiudi(list(host._entrate)[0])
        base.aspetta(lambda: esiti, "l'invio si accorge della chiusura", 30)
        assert not esiti[-1][3] and esiti[-1][4] == "la sessione si è chiusa", esiti
    nome, fn = {"gruppo": ("file con «Invia cartella» e copia e incolla", incollati),
                "singolo": ("file con «Invia file»", singolo),
                "morta": ("rete sparita: il collegamento si chiude", morta),
                "interrotta": ("sessione chiusa o computer muto a metà di un file", interrotta)}[QUALE]
    base.prova(nome, fn)
    print("TUTTO OK" if not base.FALLITI else f"FALLITE: {base.FALLITI}", flush=True)
    sys.stdout.flush()
    os._exit(1 if base.FALLITI else 0)


if __name__ == "__main__":
    main()
