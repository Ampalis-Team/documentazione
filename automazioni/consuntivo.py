#!/usr/bin/env python3
"""Automazione "Consuntivo delle ore" (Norme di Progetto, paragrafo sul
rendiconto delle ore), dallo Sprint 2.

Legge dalla Project Board le issue dello sprint e i campi Ore effettive e Ore di
verifica, in tutti i repository le cui issue stanno nella Project Board (documentazione e
codice): le issue si distinguono per repository e numero, perché i numeri si ripetono
tra un repository e l'altro, e nei messaggi quelle degli altri repository hanno davanti il
nome completo del repository (per esempio Ampalis-Team/nome-del-repository#5); confronta le ore produttive con quelle previste (automazioni/ruoli.toml,
chiave previste, dal Piano di Progetto); ricava il ruolo dal campo Ruolo (se diverso) della issue, se compilato, altrimenti
da persona e sprint (automazioni/ruoli.toml), e le ore di riunione dai verbali del
repository. Scrive in consuntivo/:
- consuntivo.csv: una riga per sprint, componente e ruolo;
- consuntivo-sprint-N.tex: tabella per il consuntivo del Piano di Progetto.
Le ore di orologio sono riunioni, verbali, formazione e altro: le ore di riunione
vengono dai verbali, contando solo chi è nella lista dei partecipanti del gruppo;
verbali, formazione e altro dal foglio Google Sheets, pubblicato come CSV (variabile
FOGLIO_ORE_CSV), l'unico posto in cui si scrivono le ore che un'automazione non può
ricavare.

Ore effettive: dell'assegnatario della issue. Di norma una issue con ore ha un solo
assegnatario e un lavoro di più componenti si divide in sotto-issue; se per eccezione
gli assegnatari sono più di uno, le Ore effettive scritte contano per ciascuno di loro,
ognuno con il proprio ruolo, e il riepilogo lo segnala senza errore.

Ore di verifica (Norme di Progetto 1.9.0, VI13-D16): ogni verificatore scrive la durata di
ogni sua revisione, Request changes o Approve, nel testo della revisione, in una forma
comune con un'unità di tempo o la parola ore (0,5 h, 45 min, 1h30, mezz'ora, oppure la
riga Ore di verifica: 0,5; virgola e punto valgono uguale). Dalle Norme di Progetto 1.10.0
(VI14-D06) la forma richiesta è la riga finale Ore di verifica: X: se il testo ha questa riga
conta solo lei, e le altre durate, per esempio max_age 1h, si ignorano; senza la riga, come
nelle revisioni precedenti, vale la durata scritta nel testo. Il consuntivo legge le
revisioni e i commenti dei verificatori nelle pull request unite che chiudono la issue
(se la issue l'ha chiusa un commit, quella che lo contiene; se è chiusa a mano, quelle
unite che la citano), oppure i commenti con l'esito o con la riga Ore di verifica nella
issue stessa se non ha pull request; le righe citate da un altro testo (>) non contano. Poi
somma le durate per verificatore: ogni pull request si conta una sola volta,
anche se cita più issue. Una revisione con esito senza durata, con più durate o con una
durata oltre otto ore è un dato mancante, segnalato con il collegamento alla revisione,
a meno che lo stesso verificatore abbia scritto la durata in un suo commento nella pull
request; un commento o una revisione Comment senza durata non conta. Solo per le issue
verificate prima di questa regola, senza nessuna durata nelle revisioni, valgono ancora i
campi Ore di verifica e Verificatori, mai sommati alle durate delle revisioni.
Campi (regola precedente): Ore di verifica dei componenti scelti nel campo Verificatori,
se compilato (verifica divisa in parti uguali); altrimenti dei componenti che hanno
approvato la pull request che ha chiuso la issue, divise in parti uguali se sono
più di uno. Se la issue è stata chiusa da un commit (con Closes #N nel messaggio) e
non dalla pull request, gli approvatori sono quelli della pull request unita che
contiene quel commit, oppure, se non c'è, di quella unita che cita la issue; il
riepilogo lo segnala senza errore. Ore di verifica scritte senza nessun verificatore
(campo Verificatori vuoto e nessuna approvazione trovata) sono un dato mancante: non
si contano e si segnalano, invece di perderle. Le ore di verifica contano sempre come lavoro da Verificatore, chiunque
le svolga; le ore effettive con il ruolo del campo Ruolo (se diverso), compilato quando un
componente svolge una issue in un ruolo diverso dal suo, altrimenti con il ruolo
della matrice. L'aggiornamento del Piano di Progetto conta come lavoro da Responsabile,
nello sprint della sua milestone, cioè quello che si chiude (transizione tra sprint).
La durata di riunioni e incontri e la stesura dei verbali non sono ore produttive
(indicazione del docente del 2026-11-30): la durata si ricava dai verbali, la stesura si
scrive nel foglio, colonna Verbali. Nelle issue della stesura di un verbale (titoli che
cominciano con "Scrivere verbale") il consuntivo non legge quindi le Ore effettive, ma
conta le Ore di verifica, che sono lavoro produttivo del Verificatore. Approvazione e
firma dei verbali esterni sono lavoro del Responsabile e si contano come le altre issue.
Le issue madri (con sotto-issue) e le issue chiuse come non pianificate non hanno
ore: non si segnalano come incomplete, ma le ore scritte si contano.

Se a una issue chiusa dello sprint mancano dei dati, il consuntivo si calcola lo
stesso, il riepilogo elenca le issue incomplete e l'esecuzione termina con un
errore; la issue di avviso "Riempire dati riguardanti ore produttive mancanti,
necessarie per il consuntivo (AAAA-MM-GG)", con la data di apertura, si apre o si
aggiorna, e si chiude da sola alla prima esecuzione completa.
Il consuntivo non parte da solo: si avvia a mano a sprint concluso, quando tutte le issue
dello sprint sono chiuse tranne l'aggiornamento del Piano di Progetto, che si chiude dopo.
Finché quella issue non è chiusa con le sue Ore effettive il consuntivo è provvisorio, e il
titolo del riepilogo lo dice; poi il Responsabile dello sprint riesegue la stessa esecuzione
(Re-run all jobs), che conta anche quelle ore e diventa il consuntivo definitivo, con lo
stesso link (VI14-D04). Il titolo dipende dallo stato della issue, non dalla data.
Se nella milestone dello sprint restano altre issue aperte, in qualunque repository della
Project Board, non calcola nulla, le elenca e termina con un errore (con PROVA=1 le elenca e calcola lo stesso).
Variabili: PROJECT_TOKEN (dalla GitHub App), GITHUB_TOKEN, PROGETTO_NUMERO; SPRINT, obbligatoria, è
il numero dello sprint: non si ricava dal giorno, perché una riesecuzione in un altro giorno
usa gli stessi dati di avvio e deve calcolare lo stesso sprint.
"""
from __future__ import annotations

