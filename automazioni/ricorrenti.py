#!/usr/bin/env python3
"""Automazione "Issue ricorrenti".

Crea le issue delle attività ricorrenti, ognuna dal suo orario (ora di Roma):
- domenica alle 20:00, per il lunedì dopo:
  - la issue del diario di bordo, solo se la data è in automazioni/calendario-diari.toml,
    assegnata al Responsabile dello sprint di quel giorno;
  - nell'ultima settimana di ogni sprint, cioè quando lo sprint successivo comincia entro
    sette giorni dal lunedì, la issue dell'aggiornamento del Piano di Progetto, assegnata
    al Responsabile uscente, con la versione successiva a quella del PDF pubblicato e la
    scadenza al primo giorno del nuovo sprint. Va nella milestone dello sprint che si
    chiude, perché l'aggiornamento e la sua verifica, fatti nella riunione che apre il
    nuovo sprint, contano in quello che si chiude (Norme di Progetto, transizione tra
    sprint); se la milestone non esiste, la issue nasce senza e l'automazione la aggiunge
    appena la milestone c'è;
- lunedì alle 18:00, dopo la riunione: la issue del verbale interno della riunione del
  giorno, senza assegnatario (il redattore si sceglie in riunione e se la assegna);
- martedì alle 20:00, per il mercoledì dopo: la issue del report settimanale per
  l'incontro con M31, assegnata al Responsabile dello sprint di quel giorno;
- mercoledì alle 17:00, dopo l'incontro con M31: la issue del verbale esterno
  dell'incontro del giorno, senza assegnatario, come quella del verbale interno.

GitHub può far partire in ritardo le esecuzioni programmate, anche di ore, o saltarle.
Per questo il workflow parte pochi minuti dopo ogni orario e poi ogni due ore, e lo script
non guarda quale orario lo ha avviato ma l'ora di Roma del momento in cui parte: crea le
issue il cui orario è già passato e che non ci sono ancora, fino alla loro scadenza (il
lunedì per diario di bordo e Piano di Progetto, il giorno dell'incontro per il report,
quattro giorni dopo la riunione o l'incontro per i verbali). Non crea mai una issue prima
del suo orario, né quella di un giorno diverso.
Una issue non si ricrea se ce n'è già una, aperta o chiusa, con lo stesso titolo, oppure
una dello stesso tipo creata dopo l'orario, anche se poi il titolo è stato corretto (per
esempio perché l'incontro ha cambiato giorno). Una issue che non serve si chiude come non
pianificata: se si cancellasse, l'automazione la ricreerebbe fino alla scadenza.
Se l'incontro con M31 cambia giorno o non si tiene, il Responsabile corregge o scarta le
issue del report e del verbale esterno.
Le date degli sprint vengono da automazioni/ruoli.toml: se uno sprint si allunga, basta
aggiornarle lì.
Titoli, descrizione, etichette e milestone seguono le Norme di Progetto; ogni issue creata ha
anche l'etichetta automatic.
Con ADESSO="AAAA-MM-GG HH:MM" si prova un altro momento (con OGGI=AAAA-MM-GG, quel giorno
alle 23:59); con PROVA=1 non crea nulla.
"""
from __future__ import annotations

import datetime as dt
import importlib.util
import os
import sys
from dataclasses import dataclass
from typing import Callable
from zoneinfo import ZoneInfo

import comune as c

ROMA = ZoneInfo("Europe/Rome")

# Inizio dei titoli standard, uguale per tutte le issue dello stesso tipo
DIARIO = "Creare, presentare e pubblicare il diario di bordo del "
PIANO = "Aggiornare il Piano di Progetto alla versione "
VERBALE_INTERNO = "Scrivere verbale interno del "
REPORT = "Creare report settimanale per incontro con M31 del "
VERBALE_ESTERNO = "Scrivere verbale esterno con M31 del "


def adesso() -> dt.datetime:
    """Data e ora di Roma, oppure il momento da provare (ADESSO, oppure OGGI alle 23:59)."""
    forzato = os.environ.get("ADESSO")
    if forzato:
        return dt.datetime.fromisoformat(forzato).replace(tzinfo=ROMA)
    if os.environ.get("OGGI"):
        return dt.datetime.combine(c.oggi(), dt.time(23, 59), ROMA)
    return dt.datetime.now(ROMA)


