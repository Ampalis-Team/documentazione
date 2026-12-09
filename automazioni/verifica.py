#!/usr/bin/env python3
"""Controllo obbligatorio "Verifica della pull request" (Norme di Progetto,
paragrafo sui rami e la protezione di main).

L'approvazione la impone il ruleset di main; questo controllo aggiunge:
1. se la pull request aggiunge righe verificate al registro di un documento,
   l'autore della pull request è l'autore della riga, approvano tutti i
   verificatori scritti nella riga e nessun altro;
2. un verbale modificato deve avere almeno la versione 1.0.0, cioè
   l'approvazione per il rilascio del Responsabile;
3. dopo ogni approvazione valida può arrivare solo il commit di approvazione
   per il rilascio del Responsabile in carica: qualsiasi altro commit richiede
   una nuova approvazione (il ruleset non annulla le approvazioni con i nuovi
   commit, per non annullarle al commit del Responsabile);
4. i file aggiunti o modificati stanno nella cartella prevista per il loro tipo
   (Norme di Progetto, tabella delle cartelle dei documenti) e i PDF solo nelle
   cartelle dei documenti e dei modelli.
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

# Cartelle dei documenti (Norme di Progetto, tabella delle cartelle dei documenti).
# Documenti con la data nel nome: cartella per tipo.
CARTELLE_CON_DATA = {
    "verbale-interno": "documentazione-interna/verbali-interni",
    "verbale-esterno": "documentazione-esterna/verbali-esterni",
    "diario-di-bordo": "documentazione-esterna/diari-di-bordo",
    "report-settimanale": "documentazione-esterna/report-settimanali",
    "lettera-di-presentazione": "documentazione-esterna",
}
# Documenti senza data: nome del file e cartella. Un documento nuovo entra prima nelle
# Norme di Progetto e poi qui.
CARTELLE_DOCUMENTI = {
    "analisi-dei-requisiti": "documentazione-esterna",
    "analisi-dello-stato-dell-arte": "documentazione-esterna",
    "dichiarazione-impegni": "documentazione-esterna",
    "manuale-utente": "documentazione-esterna",
    "piano-di-progetto": "documentazione-esterna",
    "piano-di-qualifica": "documentazione-esterna",
    "specifica-tecnica": "documentazione-esterna",
    "valutazione-capitolati": "documentazione-esterna",
    "glossario": "documentazione-interna",
    "norme-di-progetto": "documentazione-interna",
}
CARTELLE_PDF = ("documentazione-esterna/", "documentazione-interna/", "template/")
RE_MODELLO = re.compile(r"^template/template-[a-z0-9]+(-[a-z0-9]+)*\.pdf$")
APPROVAZIONE_COMMIT = "Approvato per il rilascio"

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


def controlla_percorso(p: str) -> str | None:
    """Problema del percorso di un file aggiunto o modificato, oppure None."""
    cartella, _, nome = p.rpartition("/")
    nei_documenti = p.startswith(("documentazione-esterna/", "documentazione-interna/"))
    if not p.endswith(".pdf"):
        if nei_documenti:
            return (f"{p}: nelle cartelle dei documenti vanno solo i PDF; i sorgenti restano nel "
                    "repository documenti_bozza")
        return None
    if not p.startswith(CARTELLE_PDF):
        return (f"{p}: un PDF va solo in documentazione-esterna/, documentazione-interna/ o template/, "
                "nella cartella del suo tipo (Norme di Progetto, tabella delle cartelle dei documenti)")
    if p.startswith("template/"):
        if not RE_MODELLO.match(p):
            return f"{p}: i modelli stanno direttamente in template/, con il nome template-<documento>.pdf"
        return None
    m = genera.RE_NOME.match(nome)
    if not m:
        return None                      # nome non valido: lo segnala Genera la vista web
    base = m.group(4)
    chiave = next((k for k in CARTELLE_CON_DATA if base == k or base.startswith(k + "-")), None)
    if m.group(1):
        attesa = CARTELLE_CON_DATA.get(chiave) if chiave else None
        if attesa and cartella != attesa:
            return f"{p}: questo tipo di documento va in {attesa}/"
        return None                      # data con un nome non previsto: lo segnala Genera la vista web
    if chiave:
        return None                      # tipo con la data ma senza data: lo segnala Genera la vista web
    attesa = CARTELLE_DOCUMENTI.get(base)
    if not attesa:
        return (f"{p}: documento non previsto; un documento nuovo entra prima nella tabella delle "
                "cartelle delle Norme di Progetto e nel controllo (automazioni/verifica.py)")
    if cartella != attesa:
        return f"{p}: questo documento va direttamente in {attesa}/"
    return None


def utente_responsabile(ruoli: dict, giorno: str) -> str | None:
    """Utente GitHub del Responsabile in carica nel giorno AAAA-MM-GG."""
    sprint = c.sprint_del_giorno(ruoli, c.data(giorno))
    return (c.utente_di(ruoli, c.responsabile(ruoli, sprint)) or "").lower() if sprint else None


def commit_di_approvazione(commit: dict, ruoli: dict) -> bool:
    """Commit di approvazione per il rilascio del Responsabile in carica, l'unico che
    può arrivare dopo l'approvazione del verificatore."""
    if len(commit["parents"]) > 1:
        return False
    messaggio = commit["commit"]["message"].splitlines()[0].strip()
    autore = ((commit.get("author") or {}).get("login") or "").lower()
    giorno = commit["commit"]["committer"]["date"][:10]
    return messaggio.startswith(APPROVAZIONE_COMMIT) and autore == utente_responsabile(ruoli, giorno)