import csv
import json
import datetime as dt
import importlib.util
import os
import re
import sys
import urllib.request
from collections import defaultdict

import comune as c

TITOLO_AVVISO = "Riempire dati riguardanti ore produttive mancanti, necessarie per il consuntivo"
TITOLO_AVVISO_FOGLIO = "Correggere il foglio delle ore di orologio, necessario per il consuntivo"
TITOLO_PIANO = "Aggiornare il Piano di Progetto"
NOTE: list[str] = []                  # segnalazioni senza errore, nel riepilogo
TITOLO_STESURA = "Scrivere verbale"   # stesura nel foglio, non qui; la verifica si conta
CAMPO_RUOLO = "Ruolo (se diverso)"  # campo a scelta della Project Board
USCITA = c.RADICE / "consuntivo"
RE_ORA = re.compile(r"\bOra (\d{1,2})[:.](\d{2}) ?[–-] ?(\d{1,2})[:.](\d{2})")
FINE_PARTECIPANTI = ("Assenti", "Responsabile", "Redattore", "Partecipanti", "Conferma", "Ordine del giorno")
RE_ORARIO = re.compile(r"(\d{1,2})[:.](\d{2})")

# Per ogni pull request servono autore, revisioni (tutti gli esiti, con il testo) e commenti:
# le ore di verifica si leggono lì (VI13-D16)
QUERY = """query($org:String!,$n:Int!,$dopo:String){organization(login:$org){projectV2(number:$n){
 items(first:50,after:$dopo){pageInfo{hasNextPage endCursor} nodes{
  fieldValues(first:30){nodes{  ... on ProjectV2ItemFieldNumberValue{number field{... on ProjectV2Field{name}}}
  ... on ProjectV2ItemFieldSingleSelectValue{name field{... on ProjectV2SingleSelectField{name}}}
  ... on ProjectV2ItemFieldMultiSelectValue{options{id name} field{... on ProjectV2Field{name}}}}}
  content{... on Issue{number title state stateReason url repository{nameWithOwner} milestone{title} assignees(first:5){nodes{login}}
   subIssues(first:1){totalCount}
   commenti:comments(first:50){nodes{url body author{login}}}
   timelineItems(itemTypes:[CLOSED_EVENT],last:1){nodes{... on ClosedEvent{closer{
    ... on PullRequest{...PR}
    ... on Commit{oid associatedPullRequests(first:5){nodes{...PR}}}}}}}
   riferimenti:timelineItems(itemTypes:[CROSS_REFERENCED_EVENT],last:20){nodes{... on CrossReferencedEvent{
    source{... on PullRequest{...PR}}}}}}}}}}}}
fragment PR on PullRequest{number merged url repository{nameWithOwner} author{login}
 reviews(first:30){nodes{state url body author{login}}}
 comments(first:30){nodes{url body author{login}}}}"""


def approvatori(pull_request: dict | None) -> list[str]:
    """Utenti che hanno approvato una pull request (nodo GraphQL)."""
    return sorted({r["author"]["login"] for r in ((pull_request or {}).get("reviews") or {}).get("nodes", [])
                   if r and r.get("author") and r.get("state", "APPROVED") == "APPROVED"})


def verifica_della_chiusura(closer: dict, riferimenti: list[dict]) -> tuple[list[str], int | None, str]:
    """Approvatori della pull request con cui la issue è stata chiusa, numero della pull
    request e come è stata trovata: "pull request" se l'ha chiusa la pull request,
    "commit" se l'ha chiusa un commit contenuto in una pull request unita, "riferimento"
    se l'ha chiusa un commit e la pull request unita è solo una di quelle che citano la
    issue, "" se non se ne trova nessuna."""
    if "reviews" in closer:                                   # chiusa dalla pull request
        return approvatori(closer), closer.get("number"), "pull request"
    candidate = [(pr, "commit") for pr in (closer.get("associatedPullRequests") or {}).get("nodes", [])
                 if pr and pr.get("merged")]
    if "oid" in closer or not closer:                         # chiusa da un commit, o a mano
        candidate += [(r["source"], "riferimento") for r in riferimenti
                      if r and (r.get("source") or {}).get("merged")]
    for pr, modo in candidate:
        chi = approvatori(pr)
        if chi:
            return chi, pr.get("number"), modo
    return [], None, ""


def pull_request_della_verifica(closer: dict, riferimenti: list[dict]) -> tuple[list[dict], bool]:
    """Pull request unite in cui leggere le ore di verifica di una issue, e se la chiudono
    direttamente: la pull request che l'ha chiusa; se l'ha chiusa un commit, le pull request
    unite che lo contengono; altrimenti (commit fuori da pull request o chiusura a mano) le
    pull request unite che citano la issue."""
    if "reviews" in closer:
        return ([closer] if closer.get("merged", True) else []), True
    dirette = [pr for pr in (closer.get("associatedPullRequests") or {}).get("nodes", []) if pr and pr.get("merged")]
    if dirette:
        return dirette, True
    citanti = [r["source"] for r in riferimenti if r and (r.get("source") or {}).get("merged")]
    return citanti, False


# Durate della verifica scritte nel testo di revisioni e commenti, dalla forma più lunga
_N = r"\d+(?:[.,]\d+)?"
RE_DURATA = re.compile(
    rf"\bore\s+di\s+verifica\s*[:=]?\s*(?P<campo>{_N})(?![\d.,])(?!\s*(?:h(?![a-z])|hr|or[ae]\b|min))"   # Ore di verifica: 0,5
    rf"|(?P<oh>{_N})\s*(?:h|ore|ora)\s*(?:e\s*)?(?P<om>\d{{1,2}})\s*(?:min|minuti|m|')(?![a-z])"  # 1 ora e 30 min
    rf"|(?P<hh>\d+)\s*h\s*(?P<hm>\d{{2}})(?!\d)"                                         # 1h30
    rf"|(?P<ore>{_N})\s*(?:h|hr|hrs|ore|ora|hours?)(?![a-z])"                            # 0,5 h, 2 ore
    rf"|(?P<min>{_N})\s*(?:min|mins|minuti|minuto)(?![a-z])"                             # 45 min
    r"|\b(?P<parole>mezz'?ora|mezza\s+ora|un\s+quarto\s+d'?ora|tre\s+quarti\s+d'?ora|un'?ora)\b",
    re.IGNORECASE)
