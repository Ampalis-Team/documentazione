#!/usr/bin/env python3
"""Controllo obbligatorio "Messaggi dei commit" (Norme di Progetto,
paragrafo sui commit e tabella dei titoli e messaggi standard).

Per ogni commit della pull request, esclusi i commit di unione:
- il messaggio comincia con un participio passato, con l'iniziale maiuscola;
- finisce con " - Refs #N", con N una issue esistente e aperta;
- non usa parole chiave di chiusura (Closes, Fixes, Resolves): la issue la
  chiude la pull request.
Il titolo della pull request deve coincidere con il messaggio di uno dei suoi
commit, senza il riferimento alla issue. La descrizione deve chiudere con
Closes #N ogni issue citata nei commit; una issue che la pull request non
completa si cita nella descrizione con Refs #N, così la scelta di non chiuderla
è esplicita. Le pull request di Dependabot sono
escluse (Norme di Progetto, paragrafo sulle automazioni).
"""
from __future__ import annotations

import re
import sys

import comune as c

RE_MESSAGGIO = re.compile(r"^(?P<testo>(?P<verbo>\S+) .+?) - Refs #(?P<issue>\d+)$")
# Participio passato: -to, -ta, -ti, -te, -so, -sa, -si, -se (Redatto, Aggiunta,
# Aggiornate, Corretto, Rimosso, Esteso, Unito...)
RE_PARTICIPIO = re.compile(r"^[A-ZÀ-Ý][a-zà-ÿ]*[ts][oaie]$")
RE_CHIUSURA = re.compile(r"\b(close[sd]?|fix(e[sd])?|resolve[sd]?)\s+#\d+", re.I)
# Nella descrizione: issue chiuse (Closes #N, anche "Closes #A, Closes #B") e citate (Refs #N)
RE_CHIUSE = re.compile(r"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\s*:?\s+#(\d+)", re.I)
RE_CITATE = re.compile(r"\brefs\s*:?\s+#(\d+)", re.I)


def controlla_descrizione(corpo: str | None, citate_nei_commit: set[int]) -> list[str]:
    """Issue citate nei commit che la descrizione non chiude e non cita con Refs."""
    corpo = corpo or ""
    chiuse = {int(n) for n in RE_CHIUSE.findall(corpo)}
    citate = {int(n) for n in RE_CITATE.findall(corpo)}
    return [f"la descrizione della pull request non chiude la issue #{n}: scrivere Closes #{n} "
            f"oppure, se la pull request non la completa, Refs #{n}"
            for n in sorted(citate_nei_commit - chiuse - citate)]


def controlla_messaggio(prima_riga: str) -> tuple[list[str], str | None, int | None]:
    """Problemi del messaggio, testo senza riferimento e numero della issue."""
    problemi = []
    if RE_CHIUSURA.search(prima_riga):
        problemi.append("usa una parola chiave di chiusura: nei commit si scrive sempre "
                        "\"- Refs #N\", la issue la chiude la pull request")
    m = RE_MESSAGGIO.match(prima_riga)
    if not m:
        problemi.append("non finisce con \" - Refs #N\"")
        return problemi, None, None
    if not RE_PARTICIPIO.match(m.group("verbo")):
        problemi.append(f"comincia con \"{m.group('verbo')}\", non con un participio passato "
                        "(per esempio Redatto, Aggiornate, Aggiunta)")
    return problemi, m.group("testo"), int(m.group("issue"))


def principale(numero: int) -> int:
    pr = c.richiesta("GET", f"/repos/{c.REPO}/pulls/{numero}")
    if pr["user"]["login"].startswith("dependabot"):
        c.riepilogo("Pull request di Dependabot: controllo non applicato.")
        return 0
    errori, testi, issue_viste = [], [], {}
    for commit in c.pagine(f"/repos/{c.REPO}/pulls/{numero}/commits"):
        if len(commit["parents"]) > 1:
            continue                          # commit di unione
        sha = commit["sha"][:7]
        prima = commit["commit"]["message"].splitlines()[0].strip()
        problemi, testo, n = controlla_messaggio(prima)
        if testo:
            testi.append(testo)
        if n is not None and n not in issue_viste:
            try:
                issue = c.richiesta("GET", f"/repos/{c.REPO}/issues/{n}")
                if "pull_request" in issue:
                    issue_viste[n] = f"#{n} è una pull request, non una issue"
                elif issue["state"] != "open":
                    issue_viste[n] = f"la issue #{n} è chiusa"
                else:
                    issue_viste[n] = ""
            except c.ErroreGitHub:
                issue_viste[n] = f"la issue #{n} non esiste"
        if n is not None and issue_viste[n]:
            problemi.append(issue_viste[n])
        errori += [f"commit {sha} \"{prima}\": {p}" for p in problemi]

    errori += controlla_descrizione(pr.get("body"), set(issue_viste))
    titolo = pr["title"].strip()
    if testi and titolo not in testi:
        errori.append(f"il titolo della pull request \"{titolo}\" non coincide con il messaggio di "
                      "nessun suo commit senza il riferimento alla issue")
    return c.esci(errori, f"Messaggi dei commit della pull request #{numero}")


if __name__ == "__main__":
    ev = c.evento()
    numero = (ev.get("pull_request") or {}).get("number") or (int(sys.argv[1]) if len(sys.argv) > 1 else None)
    if not numero:
        print("Uso: commit.py NUMERO")
        sys.exit(2)
    sys.exit(principale(int(numero)))