def milestone(titolo: str) -> int | None:
    for m in c.pagine(f"/repos/{c.REPO}/milestones?state=all"):
        if m["title"] == titolo:
            return m["number"]
    return None


def elenco_issue() -> list[dict]:
    """Issue del repository, aperte e chiuse, senza le pull request.

    L'elenco di GitHub può non comprendere ancora le issue create da pochi minuti: dopo
    l'ultimo numero dell'elenco si leggono una per una le issue successive, finché ce ne sono.
    """
    elementi = c.pagine(f"/repos/{c.REPO}/issues?state=all")
    numero = max((i["number"] for i in elementi), default=0)
    for _ in range(20):
        numero += 1
        try:
            elementi.append(c.richiesta("GET", f"/repos/{c.REPO}/issues/{numero}"))
        except c.ErroreGitHub as e:
            if ": 410 " not in str(e):      # 410: issue cancellata, si passa alla successiva
                break
    return [i for i in elementi if "pull_request" not in i]


def gia_presente(titolo: str, inizio_titolo: str, momento: dt.datetime,
                 issue: list[dict]) -> dict | None:
    """Issue già presente: con lo stesso titolo, aperta o chiusa, oppure dello stesso tipo
    e creata dopo l'orario, anche se in seguito il titolo è stato corretto."""
    for i in issue:
        if i["title"] == titolo:
            return i
    for i in issue:
        creata = dt.datetime.fromisoformat(i["created_at"].replace("Z", "+00:00"))
        if i["title"].startswith(inizio_titolo) and creata >= momento:
            return i
    return None


def crea(titolo: str, corpo: str, etichette: list[str], milestone_n: int | None,
         assegnatari: list[str], inizio_titolo: str, momento: dt.datetime,
         issue: list[dict]) -> str:
    presente = gia_presente(titolo, inizio_titolo, momento, issue)
    if presente:
        return f"- già presente: #{presente['number']} *{presente['title']}*"
    if os.environ.get("PROVA"):
        return f"- da creare: *{titolo}* ({corpo.replace(chr(10), '; ')})"
    dati = {"title": titolo, "body": corpo, "labels": etichette + ["automatic"], "assignees": assegnatari,
            "type": "Task"}
    if milestone_n:
        dati["milestone"] = milestone_n
    try:
        nuova = c.richiesta("POST", f"/repos/{c.REPO}/issues", dati)
    except c.ErroreGitHub:
        dati.pop("type")                     # tipi delle issue non disponibili
        nuova = c.richiesta("POST", f"/repos/{c.REPO}/issues", dati)
    issue.append(nuova)
    return f"- creata #{nuova['number']}: *{titolo}*"


def versione_piano() -> str | None:
    """Versione successiva a quella del Piano di Progetto pubblicato: X.Y.Z -> X.(Y+1).0."""
    pdf = c.RADICE / "documentazione-esterna" / "piano-di-progetto.pdf"
    try:
        spec = importlib.util.spec_from_file_location("genera", c.RADICE / "vista-web" / "genera.py")
        genera = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(genera)
        attuale = genera.versione_copertina(genera.leggi_pdf(pdf)[0])
    except Exception:  # noqa: BLE001 - PDF assente o illeggibile: la issue non si crea
        return None
    if not attuale:
        return None
    x, y, _ = (int(n) for n in attuale.split("."))
    return f"{x}.{y + 1}.0"