PAROLE_DURATA = {"mezz'ora": .5, "mezzora": .5, "mezza ora": .5, "un quarto d'ora": .25, "un quarto dora": .25,
                 "tre quarti d'ora": .75, "tre quarti dora": .75, "un'ora": 1.0, "unora": 1.0}
DURATA_MASSIMA = 8          # ore: oltre, la durata non è plausibile
# Riga "Ore di verifica: X" della struttura delle revisioni (VI14-D06), anche in un elenco o in grassetto
RE_RIGA_ORE = re.compile(r"^[ \t-]*(ore[ \t]+di[ \t]+verifica[ \t]*(?:[:=]|(?=\d)).*)$", re.IGNORECASE | re.MULTILINE)


def durate(testo: str | None) -> list[float]:
    """Durate, in ore, scritte in un testo. Se c'è la riga Ore di verifica conta solo quella,
    anche quando il suo valore non si legge. Un numero senza unità, fuori da quella riga, non conta,
    e nemmeno le righe citate da un altro testo (che cominciano con >)."""
    numero = lambda x: float(x.replace(",", "."))
    testo = re.sub(r"^[ \t]*>.*$", "", (testo or "").replace("\u2019", "'"), flags=re.MULTILINE)
    righe = RE_RIGA_ORE.findall(testo.replace("*", "").replace("_", "").replace("`", ""))
    testi = [riga.rstrip(" \t\r.;,") for riga in righe] or [testo]
    trovate = []
    for m in [m for t in testi for m in RE_DURATA.finditer(t)]:
        g = m.groupdict()
        if g["campo"]:
            trovate.append(numero(g["campo"]))
        elif g["oh"]:
            trovate.append(numero(g["oh"]) + int(g["om"]) / 60)
        elif g["hh"]:
            trovate.append(int(g["hh"]) + int(g["hm"]) / 60)
        elif g["ore"]:
            trovate.append(numero(g["ore"]))
        elif g["min"]:
            trovate.append(numero(g["min"]) / 60)
        else:
            trovate.append(PAROLE_DURATA[re.sub(r"\s+", " ", g["parole"].lower())])
    return [round(d, 2) for d in trovate]


def chiave_pr(pr: dict) -> tuple[str, int]:
    return ((pr.get("repository") or {}).get("nameWithOwner") or c.REPO, pr.get("number"))


def ore_dalle_revisioni(pr: dict) -> tuple[list[tuple[str, float]], list[str]]:
    """Ore di verifica scritte in una pull request: coppie (utente, ore) e problemi. Contano le
    revisioni e i commenti di chi ha fatto almeno una revisione, tranne l'autore e i bot."""
    autore = ((pr.get("author") or {}).get("login") or "").lower()
    revisioni = [r for r in (pr.get("reviews") or {}).get("nodes", []) if r and r.get("author")]
    revisori = {r["author"]["login"] for r in revisioni
                if r["author"]["login"].lower() != autore and not r["author"]["login"].endswith("[bot]")}
    ore, problemi = [], []
    commenti = [x for x in (pr.get("comments") or {}).get("nodes", []) if x and (x.get("author") or {}).get("login") in revisori]
    con_commento = {x["author"]["login"] for x in commenti if len(durate(x.get("body"))) == 1}
    for r in revisioni:
        chi = r["author"]["login"]
        if chi not in revisori:
            continue
        trovate = durate(r.get("body"))
        esito = r.get("state") in ("APPROVED", "CHANGES_REQUESTED")
        if len(trovate) == 1 and trovate[0] <= DURATA_MASSIMA:
            ore.append((chi, trovate[0]))
        elif not trovate and not esito:
            continue                                  # revisione Comment senza durata: non conta
        elif chi in con_commento and esito:
            continue                                  # durata scritta poi in un commento
        elif not trovate:
            problemi.append(f"la revisione di @{chi} non ha la durata della verifica ({r.get('url')})")
        elif len(trovate) > 1:
            elenco = "; ".join(f"{d:g} h".replace(".", ",") for d in trovate)
            problemi.append(f"la revisione di @{chi} ha più durate ({elenco}): scriverne una sola "
                            f"in un commento ({r.get('url')})")
        else:
            problemi.append(f"la revisione di @{chi} ha una durata non plausibile, oltre {DURATA_MASSIMA} ore "
                            f"({trovate[0]:g} h; {r.get('url')})")
    for x in commenti:
        trovate = durate(x.get("body"))
        if len(trovate) == 1 and trovate[0] <= DURATA_MASSIMA:
            ore.append((x["author"]["login"], trovate[0]))
        elif trovate:
            problemi.append(f"il commento di @{x['author']['login']} ha più durate o una durata non plausibile "
                            f"({x.get('url')})")
    return ore, problemi


# Esito in un commento: Verificato., le correzioni "- C1 - [luogo]: ..." (VI14-D06) o, prima, "D1 -- ..."
RE_ESITO = re.compile(r"\bverificat[oa]\b|^[\s-]*C\d+\s*-|^\s*D\d+\s*--", re.IGNORECASE | re.MULTILINE)


def ore_dai_commenti(commenti: list[dict], assegnatari: list[str]) -> tuple[list[tuple[str, float]], list[str]]:
    """Ore di verifica nei commenti con l'esito di una issue senza pull request (impostazioni
    senza file): contano i commenti di chi non è assegnatario con l'esito, Verificato. o
    l'elenco delle correzioni, oppure con la riga Ore di verifica."""
    esclusi = {a.lower() for a in assegnatari}
    ore, problemi = [], []
    for x in commenti:
        chi = (x.get("author") or {}).get("login") or ""
        corpo = x.get("body") or ""
        if (not chi or chi.lower() in esclusi or chi.endswith("[bot]")
                or not (RE_ESITO.search(corpo) or RE_RIGA_ORE.search(corpo))):
            continue
        trovate = durate(x.get("body"))
        if len(trovate) == 1 and trovate[0] <= DURATA_MASSIMA:
            ore.append((chi, trovate[0]))
        else:
            problemi.append(f"il commento con l'esito di @{chi} non ha una sola durata plausibile ({x.get('url')})")
    return ore, problemi


def nomi_opzioni(valore) -> list[str]:
    """Nomi delle opzioni scelte in un campo a scelta (singola o multipla), come li
    restituisce l'API REST dei progetti."""
    if not valore:
        return []
    if isinstance(valore, str):
        return [valore]
    opzioni = valore.get("options") if isinstance(valore, dict) and "options" in valore else [valore]
    nomi = []
    for o in opzioni or []:
        n = o.get("name") if isinstance(o, dict) else o
        n = n.get("raw") if isinstance(n, dict) else n
        if n:
            nomi.append(n)
    return nomi


