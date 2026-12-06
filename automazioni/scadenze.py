#!/usr/bin/env python3
"""Automazione "Scadenze": ogni giorno legge la riga Scadenza delle issue aperte
e, il giorno prima della scadenza, commenta la issue menzionando gli assegnatari
(una sola volta per scadenza). La scadenza di una issue è indicativa: quelle che
contano sono le scadenze degli sprint. Le issue senza milestone (avvisi delle
automazioni) e le pull request sono escluse.
GitHub può far partire in ritardo le esecuzioni programmate, anche dopo la
mezzanotte, oppure saltarle: per questo il workflow parte anche nel pomeriggio e,
se il promemoria del giorno prima non è partito per una issue che esisteva già da
prima di quel giorno, lo manda il giorno della scadenza. La data è quella di Roma.
"""
from __future__ import annotations

import datetime as dt
import sys
from zoneinfo import ZoneInfo

import comune as c


def creata_il(issue: dict) -> dt.date:
    """Giorno di creazione della issue, a Roma."""
    creata = dt.datetime.fromisoformat(issue["created_at"].replace("Z", "+00:00"))
    return creata.astimezone(ZoneInfo("Europe/Rome")).date()


def principale() -> int:
    oggi = c.oggi()
    domani = oggi + dt.timedelta(days=1)
    righe = []
    for issue in c.pagine(f"/repos/{c.REPO}/issues?state=open"):
        if "pull_request" in issue or not issue.get("milestone"):
            continue
        n = issue["number"]
        scade = c.scadenza(issue.get("body"))
        if scade is None:
            righe.append(f"- #{n}: manca la riga Scadenza nella descrizione")
            continue
        # recupero: promemoria del giorno prima non partito, per una issue che esisteva già
        recupero = scade == oggi and creata_il(issue) < scade - dt.timedelta(days=1)
        if scade == domani or recupero:
            segno = f"<!-- promemoria-scadenza {scade} -->"
            commenti = c.pagine(f"/repos/{c.REPO}/issues/{n}/comments")
            if not any(segno in (k.get("body") or "") for k in commenti):
                chi = " ".join(f"@{a['login']}" for a in issue["assignees"]) or "nessun assegnatario"
                quando = "domani" if scade == domani else "oggi"
                c.richiesta("POST", f"/repos/{c.REPO}/issues/{n}/comments", {
                    "body": f"{segno}\nPromemoria: questa issue scade {quando}, {scade}. {chi}"})
                righe.append(f"- #{n}: promemoria della scadenza di {quando}")
    c.riepilogo(f"### Scadenze del {oggi}\n" + ("\n".join(righe) if righe else "Nessuna modifica."))
    return 0


if __name__ == "__main__":
    sys.exit(principale())