def piano_di_progetto(ruoli: dict, sprint: dict, lunedi: dt.date, momento: dt.datetime,
                      issue: list[dict]) -> list[str]:
    """Issue dell'aggiornamento del Piano di Progetto nell'ultima settimana dello sprint,
    nella milestone dello sprint che si chiude."""
    successivo = c.sprint_numero(ruoli, sprint["numero"] + 1)
    if not successivo:
        return []
    inizio = dt.date.fromisoformat(str(successivo["inizio"]))
    righe = []
    m_chiusura = milestone(f"Sprint {sprint['numero']}")
    # issue già aperta senza milestone: riceve la milestone dello sprint che si chiude
    # alla sua scadenza, cioè quello del giorno prima
    for i in issue:
        if i["state"] != "open" or i.get("milestone") or not i["title"].startswith(PIANO):
            continue
        scadenza = c.scadenza(i.get("body") or "")
        destinazione = c.sprint_del_giorno(ruoli, scadenza - dt.timedelta(days=1)) if scadenza else None
        m_dest = milestone(f"Sprint {destinazione['numero']}") if destinazione else None
        if not m_dest:
            continue
        if os.environ.get("PROVA"):
            righe.append(f"- da spostare nella milestone Sprint {destinazione['numero']}: #{i['number']}")
        else:
            c.richiesta("PATCH", f"/repos/{c.REPO}/issues/{i['number']}", {"milestone": m_dest})
            i["milestone"] = {"number": m_dest}
            righe.append(f"- #{i['number']} spostata nella milestone Sprint {destinazione['numero']}")
    if not 0 <= (inizio - lunedi).days <= 7:
        return righe
    versione = versione_piano()
    if not versione:
        return righe + ["- Piano di Progetto: versione pubblicata non trovata, issue non creata"]
    uscente = c.utente_di(ruoli, c.responsabile(ruoli, sprint))
    titolo = f"{PIANO}{versione}"
    corpo = (f"Origine: cambio di sprint del {inizio}, retrospettiva dello Sprint {sprint['numero']}\n"
             f"Scadenza: {inizio}")
    righe.append(crea(titolo, corpo, ["documentation"], m_chiusura, [uscente], PIANO, momento, issue))
    if not m_chiusura:
        righe.append(f"  (la milestone Sprint {sprint['numero']} non esiste: la issue la riceve appena c'è)")
    return righe


def contesto(ruoli: dict, giorno: dt.date) -> tuple[dict, int | None] | None:
    """Sprint e milestone del giorno; None se il giorno non cade in nessuno sprint."""
    sprint = c.sprint_del_giorno(ruoli, giorno)
    if not sprint:
        c.riepilogo(f"{giorno} non cade in nessuno sprint di automazioni/ruoli.toml: nessuna issue.")
        return None
    return sprint, milestone(f"Sprint {sprint['numero']}")


def numero_verbale(cartella: str, tipo: str, inizio_titolo: str, issue: list[dict]) -> int:
    """Numero del prossimo verbale: verbali pubblicati + issue dei verbali ancora aperte + 1."""
    pubblicati = len(list((c.RADICE / cartella).glob(f"*_verbale-{tipo}.pdf")))
    aperti = sum(1 for i in issue if i["state"] == "open" and i["title"].startswith(inizio_titolo))
    return pubblicati + aperti + 1


def domenica(ruoli: dict, lunedi: dt.date, momento: dt.datetime, issue: list[dict]) -> None:
    """Domenica: diario di bordo del lunedì, se in calendario, e Piano di Progetto
    nell'ultima settimana dello sprint."""
    dati = contesto(ruoli, lunedi)
    if not dati:
        return
    sprint, m = dati
    righe = []
    if str(lunedi) in c.carica_calendario():
        resp = c.utente_di(ruoli, c.responsabile(ruoli, sprint))
        titolo = f"{DIARIO}{lunedi}"
        corpo = f"Origine: calendario delle lezioni, diario di bordo del {lunedi}\nScadenza: {lunedi}"
        righe.append(crea(titolo, corpo, ["documentation"], m, [resp], DIARIO, momento, issue))
    else:
        righe.append(f"- nessun diario di bordo il {lunedi} (data non presente nel calendario)")
    righe += piano_di_progetto(ruoli, sprint, lunedi, momento, issue)
    c.riepilogo(f"### Diario di bordo e Piano di Progetto, {lunedi} (Sprint {sprint['numero']})\n"
                + "\n".join(righe))


def verbale_interno(ruoli: dict, lunedi: dt.date, momento: dt.datetime, issue: list[dict]) -> None:
    """Lunedì, dopo la riunione: verbale interno, senza assegnatario."""
    dati = contesto(ruoli, lunedi)
    if not dati:
        return
    sprint, m = dati
    n = numero_verbale("documentazione-interna/verbali-interni", "interno", VERBALE_INTERNO, issue)
    titolo = f"{VERBALE_INTERNO}{lunedi}"
    corpo = (f"Origine: riunione interna del {lunedi} (verbale interno VI{n})\n"
             f"Scadenza: {lunedi + dt.timedelta(days=4)}")
    riga = crea(titolo, corpo, ["documentation", "meeting"], m, [], VERBALE_INTERNO, momento, issue)
    c.riepilogo(f"### Verbale interno, {lunedi} (Sprint {sprint['numero']})\n{riga}")