def riferimento(repo: str, numero: int) -> str:
    """Come si cita una issue nei messaggi: #N per il repository in cui gira il consuntivo
    (la documentazione), owner/repository#N per gli altri, che GitHub collega alla issue
    anche nella issue di avviso."""
    return f"#{numero}" if repo == c.REPO else f"{repo}#{numero}"


def repo_da_url(url: str | None) -> str | None:
    """Nome owner/repo dall'indirizzo API di un repository (.../repos/owner/repo)."""
    if url and "/repos/" in url:
        return url.split("/repos/", 1)[1].strip("/")
    return None


def campi_rest(org: str, n: int) -> dict[tuple, dict]:
    """Valori dei campi delle ore per repository e numero di issue, letti con l'API REST dei progetti.
    Ore effettive, Ore di verifica, Verificatori e Ruolo (se diverso) sono campi delle
    issue dell'organizzazione (issue fields) mostrati nella Project Board: l'API GraphQL
    non li restituisce tra i valori degli elementi del progetto, l'API REST sì."""
    campi = c.richiesta("GET", f"/orgs/{org}/projectsV2/{n}/fields?per_page=100", token="PROJECT_TOKEN") or []
    cercati = {"Ore effettive", "Ore di verifica", "Verificatori", "Verificatore", CAMPO_RUOLO}
    ids = [str(f["id"]) for f in campi if f.get("name") in cercati]
    if not ids:
        return {}
    url = f"{c.API}/orgs/{org}/projectsV2/{n}/items?per_page=100&fields={','.join(ids)}"
    valori: dict[tuple, dict] = {}
    while url:
        req = urllib.request.Request(url, headers={
            "Authorization": f"Bearer {c._token('PROJECT_TOKEN')}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "ampalis-automazioni",
        })
        with urllib.request.urlopen(req, timeout=30) as r:
            elementi_rest = json.loads(r.read().decode() or "[]")
            link = r.headers.get("Link") or ""
        for e in elementi_rest:
            contenuto = e.get("content") or {}
            numero = contenuto.get("number")
            if e.get("content_type") == "Issue" and numero is not None:
                repo = (repo_da_url(contenuto.get("repository_url"))
                        or (contenuto.get("repository") or {}).get("full_name"))
                valori[(repo, numero)] = {f.get("name"): f.get("value") for f in e.get("fields") or []}
        prossima = re.search(r'<([^>]+)>;\s*rel="next"', link)
        url = prossima.group(1) if prossima else None
    return valori


def unisci_campi(voce: dict, valori: dict | None) -> None:
    """Completa una voce con i valori letti dall'API REST, quando ci sono."""
    if not valori:
        return
    if valori.get("Ore effettive") is not None:
        voce["effettive"] = valori["Ore effettive"]
    if valori.get("Ore di verifica") is not None:
        voce["verifica"] = valori["Ore di verifica"]
    scelti = nomi_opzioni(valori.get("Verificatori")) or nomi_opzioni(valori.get("Verificatore"))
    if scelti:
        voce["verificatori_campo"] = scelti
    ruolo = nomi_opzioni(valori.get(CAMPO_RUOLO))
    if ruolo:
        voce["ruolo"] = ruolo[0]


def elementi() -> list[dict]:
    org, n = c.REPO.split("/")[0], int(os.environ["PROGETTO_NUMERO"])
    tutti, dopo = [], None
    while True:
        dati = c.graphql(QUERY, {"org": org, "n": n, "dopo": dopo})["organization"]["projectV2"]["items"]
        for nodo in dati["nodes"]:
            issue = nodo.get("content") or {}
            if "number" not in issue:
                continue                           # pull request o bozza
            campi = {v["field"]["name"]: v["number"] for v in nodo["fieldValues"]["nodes"] if v and "number" in v}
            scelte = {v["field"]["name"]: v["name"] for v in nodo["fieldValues"]["nodes"]
                      if v and "name" in v and v.get("field")}
            multi = {v["field"]["name"]: [o["name"] for o in v.get("options", [])]
                     for v in nodo["fieldValues"]["nodes"]
                     if v and "options" in v and v.get("field")}
            chiusura = issue["timelineItems"]["nodes"]
            closer = (chiusura[0].get("closer") or {}) if chiusura else {}
            riferimenti = (issue.get("riferimenti") or {}).get("nodes", [])
            verificatori, pull_request, modo = verifica_della_chiusura(closer, riferimenti)
            pr_verifica, dirette = pull_request_della_verifica(closer, riferimenti)
            repo = (issue.get("repository") or {}).get("nameWithOwner") or c.REPO
            tutti.append({
                "repo": repo, "rif": riferimento(repo, issue["number"]),
                "numero": issue["number"], "titolo": issue["title"], "stato": issue["state"],
                "senza_ore": issue.get("stateReason") == "NOT_PLANNED"
                             or bool((issue.get("subIssues") or {}).get("totalCount")),
                "verificatori_campo": (multi.get("Verificatori")
                                       or ([scelte["Verificatore"]] if scelte.get("Verificatore") else [])),
                "ruolo": scelte.get(CAMPO_RUOLO),
                "milestone": (issue.get("milestone") or {}).get("title"),
                "assegnatari": [a["login"] for a in issue["assignees"]["nodes"]],
                "verificatori": verificatori,
                "pull_request": pull_request,
                "modo": modo,
                "pr_verifica": pr_verifica,
                "pr_dirette": dirette,
                "commenti": [x for x in (issue.get("commenti") or {}).get("nodes", []) if x],
                "effettive": campi.get("Ore effettive"),
                "verifica": campi.get("Ore di verifica"),
            })
        if not dati["pageInfo"]["hasNextPage"]:
            break
        dopo = dati["pageInfo"]["endCursor"]
    valori = campi_rest(org, n)
    for voce in tutti:              # repository e numero; senza repository solo se l'API non lo dà
        unisci_campi(voce, valori.get((voce["repo"], voce["numero"])) or valori.get((None, voce["numero"])))
    return tutti


def minuti(h: str, m: str) -> int:
    return int(h) * 60 + int(m)