def approvazioni_superate(recensioni: list[dict], commit: list[dict], valide: set[str],
                          ruoli: dict) -> list[str]:
    """Approvazioni valide seguite da commit diversi dall'approvazione per il rilascio."""
    ordine = [x["sha"] for x in commit]
    per_sha = {x["sha"]: x for x in commit}
    ultima = {}
    for r in recensioni:                     # in ordine cronologico: vale l'ultima approvazione
        if r["state"] == "APPROVED":
            ultima[r["user"]["login"].lower()] = r.get("commit_id")
    problemi = []
    for utente in sorted(valide):
        sha = ultima.get(utente)
        if sha not in per_sha:
            problemi.append(f"l'approvazione di {utente} riguarda un commit che non è più nella pull "
                            "request: serve una nuova approvazione")
            continue
        dopo = [per_sha[x] for x in ordine[ordine.index(sha) + 1:]]
        altri = [x for x in dopo if not commit_di_approvazione(x, ruoli)]
        if altri:
            elenco = ", ".join(f"{x['sha'][:7]} \"{x['commit']['message'].splitlines()[0].strip()}\""
                               for x in altri)
            problemi.append(f"dopo l'approvazione di {utente} sono arrivati altri commit ({elenco}): dopo "
                            "l'approvazione entra solo il commit di approvazione per il rilascio del "
                            "Responsabile in carica, quindi serve una nuova approvazione")
    return problemi


def principale(numero: int) -> int:
    ruoli = c.carica_ruoli()
    pr = c.richiesta("GET", f"/repos/{c.REPO}/pulls/{numero}")
    autore = pr["user"]["login"]
    base = f"origin/{pr['base']['ref']}"
    file = c.pagine(f"/repos/{c.REPO}/pulls/{numero}/files")
    percorsi = [f["filename"] for f in file if f["status"] != "removed"]
    commit = c.pagine(f"/repos/{c.REPO}/pulls/{numero}/commits")

    recensioni = c.pagine(f"/repos/{c.REPO}/pulls/{numero}/reviews")
    ultimo = {}
    for r in recensioni:                     # in ordine cronologico: vale l'ultima
        if r["state"] in ("APPROVED", "CHANGES_REQUESTED", "DISMISSED"):
            ultimo[r["user"]["login"].lower()] = r["state"]
    approvato_da = {u for u, stato in ultimo.items() if stato == "APPROVED" and u != autore.lower()}

    errori = []

    # Cartelle dei documenti
    errori += [x for x in (controlla_percorso(p) for p in percorsi) if x]

    # Verbali: almeno la versione 1.0.0 per essere uniti
    for p in percorsi:
        if RE_VERBALE.search(p):
            v = versione(c.RADICE / p)
            if not v or genera.numeri(v)[0] < 1:
                errori.append(f"{p}: versione {v or 'mancante'}; il verbale si unisce solo dopo "
                              "l'approvazione per il rilascio del Responsabile (1.0.0)")

    # Coerenza con le righe nuove del registro
    attesi = set()                           # utenti dei verificatori scritti nelle righe nuove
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
            attesi |= {(c.utente_di(ruoli, n) or "").lower() for n in verificatori}
            mancanti = [n for n in verificatori
                        if (c.utente_di(ruoli, n) or "").lower() not in approvato_da]
            if mancanti:
                errori.append(f"{p}: manca l'approvazione di {', '.join(mancanti)}, "
                              "verificatore scritto nel registro")

    # Approvazioni di persone diverse dai verificatori del registro
    if attesi:
        for u in sorted(approvato_da - attesi):
            nome = c.nome_di(ruoli, u) or u
            errori.append(f"ha approvato {nome}, che non è tra i verificatori scritti nel registro: "
                          "approva solo il verificatore della riga; se la verifica è cambiata, va "
                          "corretta la riga del registro")

    # Dopo un'approvazione entra solo il commit di approvazione per il rilascio
    errori += approvazioni_superate(recensioni, commit, approvato_da, ruoli)

    return c.esci(errori, f"Verifica della pull request #{numero}")


if __name__ == "__main__":
    ev = c.evento()
    numero = (ev.get("pull_request") or {}).get("number") or (int(sys.argv[1]) if len(sys.argv) > 1 else None)
    if not numero:
        print("Uso: verifica.py NUMERO (nella CI il numero viene dall'evento)")
        sys.exit(2)
    sys.exit(principale(int(numero)))