def report_settimanale(ruoli: dict, mercoledi: dt.date, momento: dt.datetime, issue: list[dict]) -> None:
    """Martedì: report settimanale per l'incontro con M31 del mercoledì, al Responsabile."""
    dati = contesto(ruoli, mercoledi)
    if not dati:
        return
    sprint, m = dati
    resp = c.utente_di(ruoli, c.responsabile(ruoli, sprint))
    titolo = f"{REPORT}{mercoledi}"
    corpo = f"Origine: incontro settimanale con M31 del {mercoledi}\nScadenza: {mercoledi}"
    riga = crea(titolo, corpo, ["documentation", "meeting"], m, [resp], REPORT, momento, issue)
    c.riepilogo(f"### Report settimanale, {mercoledi} (Sprint {sprint['numero']})\n{riga}")


def verbale_esterno(ruoli: dict, mercoledi: dt.date, momento: dt.datetime, issue: list[dict]) -> None:
    """Mercoledì, dopo l'incontro con M31: verbale esterno, senza assegnatario."""
    dati = contesto(ruoli, mercoledi)
    if not dati:
        return
    sprint, m = dati
    n = numero_verbale("documentazione-esterna/verbali-esterni", "esterno", VERBALE_ESTERNO, issue)
    titolo = f"{VERBALE_ESTERNO}{mercoledi}"
    corpo = (f"Origine: incontro con M31 del {mercoledi} (verbale esterno VE{n})\n"
             f"Scadenza: {mercoledi + dt.timedelta(days=4)}")
    riga = crea(titolo, corpo, ["documentation", "meeting"], m, [], VERBALE_ESTERNO, momento, issue)
    c.riepilogo(f"### Verbale esterno, {mercoledi} (Sprint {sprint['numero']})\n{riga}")


@dataclass(frozen=True)
class Turno:
    """Orario di un gruppo di issue ricorrenti."""
    giorno: int         # giorno della settimana dell'orario (0 = lunedì, 6 = domenica)
    ora: int            # ora di Roma
    giorno_issue: int   # giorni tra l'orario e il giorno a cui si riferisce la issue
    recupero: int       # giorni, dopo quello della issue, in cui la si crea ancora se manca
    azione: Callable[[dict, dt.date, dt.datetime, list[dict]], None]


TURNI = [
    Turno(6, 20, 1, 0, domenica),            # diario e Piano: fino al lunedì
    Turno(0, 18, 0, 4, verbale_interno),     # fino alla scadenza, il venerdì
    Turno(1, 20, 1, 0, report_settimanale),  # fino al giorno dell'incontro
    Turno(2, 17, 0, 4, verbale_esterno),     # fino alla scadenza, la domenica
]


def turni_dovuti(ora: dt.datetime) -> list[tuple[Turno, dt.datetime, dt.date]]:
    """Turni il cui ultimo orario è già passato e le cui issue si possono ancora creare:
    per ciascuno, l'orario e il giorno a cui si riferiscono le issue."""
    dovuti = []
    for t in TURNI:
        giorno = ora.date() - dt.timedelta(days=(ora.weekday() - t.giorno) % 7)
        momento = dt.datetime.combine(giorno, dt.time(t.ora), ROMA)
        if momento > ora:
            momento -= dt.timedelta(days=7)
        data_issue = momento.date() + dt.timedelta(days=t.giorno_issue)
        fine = dt.datetime.combine(data_issue + dt.timedelta(days=t.recupero), dt.time.max, ROMA)
        if ora <= fine:
            dovuti.append((t, momento, data_issue))
    return dovuti


def principale() -> int:
    ruoli = c.carica_ruoli()
    ora = adesso()
    c.riepilogo(f"Esecuzione del {ora:%Y-%m-%d} alle {ora:%H:%M} (ora di Roma).")
    dovuti = turni_dovuti(ora)
    if not dovuti:
        c.riepilogo("Nessuna issue ricorrente da creare in questo momento.")
        return 0
    issue = elenco_issue()
    for turno, momento, giorno in dovuti:
        turno.azione(ruoli, giorno, momento, issue)
    return 0


if __name__ == "__main__":
    sys.exit(principale())