def presenze(testo: str, ruoli: dict) -> list[tuple[str, int | None, int | None]]:
    """Componenti presenti secondo il campo Partecipanti del verbale: nei verbali
    esterni conta solo la lista "Partecipanti Ampalis Team", non i campi
    Responsabile e Redattore. Chi è presente solo in parte si scrive con l'orario
    tra parentesi, per esempio "Mario Rossi (dalle 17:00)", "(fino alle 18:00)" o
    "(dalle 16:30 alle 18:00)": restituisce nome, inizio e fine in minuti (None se
    coincidono con quelli della riunione). Gli spazi vengono ignorati perché
    l'estrazione PDF può inserirli all'interno di intestazioni e nomi."""
    testo = re.sub(r"\s+", "", testo)
    chiave = "PartecipantiAmpalisTeam"
    inizio = testo.find(chiave)
    inizio = inizio + len(chiave) if inizio >= 0 else testo.find("Partecipanti") + len("Partecipanti")
    if inizio < len("Partecipanti"):
        return []
    confini = (testo.find(re.sub(r"\s+", "", k), inizio) for k in FINE_PARTECIPANTI)
    fine = min((i for i in confini if i >= 0), default=len(testo))
    lista = testo[inizio:fine]
    risultato = []
    for nome in ruoli["componenti"]:
        nome_compattato = re.sub(r"\s+", "", nome)
        i = lista.find(nome_compattato)
        if i < 0:
            continue
        dopo = lista[i + len(nome_compattato):]
        da = a = None
        if dopo.startswith("("):
            parentesi = dopo[1:dopo.find(")")] if ")" in dopo else ""
            orari = RE_ORARIO.findall(parentesi)
            if "dalle" in parentesi and orari:
                da = minuti(*orari[0])
                if len(orari) > 1:
                    a = minuti(*orari[1])
            elif "alle" in parentesi and orari:
                a = minuti(*orari[0])
        risultato.append((nome, da, a))
    return risultato


def ore_riunioni(ruoli: dict, sprint: dict) -> tuple[dict[str, float], list[str]]:
    """Ore di riunioni e incontri per componente, dai verbali dello sprint, e
    righe di riepilogo (verbale, durata, presenti)."""
    spec = importlib.util.spec_from_file_location("genera", c.RADICE / "vista-web" / "genera.py")
    genera = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(genera)
    ore, righe = defaultdict(float), []
    inizio, fine = c.data(sprint["inizio"]), c.data(sprint["fine"])
    for pdf in sorted(c.RADICE.glob("documentazione-*/verbali-*/*_verbale-*.pdf")):
        giorno = dt.date(int(pdf.name[:4]), int(pdf.name[4:6]), int(pdf.name[6:8]))
        if not inizio <= giorno <= fine:
            continue
        testo = " ".join(" ".join(genera.leggi_pdf(pdf)[0][:4]).split())
        m = RE_ORA.search(testo)
        if not m:
            righe.append(f"| {pdf.name} | orario non trovato | |")
            continue
        h1, m1, h2, m2 = m.groups()
        t1, t2 = minuti(h1, m1), minuti(h2, m2)
        presenti = presenze(testo, ruoli)
        nomi = []
        for nome, da, a in presenti:
            durata = ((a or t2) - (da or t1)) / 60
            ore[nome] += max(durata, 0)
            nomi.append(nome if da is None and a is None else f"{nome} ({durata:.2f} h)".replace(".", ","))
        durata_riunione = f"{(t2 - t1) / 60:.2f}".replace(".", ",")
        righe.append(f"| {pdf.name} | {durata_riunione} h | {', '.join(nomi) or 'nessuno'} |")
    return ore, righe


def ore_foglio(ruoli: dict, sprint: dict) -> tuple[dict[str, tuple[float, float, float]], list[str]]:
    """Verbali, formazione e altro per componente dal foglio Google Sheets, pubblicato come
    CSV (File, Condividi, Pubblica sul web, scheda delle ore, formato CSV).
    L'indirizzo è nella variabile del repository FOGLIO_ORE_CSV. Il foglio ha una
    riga per componente e per sprint, con le colonne Sprint (2, S2 o Sprint 2),
    Componente, Verbali, Formazione e Altro; le altre colonne si ignorano. Se manca la
    colonna Verbali, formazione e altro si leggono lo stesso e il problema si segnala. L'indirizzo è quello
    del formato CSV (.../pub?...&output=csv), non quello della pagina web (pubhtml)."""
    url = os.environ.get("FOGLIO_ORE_CSV", "")
    if not url:
        return {}, ["manca la variabile del repository FOGLIO_ORE_CSV con l'indirizzo del foglio pubblicato: verbali, formazione e altro non sono stati letti"]
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            testo = r.read().decode("utf-8-sig")
    except OSError as e:
        return {}, [f"il foglio pubblicato non si raggiunge ({e}): controllate che sia ancora pubblicato e che l'indirizzo in FOGLIO_ORE_CSV sia giusto"]
    righe = list(csv.reader(testo.splitlines()))
    intestazione = next((i for i, r in enumerate(righe)
                         if {"Sprint", "Componente", "Formazione", "Altro"} <= {x.strip() for x in r}), None)
    if intestazione is None:
        if "<html" in testo[:2000].lower():
            return {}, ["FOGLIO_ORE_CSV punta alla pagina web del foglio (pubhtml), non al file CSV: in Pubblica sul web "
                        "va scelto il formato Valori separati da virgola (.csv) e salvato quell'indirizzo"]
        return {}, ["nel foglio pubblicato manca la riga d'intestazione con le colonne Sprint, Componente, Formazione e Altro"]
    col = {x.strip(): i for i, x in enumerate(righe[intestazione])}
    problemi = []
    if "Verbali" not in col:
        problemi.append("nel foglio manca la colonna Verbali (ore di orologio per la stesura dei "
                        "verbali), accanto a Formazione e Altro")

    def numero(x: str) -> float:
        x = x.strip().replace(".", "").replace(",", ".") if "," in x else x.strip()
        return float(x) if x else 0.0

    ore = defaultdict(lambda: [0.0, 0.0, 0.0])        # verbali, formazione, altro
    for r in righe[intestazione + 1:]:
        # la colonna Sprint può valere "2", "S2" o "Sprint 2": conta solo il numero
        if len(r) <= max(col.values()) or re.sub(r"\D", "", r[col["Sprint"]]) != str(sprint["numero"]):
            continue
        nome = r[col["Componente"]].strip()
        if nome not in ruoli["componenti"]:
            problemi.append(f"riga dello Sprint {sprint['numero']} con il componente \"{nome}\", che non corrisponde a nessun nome di automazioni/ruoli.toml: va scelto dal menu a tendina")
            continue
        try:
            if "Verbali" in col and len(r) > col["Verbali"]:
                ore[nome][0] += numero(r[col["Verbali"]])
            ore[nome][1] += numero(r[col["Formazione"]])
            ore[nome][2] += numero(r[col["Altro"]])
        except ValueError:
            problemi.append(f"riga dello Sprint {sprint['numero']} di {nome}: Verbali, Formazione o Altro non è un numero")
    return {n: tuple(v) for n, v in ore.items()}, problemi


