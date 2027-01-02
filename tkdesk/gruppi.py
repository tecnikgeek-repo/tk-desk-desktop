"""Gruppi di file e cartelle da un computer all'altro: copia e incolla dei file, immagini copiate, «Invia cartella».

  gruppo        {g, scopo: "appunti" | "immagine" | "scrivania", n: quanti file, size: byte, nomi: [primi nomi]}
  gruppo-ok     {g}            si può cominciare (chi è davanti ha accettato, o non serve)
  gv            {g, p: "cartella/nome", dir: 1}  oppure  {g, p, id: 8 caratteri, size}, poi i pezzi binari (id + dati)
  gruppo-fine   {g}
  gruppo-fatto  {g}            ricevuto tutto e pronto da incollare
  gruppo-no     {g, motivo}    da una parte o dall'altra, in qualsiasi momento
Niente parte prima di gruppo-ok. I percorsi si ripuliscono pezzo per pezzo: non si esce mai dalla cartella di arrivo.
"""
# Copyright (C) 2026 Pietro De Filippis (TecnikGeek) — AGPL-3.0-or-later, vedi COPYING
import asyncio
import os
import secrets
import shutil
import time

from tkdesk import util
from tkdesk.lingua import N

MAX_VOCI = 5000
MAX_PROFONDITA = 30
MAX_IMMAGINE = 60 * 1024 * 1024
DA_SOLO = 100 * 1024 * 1024    # quello che ho copiato sull'altro computer: oltre, prima di scaricare si chiede
ATTESA_OK = 120
SCOPI = ("appunti", "immagine", "scrivania")


class ErroreGruppo(Exception):
    pass


def elenca(percorsi):
    """[(percorso vero o None per le cartelle, "cartella/nome", byte)], totale. I collegamenti simbolici si saltano."""
    voci, totale, usati = [], 0, set()

    def aggiungi(vero, rel, byte):
        nonlocal totale
        voci.append((vero, rel, byte))
        totale += byte
        if len(voci) > MAX_VOCI:
            raise ErroreGruppo(N("sono più di {0} file: comprimili in uno ZIP").format(MAX_VOCI))
        if totale > util.LIMITE_FILE:
            raise ErroreGruppo(N("sono più di 2 GB"))
    for p in percorsi:
        p = os.path.abspath(p)
        base = os.path.basename(p.rstrip("\\/")) or "disco"
        nome, n = base, 1
        while nome.lower() in usati:            # stesso nome da due cartelle diverse
            n += 1
            b, e = os.path.splitext(base)
            nome = f"{b} ({n}){e}"
        usati.add(nome.lower())
        if os.path.islink(p):
            continue
        if os.path.isfile(p):
            aggiungi(p, nome, os.path.getsize(p))
        elif os.path.isdir(p):
            aggiungi(None, nome, 0)
            for radice, cartelle, file in os.walk(p):
                cartelle[:] = [c for c in cartelle if not os.path.islink(os.path.join(radice, c))]
                rel = os.path.relpath(radice, p).replace(os.sep, "/")
                rel = nome if rel == "." else f"{nome}/{rel}"
                for c in cartelle:
                    aggiungi(None, f"{rel}/{c}", 0)
                for f in file:
                    vero = os.path.join(radice, f)
                    if os.path.isfile(vero) and not os.path.islink(vero):
                        aggiungi(vero, f"{rel}/{f}", os.path.getsize(vero))
    if not voci:
        raise ErroreGruppo(N("non c'è niente da mandare"))
    return voci, totale


def percorso_sicuro(cartella, rel):
    """Dentro `cartella`, qualunque cosa ci sia scritto in `rel`."""
    from tkdesk.sessione import nome_file_sicuro
    pezzi = [nome_file_sicuro(x) for x in str(rel or "").replace("\\", "/").split("/") if x]
    if not pezzi or len(pezzi) > MAX_PROFONDITA:
        raise ErroreGruppo(N("nome non valido"))
    return os.path.join(cartella, *pezzi)


def _libero(cartella, nome):
    base, est = os.path.splitext(nome)
    p, n = os.path.join(cartella, nome), 1
    while os.path.exists(p):
        n += 1
        p = os.path.join(cartella, f"{base} ({n}){est}")
    return p


