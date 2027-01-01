"""Collaudo della versione Store dentro il suo pacchetto: run.py --prova-store <prima|dopo> <cartella>.

Scrive <fase>.json nella cartella. Lo usa .github/workflows/store-prova.yml."""
# Copyright (C) 2026 Pietro De Filippis (TecnikGeek) — AGPL-3.0-or-later, vedi COPYING
import json
import os
import sys
import traceback


def run(fase, cartella):
    from tkdesk import VERSION, centralino, store, util
    esito = {"fase": fase, "versione": VERSION}

    def prova(nome, f):
        try:
            esito[nome] = f()
        except Exception:
            esito[nome] = "ERRORE " + traceback.format_exc()[-900:]

    prova("da_store", store.da_store)
    prova("id_app", store.id_app)
    prova("dati", util.data_dir)
    s = util.Settings()
    # dati di chi usava già la versione scaricata dal sito: li scrive il workflow prima di installare
    prova("nome_dal_sito", lambda: s.value("prova_sito", "") == "si")
    if fase == "prima":
        def scrivi():
            s.setValue("prova_store", "àèìòù")
            return util.Settings().value("prova_store", "") == "àèìòù"
        prova("scrive_dati", scrivi)
        prova("cifra", lambda: util.svela(util.proteggi("v2:abc123", "prova")) == "v2:abc123")
    else:
        prova("dati_conservati", lambda: s.value("prova_store", "") == "àèìòù")

    if fase == "prima":
        # il workflow lascia anche il segno del passaggio allo Store con l'avvio con il computer acceso:
        # prendendo i dati del sito, la versione dello Store lo riaccende da sola (in un thread)
        def avvio_dal_sito():
            import time
            for _ in range(30):
                if util.avvio_automatico():
                    return True
                time.sleep(0.5)
            return False
        prova("avvio_dal_sito", avvio_dal_sito)

    def avvio():
        acceso = util.avvio_automatico(True)
        letto = util.avvio_automatico()
        util.avvio_automatico(False)
        return [acceso, letto, util.avvio_automatico()] == [True, True, False]
    prova("avvio_con_windows", avvio)
    prova("aperto_da_windows", util.avviato_da_windows)
    prova("certificati", lambda: len(centralino._contesto().get_ca_certs()) > 50)

    def schermo():
        from tkdesk.schermo import crea_sorgente
        s = crea_sorgente()
        img = s.cattura().result(20)
        return f"{getattr(img, 'shape', '') or type(img).__name__}"
    prova("schermo", schermo)

    def comandi():
        from pynput import keyboard, mouse
        return mouse.Controller().position is not None and keyboard.Controller() is not None
    prova("mouse_e_tastiera", comandi)

    def audio():
        import sounddevice
        return len(sounddevice.query_hostapis()) > 0
    prova("audio", audio)

    def icona():
        from tkdesk import tk_icona_store
        if not tk_icona_store.id_app():
            return False
        percorso = tk_icona_store.crea("tk-desk-prova", "prova")
        esiste = os.path.isfile(percorso)
        if esiste:
            os.remove(percorso)
        return esiste
    prova("icona_store", icona)
    prova("comandi_bloccati", util.comandi_bloccati)

    def file_degli_appunti():
        """Un file incollato lo deve trovare anche un programma fuori dal pacchetto (lo controlla il workflow)."""
        p = os.path.join(util.cartella_appunti(), "prova-fase.txt")
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(fase)
        return p
    prova("file_appunti", file_degli_appunti)
    with open(os.path.join(cartella, fase + ".json"), "w", encoding="utf-8") as fh:
        json.dump(esito, fh, ensure_ascii=False, indent=1)
    sys.exit(0)