SIGLE = {esteso: sigla for sigla, esteso in c.RUOLI_ESTESI.items()}   # "Analista" -> "An"
VERIFICA = "Ve"                       # le ore di verifica sono sempre da Verificatore


def calcola(ruoli: dict, sprint: dict, voci: list[dict]) -> tuple[dict, list[str]]:
    """Ore produttive per (componente, ruolo) e problemi trovati. Nelle issue della stesura
    dei verbali si contano solo le Ore di verifica: la stesura è nel foglio."""
    numero = sprint["numero"]
    tot = defaultdict(lambda: {"produttive": 0.0})
    problemi = []
    del_sprint = [v for v in voci if v["milestone"] == f"Sprint {numero}"]
    # Pull request che chiudono direttamente una issue dello sprint: le sue ore di verifica vanno a
    # quella issue, non a un'altra che la cita soltanto; ogni pull request si conta una volta
    dirette = {chiave_pr(pr) for v in del_sprint if v.get("pr_dirette") for pr in v.get("pr_verifica", [])}
    contate: set[tuple[str, int]] = set()
    for v in voci:
        if v["milestone"] != f"Sprint {numero}":
            continue
        stesura = v["titolo"].startswith(TITOLO_STESURA)   # stesura nel foglio: solo la verifica è produttiva

        def aggiungi(chi: str, ruolo: str, ore: float) -> None:
            tot[(chi, ruolo)]["produttive"] += ore
        ruolo_forzato = "Re" if v["titolo"].startswith(TITOLO_PIANO) else None
        if not v["assegnatari"] and not stesura:
            if v["stato"] == "CLOSED" and not v["senza_ore"]:
                problemi.append(f"{v['rif']}: nessun assegnatario")
            continue
        nomi = []
        for utente in v["assegnatari"]:
            nome = c.nome_di(ruoli, utente)
            if nome:
                nomi.append(nome)
            else:
                problemi.append(f"{v['rif']}: {utente} non è in automazioni/ruoli.toml")
        if not nomi and not stesura:
            continue
        ruolo_scelto = SIGLE.get(v.get("ruolo") or "")
        if v.get("ruolo") and not ruolo_scelto:
            problemi.append(f"{v['rif']}: il campo {CAMPO_RUOLO} vale {v['ruolo']}, che non è un ruolo")
        if v["stato"] != "CLOSED":
            continue
        if stesura:
            if v["effettive"]:
                NOTE.append(f"{v['rif']}: Ore effettive {v['effettive']:g} non contate, perché la stesura "
                            "dei verbali va nel foglio, colonna Verbali")
        elif v["effettive"] is None:
            if not v["senza_ore"]:
                chi = " ".join(f"@{u}" for u in v["assegnatari"])
                problemi.append(f"{v['rif']} *{v['titolo']}*: mancano le Ore effettive ({chi})")
        else:
            if len(nomi) > 1:           # eccezione: le ore scritte contano per ciascun assegnatario
                NOTE.append(f"{v['rif']}: {len(nomi)} assegnatari ({', '.join(nomi)}), "
                            f"Ore effettive {v['effettive']}, contate per ciascuno")
            for nome in nomi:
                ruolo = ruolo_forzato or ruolo_scelto or sprint["ruoli"][nome]
                aggiungi(nome, ruolo, v["effettive"])
        # Ore di verifica scritte nelle revisioni (VI13-D16); i campi solo per le verifiche precedenti
        ore_rev, problemi_rev = [], []
        pr_contate, pr_saltate = [], []
        for pr in v.get("pr_verifica", []):
            chiave = chiave_pr(pr)
            if chiave in contate or (not v.get("pr_dirette") and chiave in dirette):
                pr_saltate.append(chiave)
                continue
            contate.add(chiave)
            pr_contate.append(chiave)
            ore, trovati = ore_dalle_revisioni(pr)
            ore_rev += ore
            problemi_rev += trovati
        if not v.get("pr_verifica"):
            ore_rev, problemi_rev = ore_dai_commenti(v.get("commenti", []), v["assegnatari"])
        if v["senza_ore"]:
            problemi_rev = []
        problemi_rev = [f"{v['rif']} *{v['titolo']}*: {p}" for p in problemi_rev]
        if pr_saltate and not pr_contate:
            # le pull request della issue sono già contate con un'altra issue: nessuna ora da aggiungere
            NOTE.append(f"{v['rif']}: ore di verifica già contate con la issue chiusa da "
                        + ", ".join(riferimento(*k) for k in pr_saltate))
        elif ore_rev:
            if v["verifica"] is not None or v["verificatori_campo"]:
                NOTE.append(f"{v['rif']}: campi Ore di verifica e Verificatori non contati, perché valgono le "
                            "durate scritte nelle revisioni")
            if not v.get("pr_dirette") and pr_contate:
                NOTE.append(f"{v['rif']}: chiusa senza la sua pull request, ore di verifica lette in "
                            + ", ".join(riferimento(*k) for k in pr_contate))
            for utente, ore in ore_rev:
                vn = c.nome_di(ruoli, utente)
                if vn:
                    aggiungi(vn, VERIFICA, ore)
                else:
                    problemi.append(f"{v['rif']}: {utente} ha scritto ore di verifica ma non è in automazioni/ruoli.toml")
            problemi += problemi_rev
        elif problemi_rev and v["verifica"] is None and not v["verificatori_campo"]:
            problemi += problemi_rev               # revisioni con esito senza durata, e nessun campo
        elif v["verificatori_campo"]:              # verifica divisa in parti uguali tra i verificatori selezionati
            validi = []
            for verificatore in v["verificatori_campo"]:
                if verificatore not in sprint["ruoli"]:
                    problemi.append(f"{v['rif']}: Verificatori contiene {verificatore}, che non è in automazioni/ruoli.toml")
                else:
                    validi.append(verificatore)
            if v["verifica"] is None:
                if not v["senza_ore"] and validi:
                    problemi.append(f"{v['rif']} *{v['titolo']}*: mancano le Ore di verifica ({', '.join(validi)})")
            else:
                for verificatore in validi:
                    aggiungi(verificatore, VERIFICA, v["verifica"] / len(validi))
        elif v["verificatori"]:
            if v.get("modo") in ("commit", "riferimento") and v["verifica"] is not None:
                come = "chiusa da un commit" if v["modo"] == "commit" else "chiusa senza la sua pull request"
                NOTE.append(f"{v['rif']}: {come}, Ore di verifica di chi ha approvato "
                            f"la pull request #{v['pull_request']}")
            if v["verifica"] is None:
                if not v["senza_ore"]:
                    chi = " ".join(f"@{u}" for u in v["verificatori"])
                    problemi.append(f"{v['rif']} *{v['titolo']}*: mancano le Ore di verifica ({chi})")
            else:
                for u in v["verificatori"]:
                    vn = c.nome_di(ruoli, u)
                    if vn:
                        aggiungi(vn, VERIFICA, v["verifica"] / len(v["verificatori"]))
                    else:
                        problemi.append(f"{v['rif']}: {u} ha approvato la pull request ma non è "
                                        "in automazioni/ruoli.toml")
        elif v["verifica"]:                      # ore di verifica senza nessun verificatore: dato mancante
            chi = " ".join(f"@{u}" for u in v["assegnatari"])
            problemi.append(f"{v['rif']} *{v['titolo']}*: Ore di verifica {v['verifica']:g} senza verificatore "
                            f"(nessuna approvazione trovata): scegliere chi ha verificato nel campo Verificatori ({chi})")
    return tot, problemi