class Ritmo:
    """Velocità dell'invio dei file, una per sessione. Con una rete lenta quello che si manda si mette in fila per strada:
    mouse e tastiera arrivano tardi e il collegamento sembra morto. Ogni 16 KB si chiede un'eco (un gruppo con n = -1,
    a cui chi conosce i gruppi risponde subito «gruppo-no») e si tiene in viaggio solo quello che passa in fretta."""
    MINIMA, MASSIMA, SILENZIO = 16 * 1024, 1024 * 1024, 60

    def __init__(self, manda):
        self.manda = manda
        self.echi = {}                      # codice -> (byte, quando)
        self.finestra, self.in_volo, self.da_segnare, self.base = 64 * 1024, 0, 0, 0.25
        self.risposta = time.monotonic()
        self.sveglia = asyncio.Event()

    async def posto(self, byte, fermo):
        """Aspetta che ci sia posto per `byte`; smette se `fermo()` diventa vero."""
        if not self.in_volo:
            self.risposta = time.monotonic()
        while self.in_volo and self.in_volo + byte > self.finestra and not fermo():
            self._segna()
            self.sveglia.clear()
            try:
                await asyncio.wait_for(self.sveglia.wait(), 0.25)
            except asyncio.TimeoutError:
                if time.monotonic() - self.risposta > self.SILENZIO:
                    self.echi.clear()
                    self.in_volo = self.da_segnare = 0
                    raise ErroreGruppo(N("l'altro computer non ha confermato")) from None
        self.in_volo += byte
        self.da_segnare += byte

    def spedito(self):
        if self.da_segnare >= self.MINIMA:
            self._segna()

    def _segna(self):
        if self.da_segnare:
            gid = secrets.token_hex(4)
            self.echi[gid] = (self.da_segnare, time.monotonic())
            self.da_segnare = 0
            self.manda({"t": "gruppo", "g": gid, "scopo": "appunti", "n": -1})

    def eco(self, gid):
        """Vero se `gid` era un'eco."""
        if gid not in self.echi:
            return False
        byte, quando = self.echi.pop(gid)
        self.risposta = time.monotonic()
        ritardo = self.risposta - quando
        self.in_volo -= byte
        self.base = min(self.base, ritardo)         # distanza della rete, senza code
        if ritardo < self.base + 0.12:
            self.finestra = min(self.finestra + self.MINIMA, self.MASSIMA)
        elif ritardo > self.base + 0.25:
            self.finestra = max(self.finestra * 7 // 10, self.MINIMA)
        self.sveglia.set()
        return True


class Gruppi:
    """Parte del Motore (usa _manda, _nel_ciclo, _in_thread, _sessione, s)."""

    # ───── chi manda
    def manda_gruppo(self, chiave, percorsi, scopo="scrivania"):
        gid = secrets.token_hex(4)
        self._nel_ciclo(self._manda_gruppo(chiave, gid, list(percorsi), scopo))
        return gid

    async def _manda_gruppo(self, chiave, gid, percorsi, scopo):
        def esito(ok, motivo=""):
            self.s.gruppo_esito.emit(chiave, gid, scopo, ok, motivo)
        s = self._sessione(chiave)
        if not s or s.chiusa or s.canale is None:
            return esito(False, N("la sessione è chiusa"))
        if s.funzioni < 2:
            return esito(False, N("sull'altro computer c'è una versione di tk-desk che non li riceve: va aggiornata"))
        if not s.permessi["file" if scopo == "scrivania" else "appunti"]:
            return esito(False, N("l'altra persona non lo permette"))
        pronto, fatto = self.loop.create_future(), self.loop.create_future()
        s.gruppi_out[gid] = (pronto, fatto)
        avvisato = False
        try:
            voci, totale = await self._in_thread(elenca, percorsi)
            nomi = list(dict.fromkeys(v[1].split("/")[0] for v in voci))
            self._manda(s, {"t": "gruppo", "g": gid, "scopo": scopo, "n": sum(1 for v in voci if v[0]),
                            "size": totale, "nomi": nomi[:20], "radici": len(nomi)})
            avvisato = True
            try:
                await asyncio.wait_for(asyncio.shield(pronto), ATTESA_OK)
            except asyncio.TimeoutError:
                raise ErroreGruppo(N("dall'altra parte nessuno ha risposto")) from None
            fatti, ultimo = 0, 0.0
            self.s.gruppo_avanzamento.emit(chiave, gid, 0, totale, True)
            for vero, rel, byte in voci:
                if vero is None:
                    self._manda(s, {"t": "gv", "g": gid, "p": rel, "dir": 1})
                    continue
                fid = secrets.token_hex(4)
                self._manda(s, {"t": "gv", "g": gid, "p": rel, "id": fid, "size": byte})
                resto = byte
                with open(vero, "rb") as fh:
                    while resto:
                        pezzo = fh.read(min(16 * 1024, resto))
                        if not pezzo:
                            raise ErroreGruppo(N("«{0}» è cambiato mentre lo mandavo").format(os.path.basename(vero)))
                        # poca roba in coda sullo stesso canale: mouse e tastiera devono restare svelti
                        while s.canale.bufferedAmount > 400_000 and not s.chiusa and not fatto.done():
                            await asyncio.sleep(0.01)
                        if fatto.done():
                            fatto.result()      # l'altro ha detto no a metà
                        if s.chiusa:
                            raise ErroreGruppo(N("la sessione si è chiusa"))
                        await s.ritmo.posto(len(pezzo), lambda: s.chiusa or fatto.done())
                        if fatto.done():
                            fatto.result()
                        if s.chiusa:
                            raise ErroreGruppo(N("la sessione si è chiusa"))
                        s.canale.send(fid.encode() + pezzo)
                        s.ritmo.spedito()
                        resto -= len(pezzo)
                        fatti += len(pezzo)
                        if time.monotonic() - ultimo > 0.25:
                            ultimo = time.monotonic()
                            self.s.gruppo_avanzamento.emit(chiave, gid, fatti, totale, True)
            self._manda(s, {"t": "gruppo-fine", "g": gid})
            try:
                # quello che è ancora in coda deve passare dalla rete: si aspetta finché la coda scende
                while s.canale.bufferedAmount and not s.chiusa and not fatto.done():
                    await asyncio.sleep(0.05)
                await asyncio.wait_for(asyncio.shield(fatto), 120)
            except asyncio.TimeoutError:
                raise ErroreGruppo(N("l'altro computer non ha confermato")) from None
            esito(True)
        except (ErroreGruppo, OSError) as exc:
            motivo = str(exc) if isinstance(exc, ErroreGruppo) else N("non riesco a leggere i file ({0})").format(exc)
            if avvisato and not s.chiusa:
                self._manda(s, {"t": "gruppo-no", "g": gid, "motivo": motivo[:200]})
            esito(False, motivo)
        finally:
            s.gruppi_out.pop(gid, None)
            for f in (pronto, fatto):
                if f.done() and not f.cancelled():
                    f.exception()               # già detto sopra: niente «eccezione mai letta»
                else:
                    f.cancel()

    # ───── chi riceve
    def _messaggio_gruppo(self, sess, d):
        """Vero se il messaggio era di un gruppo."""
        t, gid = d.get("t"), str(d.get("g", ""))[:8]
        if t == "gruppo":
            self._gruppo_annunciato(sess, gid, d)
        elif t in ("gruppo-ok", "gruppo-fatto"):
            fut = sess.gruppi_out.get(gid, (None, None))[0 if t == "gruppo-ok" else 1]
            if fut and not fut.done():
                fut.set_result(True)
        elif t == "gruppo-no":
            if sess.ritmo.eco(gid):
                return True
            motivo = str(d.get("motivo") or "rifiutato")[:200]
            for fut in sess.gruppi_out.get(gid, ()):
                if not fut.done():
                    fut.set_exception(ErroreGruppo(motivo))
            if gid in sess.gruppi_in:
                self._scarta_gruppo(sess, gid)
        elif t == "gv":
            self._voce_gruppo(sess, gid, d)
        elif t == "gruppo-fine":
            g = sess.gruppi_in.get(gid)
            if g and g["cartella"]:
                asyncio.ensure_future(self._gruppo_finito(sess, gid, g))
        else:
            return False
        return True

    def _no_gruppo(self, sess, gid, motivo):
        self._manda(sess, {"t": "gruppo-no", "g": gid, "motivo": motivo})

    def _gruppo_annunciato(self, sess, gid, d):
        from tkdesk.sessione import _intero, nome_file_sicuro
        scopo, n, totale = d.get("scopo"), _intero(d.get("n")), _intero(d.get("size"))
        if not gid or gid in sess.gruppi_in or scopo not in SCOPI:
            return
        if n < 0:                               # eco: vedi Ritmo
            return self._manda(sess, {"t": "gruppo-no", "g": gid})
        if not 0 <= n <= MAX_VOCI or not 0 <= totale <= util.LIMITE_FILE or len(sess.gruppi_in) >= 4:
            return self._no_gruppo(sess, gid, N("troppi file o più di 2 GB"))
        if scopo == "scrivania":
            permesso = sess.permessi["file"]
        else:
            permesso = self.appunti_attivi() and sess.permessi["appunti"]
        if not permesso:
            return self._no_gruppo(sess, gid, N("l'altra persona non lo permette"))
        nomi = [nome_file_sicuro(x) for x in (d.get("nomi") or [])[:20]]
        sess.gruppi_in[gid] = {"scopo": scopo, "n": n, "totale": totale, "fatti": 0, "voci": 0, "file": 0, "aperti": 0,
                               "cartella": "", "radici": [], "ultimo": 0.0}
        controllato = self._entrate.get(sess.remoto) is sess
        if scopo == "immagine":
            da_solo = totale <= MAX_IMMAGINE and n == 1
        elif controllato:
            da_solo = sess.fidata
        else:                                   # li ho copiati io, adesso, sull'altro computer
            da_solo = scopo == "appunti" and totale <= DA_SOLO and time.monotonic() - sess.copiato < 30
        if da_solo:
            self._accetta_gruppo(sess, gid)
        else:
            self.s.gruppo_in_arrivo.emit(sess.chiave, gid, {"scopo": scopo, "quanti": n, "totale": totale,
                                                            "nomi": nomi, "radici": _intero(d.get("radici"))})

    def accetta_gruppo(self, chiave, gid, accetta, sempre=False):
        """Dalla finestra. `sempre` = per questa sessione non chiedere più."""
        def fai():
            s = self._sessione(chiave)
            if not s or gid not in s.gruppi_in:
                return
            if sempre and accetta:
                s.fidata = True
            if accetta:
                self._accetta_gruppo(s, gid)
            else:
                self._scarta_gruppo(s, gid)
                self._no_gruppo(s, gid, "rifiutato")
        self.loop.call_soon_threadsafe(fai)

    def _accetta_gruppo(self, sess, gid):
        g = sess.gruppi_in[gid]
        try:
            util.pulisci_appunti(piu_vecchi_di=12 * 3600)
            base = util.cartella_in_arrivo() if g["scopo"] == "scrivania" else util.cartella_appunti()
            if shutil.disk_usage(base).free < g["totale"] + 200 * 1024 * 1024:
                raise OSError(N("sul disco non c'è abbastanza spazio"))
            g["cartella"] = os.path.join(base, secrets.token_hex(6))
            os.makedirs(g["cartella"])
        except OSError as exc:
            self._scarta_gruppo(sess, gid)
            return self._no_gruppo(sess, gid, str(exc)[:200])
        self._manda(sess, {"t": "gruppo-ok", "g": gid})

    def _voce_gruppo(self, sess, gid, d):
        from tkdesk.sessione import _intero
        g = sess.gruppi_in.get(gid)
        if not g or not g["cartella"]:
            return
        try:
            g["voci"] += 1
            if g["voci"] > MAX_VOCI:
                raise ErroreGruppo(N("troppi file"))
            p = percorso_sicuro(g["cartella"], d.get("p"))
            radice = os.path.join(g["cartella"], os.path.relpath(p, g["cartella"]).split(os.sep)[0])
            if radice not in g["radici"]:
                g["radici"].append(radice)
            if d.get("dir"):
                os.makedirs(p, exist_ok=True)
                return
            fid, byte = str(d.get("id", ""))[:8], _intero(d.get("size"))
            if len(fid) != 8 or byte < 0 or fid in sess.pezzi_gruppo or g["file"] >= g["n"]:
                raise ErroreGruppo(N("messaggio non valido"))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            if os.path.exists(p):               # nomi diventati uguali (maiuscole, caratteri tolti)
                p = _libero(os.path.dirname(p), os.path.basename(p))
                if os.path.dirname(p) == g["cartella"]:
                    g["radici"].append(p)
            fh = open(p, "xb")
            g["file"] += 1
            if byte:
                g["aperti"] += 1
                sess.pezzi_gruppo[fid] = [gid, fh, byte]
            else:
                fh.close()
        except (ErroreGruppo, OSError) as exc:
            self._scarta_gruppo(sess, gid)
            self._no_gruppo(sess, gid, N("non riesco a salvarli ({0})").format(exc)[:200])

    def _pezzo_gruppo(self, sess, fid, dati):
        gid, fh, resto = sess.pezzi_gruppo[fid]
        g = sess.gruppi_in[gid]
        n = len(dati) - 8
        try:
            if n > resto or g["fatti"] + n > g["totale"]:
                raise ErroreGruppo(N("dimensione sbagliata"))
            fh.write(dati[8:])
            if n == resto:
                fh.close()
        except (ErroreGruppo, OSError) as exc:
            self._scarta_gruppo(sess, gid)
            return self._no_gruppo(sess, gid, N("non riesco a salvarli ({0})").format(exc)[:200])
        g["fatti"] += n
        if n == resto:
            del sess.pezzi_gruppo[fid]
            g["aperti"] -= 1
        else:
            sess.pezzi_gruppo[fid][2] = resto - n
        if time.monotonic() - g["ultimo"] > 0.25:
            g["ultimo"] = time.monotonic()
            self.s.gruppo_avanzamento.emit(sess.chiave, gid, g["fatti"], g["totale"], False)

    async def _gruppo_finito(self, sess, gid, g):
        if g["aperti"] or g["fatti"] != g["totale"] or g["file"] != g["n"]:
            self._scarta_gruppo(sess, gid)
            return self._no_gruppo(sess, gid, N("non è arrivato tutto"))

        def sistema():
            if g["scopo"] != "immagine":
                util.segna_cartella_come_scaricata(g["cartella"])
            if g["scopo"] != "scrivania":
                return list(g["radici"])
            dove, arrivati = util.cartella_ricevuti(), []
            for r in g["radici"]:
                dest = _libero(dove, os.path.basename(r))
                shutil.move(r, dest)
                arrivati.append(dest)
            shutil.rmtree(g["cartella"], ignore_errors=True)
            return arrivati
        try:
            percorsi = await self._in_thread(sistema)
        except OSError as exc:
            self._scarta_gruppo(sess, gid)
            return self._no_gruppo(sess, gid, N("non riesco a salvarli ({0})").format(exc)[:200])
        sess.gruppi_in.pop(gid, None)
        self.s.gruppo_ricevuto.emit(sess.chiave, gid, g["scopo"], percorsi)
        if g["scopo"] == "scrivania":
            self._manda(sess, {"t": "gruppo-fatto", "g": gid})

    def gruppo_negli_appunti(self, chiave, gid, ok):
        """Dalla finestra: i file arrivati sono negli appunti, l'altro può mandare Ctrl+V."""
        self.manda(chiave, {"t": "gruppo-fatto", "g": gid} if ok else
                   {"t": "gruppo-no", "g": gid, "motivo": N("gli appunti dell'altro computer sono occupati")})

    def _scarta_gruppo(self, sess, gid):
        g = sess.gruppi_in.pop(gid, None)
        for fid in [f for f, v in sess.pezzi_gruppo.items() if v[0] == gid]:
            try:
                sess.pezzi_gruppo.pop(fid)[1].close()
            except OSError:
                pass
        if g and g["cartella"]:
            shutil.rmtree(g["cartella"], ignore_errors=True)

    def _chiudi_gruppi(self, sess):
        for gid in list(sess.gruppi_in):
            self._scarta_gruppo(sess, gid)
        for futuri in list(sess.gruppi_out.values()):
            for fut in futuri:
                if not fut.done():
                    fut.set_exception(ErroreGruppo(N("la sessione si è chiusa")))

    def copiato_di_la(self, chiave):
        """Dalla finestra: ho appena premuto Ctrl+C (o il tasto destro) sull'altro computer."""
        s = self._sessione(chiave)
        if s:
            s.copiato = time.monotonic()
