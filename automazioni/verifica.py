#!/usr/bin/env python3
"""Controllo obbligatorio "Verifica della pull request" (Norme di Progetto,
paragrafo sui rami e la protezione di main).

L'approvazione la impone il ruleset di main; questo controllo aggiunge:
1. se la pull request aggiunge righe verificate al registro di un documento,
   l'autore della pull request è l'autore della riga e approvano tutti i
   verificatori scritti nella riga;
2. un verbale modificato deve avere almeno la versione 1.0.0, cioè
   l'approvazione per il rilascio del Responsabile.
Diari di bordo, report settimanali e firme dei verbali esterni si uniscono con il
bypass del Responsabile e non hanno righe verificate.

Si esegue nel workflow verifica.yml, dalla radice del repository, con il
checkout completo (fetch-depth: 0) e la libreria pypdf.
"""
from __future__ import annotations

import importlib.util
import re
import subprocess
import sys

import comune as c

spec = importlib.util.spec_from_file_location("genera", c.RADICE / "vista-web" / "genera.py")
genera = importlib.util.module_from_spec(spec)
spec.loader.exec_module(genera)

# Diari di bordo e report settimanali: senza versione né registro, uniti con il bypass
SENZA_REGISTRO = ("documentazione-esterna/diari-di-bordo/", "documentazione-esterna/report-settimanali/")
RE_VERBALE = re.compile(r"(^|/)\d{8}_verbale-(interno|esterno)[a-z0-9-]*\.pdf$")
# Riga del registro: versione, data, autore, verificatore, descrizione
RE_RIGA = re.compile(r"(\d+\.\d+\.\d+) (\d{4}-\d{2}-\d{2}) (.+?) (?=\d+\.\d+\.\d+ \d{4}-\d{2}-\d{2}|Indice|$)")


def git_show(rif: str, percorso: str) -> bytes | None:
    esito = subprocess.run(["git", "show", f"{rif}:{percorso}"], cwd=c.RADICE, capture_output=True)
    return esito.stdout if esito.returncode == 0 else None


def versione(sorgente) -> str | None:
    return genera.versione_copertina(genera.leggi_pdf(sorgente)[0])


def righe_registro(sorgente) -> list[tuple[str, str]]:
    """(versione, testo della riga) delle righe del registro, dalla più recente."""
    pagine, _ = genera.leggi_pdf(sorgente)
    testo = " ".join(pagine)
    inizio = testo.find(genera.REGISTRO)
    if inizio < 0:
        return []
    return [(m.group(1), m.group(3)) for m in RE_RIGA.finditer(testo, inizio)]


def _elenco_nomi(testo: str, ruoli: dict) -> tuple[list[str], str]:
    """Nomi di componenti all'inizio del testo, separati da virgole; restituisce
    i nomi e il testo che resta."""
    nomi = []
    resto = testo.lstrip()
    while True:
        n = next((n for n in ruoli["componenti"] if resto.startswith(n)), None)
        if not n:
            return nomi, resto
        nomi.append(n)
        resto = resto[len(n):]
        if resto.startswith(","):
            resto = resto[1:].lstrip()
        else:
            return nomi, resto.lstrip()


def autore_e_verificatori(testo_riga: str, ruoli: dict) -> tuple[list[str], list[str]] | None:
    """Autori e verificatori di una riga del registro, letti all'inizio della
    riga: prima gli autori, poi i verificatori, ciascun elenco separato da
    virgole. Se la riga non ha verificatore (approvazione per il rilascio,
    firma di un'azienda) o non comincia con un componente restituisce None."""
    autori, resto = _elenco_nomi(testo_riga, ruoli)
    if not autori:
        return None
    verificatori, _ = _elenco_nomi(resto, ruoli)
    return (autori, verificatori) if verificatori else None


def principale(numero: int) -> int:
    ruoli = c.carica_ruoli()
    pr = c.richiesta("GET", f"/repos/{c.REPO}/pulls/{numero}")
    autore = pr["user"]["login"]
    base = f"origin/{pr['base']['ref']}"
    file = c.pagine(f"/repos/{c.REPO}/pulls/{numero}/files")
    percorsi = [f["filename"] for f in file if f["status"] != "removed"]

    recensioni = c.pagine(f"/repos/{c.REPO}/pulls/{numero}/reviews")
    ultimo = {}
    for r in recensioni:                     # in ordine cronologico: vale l'ultima
        if r["state"] in ("APPROVED", "CHANGES_REQUESTED", "DISMISSED"):
            ultimo[r["user"]["login"].lower()] = r["state"]
    approvato_da = {u for u, stato in ultimo.items() if stato == "APPROVED" and u != autore.lower()}

    errori = []

    # Verbali: almeno la versione 1.0.0 per essere uniti
    for p in percorsi:
        if RE_VERBALE.search(p):
            v = versione(c.RADICE / p)
            if not v or genera.numeri(v)[0] < 1:
                errori.append(f"{p}: versione {v or 'mancante'}; il verbale si unisce solo dopo "
                              "l'approvazione per il rilascio del Responsabile (1.0.0)")

    # Coerenza con le righe nuove del registro
    for p in percorsi:
        if not p.endswith(".pdf") or p.startswith(SENZA_REGISTRO):
            continue
        if not p.startswith(("documentazione-esterna/", "documentazione-interna/")):
            continue
        prima = git_show(base, p)
        vecchie = {v for v, _ in righe_registro(prima)} if prima else set()
        nuove = [(v, t) for v, t in righe_registro(c.RADICE / p) if v not in vecchie]
        verificate = [x for x in (autore_e_verificatori(t, ruoli) for _, t in nuove) if x]
        if nuove and not verificate:
            continue      # solo approvazione per il rilascio o righe non leggibili
        for autori, verificatori in verificate:
            utenti_autori = {(c.utente_di(ruoli, n) or "").lower() for n in autori}
            if autore.lower() not in utenti_autori:
                errori.append(f"{p}: la riga nuova del registro ha come autore {', '.join(autori)}, "
                              f"ma la pull request l'ha aperta {autore}")
            mancanti = [n for n in verificatori
                        if (c.utente_di(ruoli, n) or "").lower() not in approvato_da]
            if mancanti:
                errori.append(f"{p}: manca l'approvazione di {', '.join(mancanti)}, "
                              "verificatore scritto nel registro")

    return c.esci(errori, f"Verifica della pull request #{numero}")


if __name__ == "__main__":
    ev = c.evento()
    numero = (ev.get("pull_request") or {}).get("number") or (int(sys.argv[1]) if len(sys.argv) > 1 else None)
    if not numero:
        print("Uso: verifica.py NUMERO (nella CI il numero viene dall'evento)")
        sys.exit(2)
    sys.exit(principale(int(numero)))