def scrivi(ruoli: dict, sprint: dict, tot: dict, riunioni: dict, foglio: dict) -> list[list]:
    USCITA.mkdir(exist_ok=True)
    righe = []
    for nome in ruoli["componenti"]:
        previste = sprint.get("previste", {}).get(nome, {})
        chiavi = list({k for k in tot if k[0] == nome} | {(nome, sprint["ruoli"][nome])}
                      | {(nome, r) for r in previste})
        for i, (n, ruolo) in enumerate(sorted(chiavi, key=lambda k: k[1] != sprint["ruoli"][nome])):
            t = tot.get((n, ruolo), {"produttive": 0})
            costo = t["produttive"] * ruoli["costi"][ruolo]
            riun = riunioni.get(n, 0) if i == 0 else 0
            verb, form, altro = foglio.get(n, (0, 0, 0)) if i == 0 else (0, 0, 0)
            righe.append([sprint["numero"], n, c.RUOLI_ESTESI[ruolo], round(previste.get(ruolo, 0), 2),
                          round(t["produttive"], 2), round(costo, 2), round(riun, 2), round(verb, 2),
                          round(form, 2), round(altro, 2), round(t["produttive"] + riun + verb + form + altro, 2)])
    with open(USCITA / "consuntivo.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["sprint", "componente", "ruolo", "ore_previste", "ore_produttive", "costo_euro",
                    "riunioni", "verbali", "formazione", "altro", "ore_di_orologio"])
        w.writerows(righe)

    def num(x: float) -> str:
        return f"{x:.2f}".rstrip("0").rstrip(".").replace(".", ",") if x else "0"

    def euro(x: float) -> str:
        return f"{x:,.2f}".replace(",", " ").replace(".", ",").replace(" ", ".")
    tex = [r"% Generato da automazioni/consuntivo.py: non modificare a mano",
           r"\begin{tabular}{L{2.8cm} L{2.1cm} r r r r r r r r}", r"\toprule",
           r" & & \multicolumn{3}{c}{\intestazione{Ore produttive e costo}} & "
           r"\multicolumn{5}{c}{\intestazione{Ore di orologio}} \\",
           r"\cmidrule(lr){3-5} \cmidrule(lr){6-10}",
           r"\intestazione{Componente} & \intestazione{Ruolo} & \intestazione{Previste} & "
           r"\intestazione{Effettive} & \intestazione{Costo} & \intestazione{Riun.} & \intestazione{Verb.} & "
           r"\intestazione{Form.} & \intestazione{Altro} & \intestazione{Totale} \\", r"\midrule"]
    for _, n, ruolo, prev, ore, costo, riun, verb, form, altro, orol in righe:
        tex.append(rf"{n} & {ruolo} & {num(prev)} & {num(ore)} & \euro{{{euro(costo)}}} & "
                   rf"{num(riun)} & {num(verb)} & {num(form)} & {num(altro)} & {num(orol)} \\")
    somma = [sum(r[k] for r in righe) for k in range(3, 11)]
    tex += [r"\midrule",
            rf"Totale & & {num(somma[0])} & {num(somma[1])} & \euro{{{euro(somma[2])}}} & {num(somma[3])} & "
            rf"{num(somma[4])} & {num(somma[5])} & {num(somma[6])} & {num(somma[7])} \\",
            r"\bottomrule", r"\end{tabular}"]
    (USCITA / f"consuntivo-sprint-{sprint['numero']}.tex").write_text("\n".join(tex) + "\n", encoding="utf-8")
    return righe


def avviso(titolo: str, introduzione: str, problemi: list[str], ruoli: dict, sprint: dict) -> None:
    """Apre o aggiorna la issue di avviso con il titolo dato (più la data di
    apertura), oppure la chiude quando i problemi sono risolti."""
    aperte = [i for i in c.pagine(f"/repos/{c.REPO}/issues?state=open&labels=infrastructure")
              if i["title"].startswith(titolo) and "pull_request" not in i]
    amm = c.utente_di(ruoli, next(n for n, r in sprint["ruoli"].items() if r == "Am"))
    if problemi:
        corpo = (f"{introduzione} Dopo la correzione rieseguite l'automazione (Actions, *Consuntivo delle ore*, "
                 f"Run workflow, oppure Re-run jobs sull'ultima esecuzione). @{amm}\n\n"
                 + "\n".join(f"- {p}" for p in problemi))
        if aperte:
            c.richiesta("PATCH", f"/repos/{c.REPO}/issues/{aperte[0]['number']}", {"body": corpo})
        else:
            c.richiesta("POST", f"/repos/{c.REPO}/issues", {"title": f"{titolo} ({c.oggi()})", "body": corpo,
                                                          "labels": ["infrastructure", "automatic"]})
    else:
        for i in aperte:
            c.richiesta("POST", f"/repos/{c.REPO}/issues/{i['number']}/comments",
                        {"body": "Dati completi: consuntivo calcolato."})
            c.richiesta("PATCH", f"/repos/{c.REPO}/issues/{i['number']}", {"state": "closed"})


def piano_da_concludere(sprint: dict, voci: list[dict]) -> str | None:
    """Perché il consuntivo è ancora provvisorio (VI14-D04), o None se è definitivo: è definitivo
    quando le issue dell'aggiornamento del Piano di Progetto nella milestone dello sprint sono
    tutte chiuse con le loro Ore effettive."""
    piani = [v for v in voci if v["milestone"] == f"Sprint {sprint['numero']}"
             and v["titolo"].startswith(TITOLO_PIANO)
             and not (v["stato"] == "CLOSED" and v["senza_ore"])]          # non le issue scartate
    if not piani:
        return "nella milestone dello sprint non c'è la issue dell'aggiornamento del Piano di Progetto"
    aperte = [v["rif"] for v in piani if v["stato"] != "CLOSED"]
    if aperte:
        return f"la issue dell'aggiornamento del Piano di Progetto ({', '.join(aperte)}) è ancora aperta"
    senza = [v["rif"] for v in piani if v["effettive"] is None]
    if senza:
        return f"la issue dell'aggiornamento del Piano di Progetto ({', '.join(senza)}) è chiusa senza Ore effettive"
    return None


