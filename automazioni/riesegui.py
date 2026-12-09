#!/usr/bin/env python3
"""Riesecuzione dei controlli risolti (Norme di Progetto, paragrafo sui ruleset).

Un controllo rosso non deve restare rosso dopo che la causa è stata risolta. Se
la causa si risolve con un nuovo commit, i controlli ripartono sul nuovo commit e
il rosso del commit precedente non conta più. Se invece si risolve sullo stesso
commit (l'approvazione del verificatore per "Verifica della pull request", il
titolo o la descrizione corretti per "Messaggi dei commit"), il controllo
riparte e diventa verde, ma il rosso di prima resta visibile e la pull request
risulta "unstable".

Questo script è l'ultimo passo di quei due workflow e parte solo quando il
controllo è verde: cerca le esecuzioni dello stesso workflow, sullo stesso
commit di testa della stessa pull request, concluse con un errore, e le
riesegue (rerun-failed-jobs), così resta solo il verde. Serve il permesso
actions: write.
"""
from __future__ import annotations

import os
import sys

import comune as c


def workflow_corrente() -> str:
    """Nome del file del workflow in esecuzione, da GITHUB_WORKFLOW_REF
    (owner/repo/.github/workflows/verifica.yml@refs/...)."""
    rif = os.environ.get("GITHUB_WORKFLOW_REF", "")
    return rif.split("@", 1)[0].rsplit("/", 1)[-1]


def da_rieseguire(esecuzioni: list[dict], numero_pr: int, corrente: int) -> list[dict]:
    """Esecuzioni concluse con un errore, diverse da quella corrente, della stessa
    pull request (o senza pull request associata, come quelle delle revisioni)."""
    scelte = []
    for e in esecuzioni:
        if e["id"] == corrente or e.get("status") != "completed" or e.get("conclusion") != "failure":
            continue
        prs = {p["number"] for p in e.get("pull_requests") or []}
        if prs and numero_pr not in prs:
            continue
        scelte.append(e)
    return scelte


def principale() -> int:
    ev = c.evento()
    pr = ev.get("pull_request") or {}
    numero, sha = pr.get("number"), (pr.get("head") or {}).get("sha")
    file = workflow_corrente()
    if not (numero and sha and file):
        c.riepilogo("Nessuna pull request o nessun workflow: niente da rieseguire.")
        return 0
    corrente = int(os.environ.get("GITHUB_RUN_ID", "0"))
    esecuzioni = c.richiesta("GET", f"/repos/{c.REPO}/actions/workflows/{file}/runs"
                                    f"?head_sha={sha}&per_page=100")["workflow_runs"]
    scelte = da_rieseguire(esecuzioni, numero, corrente)
    if not scelte:
        c.riepilogo("Nessuna esecuzione rossa da rieseguire sullo stesso commit.")
        return 0
    for e in scelte:
        c.richiesta("POST", f"/repos/{c.REPO}/actions/runs/{e['id']}/rerun-failed-jobs")
        c.riepilogo(f"- Rieseguita l'esecuzione rossa {e['html_url']} ({e['event']}), ora che il controllo "
                    "è verde sullo stesso commit.")
    return 0


if __name__ == "__main__":
    sys.exit(principale())
