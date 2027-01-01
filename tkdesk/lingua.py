"""Lingua del programma. I testi nel codice sono in italiano: T("Salva") dà la traduzione di lingue.py.

    T("Salva")                          spazi e puntini finali restano fuori dalla traduzione
    T("Schermo {0} · {1}", 1, "…")      con argomenti il testo è un modello per str.format

Una traduzione che manca resta in italiano (tests/prova_lingue.py le elenca). La lingua si legge all'avvio,
dalle impostazioni di tk-desk (impostazioni.json nella cartella dei dati)."""
# Copyright (C) 2026 Pietro De Filippis (TecnikGeek) — AGPL-3.0-or-later, vedi COPYING
import os
import re

# italiano sempre in fondo all'elenco
LINGUE = (("en", "English"), ("fr", "Français"), ("es", "Español"), ("ru", "Русский"), ("zh", "中文"),
          ("it", "Italiano"))
CODICI = tuple(c for c, _ in LINGUE)
PAYPAL = {"en": "en_US", "fr": "fr_FR", "es": "es_ES", "ru": "ru_RU", "zh": "zh_CN", "it": "it_IT"}
_PEZZI = re.compile(r"^(\s*(?::\w+: ?)?\s*)(.*?)((?: \((?:Ctrl|⌘)\+[^)]*\)|\t.*)?\s*)$", re.S)


def di_sistema():
    """Prima lingua di Windows (o del Mac, o di Linux) fra quelle disponibili; altrimenti inglese."""
    from PySide6.QtCore import QLocale
    for nome in QLocale.system().uiLanguages():
        codice = nome.replace("_", "-").split("-")[0].lower()
        if codice in CODICI:
            return codice
    return "en"


def scelta(impostazioni=None):
    """«auto» oppure il codice scelto. Chi usava già tk-desk prima delle traduzioni resta in italiano."""
    if impostazioni is None:
        from tkdesk.util import Settings
        impostazioni = Settings()
    v = impostazioni.value("lingua", "")
    if v != "auto" and v not in CODICI:
        v = "it" if getattr(impostazioni, "data", impostazioni) else "auto"
        impostazioni.setValue("lingua", v)
    return v


def scegli(codice, impostazioni):
    """Le impostazioni sono quelle della finestra (un'altra copia le sovrascriverebbe al prossimo salvataggio)."""
    impostazioni.setValue("lingua", codice)


def effettiva(codice):
    return di_sistema() if codice == "auto" else codice


def _iniziale():
    prova = os.environ.get("TKDESK_LINGUA", "")  # collaudi
    if prova in CODICI:
        return prova
    try:
        return effettiva(scelta())
    except Exception:  # noqa: BLE001 (cartella dei dati illeggibile: si parte comunque)
        return "it"


def _catalogo(codice):
    if codice == "it":
        return {}
    from tkdesk.lingue import ORDINE, TESTI
    i = ORDINE.index(codice)
    return {it: voci[i] for it, voci in TESTI.items()}


def cerca(testo, catalogo):
    """Traduzione di `testo`, None se manca."""
    if testo in catalogo:
        return catalogo[testo]
    prima, nucleo, dopo = _PEZZI.match(testo).groups()
    if nucleo in catalogo:
        return prima + catalogo[nucleo] + dopo
    if nucleo.endswith("…") and nucleo[:-1] in catalogo:
        return prima + catalogo[nucleo[:-1]] + "…" + dopo
    return None


def T(testo, *valori):
    if LINGUA != "it":
        testo = cerca(testo, _TESTI) or testo
    return testo.format(*valori) if valori else testo


def N(testo):
    """Testo da tradurre più tardi: agli altri computer va in italiano, lo traduce con T() chi lo mostra."""
    return testo


# motivi con un pezzo variabile che arrivano da un altro computer (gruppi.py)
MOTIVI = (N("sono più di {0} file: comprimili in uno ZIP"), N("«{0}» è cambiato mentre lo mandavo"),
          N("non riesco a leggere i file ({0})"), N("non riesco a salvarli ({0})"))
# avvisi che mandano ancora le versioni di prima
DI_PRIMA = (N("Sul Mac manca il permesso Accessibilità: mouse e tastiera non arrivano."),)


def ricevuto(testo):
    """Un avviso arrivato in italiano da un altro computer: anche nella forma «Schermo non disponibile: motivo»."""
    if LINGUA == "it" or cerca(testo, _TESTI):
        return T(testo)
    for modello in MOTIVI:
        m = re.fullmatch(re.escape(modello).replace(r"\{0\}", "(.+)"), testo, re.S)
        if m:
            return T(modello, T(m.group(1)))
    prima, _, motivo = testo.partition(": ")
    for modello in (prima + ": {0}.", prima + ": {0}"):
        if motivo and modello in _TESTI:
            return T(modello, T(motivo.rstrip(".") if modello.endswith(".") else motivo))
    return testo


def in_lingua(testo, codice):
    """Un testo in una lingua diversa da quella in uso."""
    return cerca(testo, _catalogo(codice)) or testo


def data(giorno=None):
    """Data breve come si scrive nella lingua del programma."""
    import time
    return time.strftime({"en": "%d %b %Y", "zh": "%Y-%m-%d", "ru": "%d.%m.%Y"}.get(LINGUA, "%d/%m/%Y"),
                         giorno or time.localtime())


def decimale(testo):
    """Virgola o punto nei numeri già scritti col punto."""
    return testo if LINGUA in ("en", "zh") else testo.replace(".", ",")


# in fondo: util (che legge le impostazioni) importa a sua volta T da qui
LINGUA = "it"
_TESTI = {}
LINGUA = _iniziale()
_TESTI = _catalogo(LINGUA)