def issue_aperte(sprint: dict, voci: list[dict]) -> list[tuple[str, str]]:
    """Issue ancora aperte nella milestone dello sprint, tranne l'aggiornamento del Piano di
    Progetto, che si chiude dopo il consuntivo: quelle della Project Board, di qualunque
    repository (documentazione e codice), più quelle del repository della documentazione
    che non fossero ancora nella Project Board. Restituisce riferimento e titolo."""
    titolo = f"Sprint {sprint['numero']}"
    aperte = {(v["repo"], v["numero"]): (v["rif"], v["titolo"]) for v in voci
              if v["stato"] == "OPEN" and v["milestone"] == titolo and not v["titolo"].startswith(TITOLO_PIANO)}
    numero = next((m["number"] for m in c.pagine(f"/repos/{c.REPO}/milestones?state=all")
                   if m["title"] == titolo), None)
    if numero is not None:
        for i in c.pagine(f"/repos/{c.REPO}/issues?state=open&milestone={numero}"):
            if "pull_request" not in i and not i["title"].startswith(TITOLO_PIANO):
                aperte.setdefault((c.REPO, i["number"]), (riferimento(c.REPO, i["number"]), i["title"]))
    return [aperte[k] for k in sorted(aperte, key=lambda k: (k[0] != c.REPO, k[0], k[1]))]


def principale() -> int:
    if not os.environ.get("PROJECT_TOKEN") or not os.environ.get("PROGETTO_NUMERO"):
        c.riepilogo("Manca il token della GitHub App (variabile APP_CLIENT_ID e secret "
                    "APP_PRIVATE_KEY) o la variabile PROGETTO_NUMERO: automazione non ancora "
                    "configurata (automazioni/README.md).")
        return 0
    ruoli = c.carica_ruoli()
    scelto = os.environ.get("SPRINT", "").strip()
    sprint = c.sprint_numero(ruoli, int(scelto)) if scelto.isdecimal() else None
    if not sprint:
        c.riepilogo("Consuntivo non calcolato: il dato di avvio Numero dello sprint deve essere il numero di uno "
                    f"sprint di automazioni/ruoli.toml, per esempio 4 (ricevuto: \"{scelto}\").")
        c.errore(f"numero dello sprint non valido: \"{scelto}\"")
        return 1
    voci = elementi()
    aperte = issue_aperte(sprint, voci)
    if aperte:
        testo = (f"### Consuntivo dello Sprint {sprint['numero']}: issue ancora aperte\n\n"
                 "Il consuntivo si avvia quando tutte le issue dello sprint sono chiuse, tranne "
                 "l'aggiornamento del Piano di Progetto. Sono ancora aperte:\n"
                 + "\n".join(f"- {rif} *{titolo}*" for rif, titolo in aperte))
        if not os.environ.get("PROVA"):
            c.riepilogo(testo + "\n\nConsuntivo non calcolato: va riavviato quando sono chiuse.")
            c.errore(f"Sprint {sprint['numero']}: {len(aperte)} issue ancora aperte, consuntivo non calcolato")
            return 1
        c.riepilogo(testo + "\n\nPROVA: il consuntivo si calcola lo stesso.")
    tot, problemi = calcola(ruoli, sprint, voci)
    riunioni, verbali = ore_riunioni(ruoli, sprint)
    foglio, problemi_foglio = ore_foglio(ruoli, sprint)
    righe = scrivi(ruoli, sprint, tot, riunioni, foglio)
    tabella = ["#### Ore produttive e costo\n", "| Componente | Ruolo | Previste | Effettive | Costo (€) |",
               "|---|---|---|---|---|"]
    tabella += [f"| {r[1]} | {r[2]} | {r[3]} | {r[4]} | {r[5]:.2f} |" for r in righe]
    orologio = {}
    for r in righe:                          # una riga per componente: le voci stanno nella sua prima riga
        o = orologio.setdefault(r[1], [0.0] * 6)
        for k, x in enumerate((r[4], r[6], r[7], r[8], r[9], r[10])):
            o[k] += x
    tabella += ["", "#### Ore di orologio\n",
                "| Componente | Produttive | Riunioni | Verbali | Formazione | Altro | Totale |",
                "|---|---|---|---|---|---|---|"]
    tabella += [f"| {n} | " + " | ".join(f"{x:g}" for x in o) + " |" for n, o in orologio.items()]
    perche = piano_da_concludere(sprint, voci)
    titolo = "Consuntivo provvisorio" if perche else "Consuntivo"
    spiegazione = (f"È provvisorio perché {perche}: le sue ore di stesura e di verifica non sono in queste tabelle. "
                   "Quando la issue è chiusa con le sue Ore effettive, il Responsabile dello sprint riesegue questa "
                   "stessa esecuzione con *Re-run all jobs*, che diventa il consuntivo definitivo con lo stesso "
                   "link.\n\n") if perche else ""
    c.riepilogo(f"### {titolo} dello Sprint {sprint['numero']} ({sprint['inizio']} - {sprint['fine']})\n\n"
                + spiegazione
                + "\n".join(tabella)
                + "\n\n#### Riunioni e incontri, dai verbali\n\n| Verbale | Durata | Presenti |\n|---|---|---|\n"
                + "\n".join(verbali)
                + ("\n\n#### Note\n\n" + "\n".join(f"- {n}" for n in NOTE) if NOTE else ""))
    if not os.environ.get("PROVA"):
        avviso(TITOLO_AVVISO,
               f"Consuntivo dello Sprint {sprint['numero']}: nella Project Board mancano dei campi delle ore "
               "produttive. Ognuno compila i campi delle issue in cui è menzionato.", problemi, ruoli, sprint)
        avviso(TITOLO_AVVISO_FOGLIO,
               f"Consuntivo dello Sprint {sprint['numero']}: il foglio delle ore di orologio ha dei problemi, "
               "quindi verbali, formazione e altro delle righe indicate non sono entrati nel consuntivo.",
               problemi_foglio, ruoli, sprint)
    return c.esci(problemi + problemi_foglio, "Dati mancanti")


if __name__ == "__main__":
    sys.exit(principale())
