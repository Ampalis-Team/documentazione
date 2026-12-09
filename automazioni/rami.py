#!/usr/bin/env python3
"""Controllo obbligatorio "Nome del ramo" (Norme di Progetto, paragrafo sui rami).

Su ogni pull request verso main controlla il nome del ramo di lavoro:
1. forma tipo/nome, con tipo docs, feat, fix o chore e nome in lettere minuscole,
   cifre, trattini, punti e il trattino basso dei file con la data; i rami di
   Dependabot (dependabot/...) sono esclusi;
2. per docs/, se la pull request carica un solo PDF: il nome è quello del file,
   senza estensione, seguito da un trattino e dalla versione (nome-X.Y.Z), tranne
   che per la prima pubblicazione di un documento con la data nel nome (PDF non
   ancora su main), per i diari di bordo, i report settimanali e i modelli, che
   hanno solo il nome. La versione del ramo è quella della issue; la versione in
   copertina ha lo stesso X e Y uguale o maggiore (le correzioni chieste dalla
   verifica alzano Z, le aggiunte Y), oppure è la X+1.0.0 dell'approvazione per il
   rilascio aggiunta nella stessa pull request. Con più PDF si controlla solo la
   forma;
3. per feat/, fix/ e chore/: il nome finisce con un trattino e il numero di una
   issue aperta citata nei commit della pull request (- Refs #N).

Si esegue nel workflow rami.yml, dalla radice del repository, con il checkout
completo (fetch-depth: 0) e la libreria pypdf.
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

TIPI = ("docs", "feat", "fix", "chore")
RE_FORMA = re.compile(r"^(?P<tipo>[a-z]+)/(?P<nome>[a-z0-9][a-z0-9._-]*)$")
RE_VERSIONE = re.compile(r"^(?P<nome>.+)-(?P<versione>\d+\.\d+\.\d+)$")
RE_ISSUE = re.compile(r"^(?P<nome>.+)-(?P<issue>\d+)$")
RE_REFS = re.compile(r" - Refs #(\d+)$")
CARTELLE_PDF = ("documentazione-esterna/", "documentazione-interna/", "template/")
SOLO_NOME = ("diario-di-bordo", "report-settimanale")      # sempre file nuovi, senza versione


def su_main(base: str, percorso: str) -> bool:
    esito = subprocess.run(["git", "cat-file", "-e", f"{base}:{percorso}"], cwd=c.RADICE,
                           capture_output=True)
    return esito.returncode == 0


def versione_valida(ramo: tuple[int, ...], copertina: tuple[int, ...]) -> bool:
    """La copertina ha lo stesso X del ramo e Y uguale o maggiore, oppure è la X+1.0.0
    dell'approvazione per il rilascio."""
    if copertina[0] == ramo[0] and copertina[1:] >= ramo[1:]:
        return True
    return copertina == (ramo[0] + 1, 0, 0)


def controlla_docs(nome: str, pdf: list[str], base: str) -> list[str]:
    if len(pdf) != 1:
        return []                          # nessun PDF o più documenti: solo la forma
    percorso = pdf[0]
    file = percorso.rsplit("/", 1)[-1]
    radice = file[:-len(".pdf")]
    m = genera.RE_NOME.match(file)
    con_data = bool(m and m.group(1))
    tipo = m.group(4) if m else ""
    solo_nome = (percorso.startswith("template/") or tipo in SOLO_NOME
                 or (con_data and not su_main(base, percorso)))
    if solo_nome:
        if nome != radice:
            perche = ("un modello" if percorso.startswith("template/") else
                      "un diario di bordo o un report settimanale" if tipo in SOLO_NOME else
                      "la prima pubblicazione di un documento con la data nel nome")
            return [f"il ramo carica {percorso}: per {perche} il nome è docs/{radice}, senza versione"]
        return []
    mv = RE_VERSIONE.match(nome)
    if not mv or mv.group("nome") != radice:
        return [f"il ramo carica {percorso}: il nome è docs/{radice}-X.Y.Z, con la versione della issue "
                "(per esempio quella del titolo Aggiornare ... alla versione X.Y.Z)"]
    copertina = genera.versione_copertina(genera.leggi_pdf(c.RADICE / percorso)[0])
    if not copertina:
        return []                          # versione mancante: lo segnala Genera la vista web
    if not versione_valida(genera.numeri(mv.group("versione")), genera.numeri(copertina)):
        return [f"il ramo indica la versione {mv.group('versione')}, ma in copertina c'è la {copertina}: "
                "la copertina ha lo stesso X del ramo e Y uguale o maggiore, oppure la X+1.0.0 "
                "dell'approvazione per il rilascio"]
    return []


def controlla_issue(nome: str, numero_pr: int) -> list[str]:
    m = RE_ISSUE.match(nome)
    if not m:
        return ["il nome finisce con un trattino e il numero della issue, per esempio "
                "fix/consuntivo-154"]
    n = int(m.group("issue"))
    citate = set()
    for commit in c.pagine(f"/repos/{c.REPO}/pulls/{numero_pr}/commits"):
        r = RE_REFS.search(commit["commit"]["message"].splitlines()[0].strip())
        if r:
            citate.add(int(r.group(1)))
    if n not in citate:
        return [f"il ramo indica la issue #{n}, che nessun commit della pull request cita con - Refs #{n}"]
    try:
        issue = c.richiesta("GET", f"/repos/{c.REPO}/issues/{n}")
    except c.ErroreGitHub:
        return [f"il ramo indica la issue #{n}, che non esiste"]
    if "pull_request" in issue:
        return [f"il ramo indica #{n}, che è una pull request e non una issue"]
    if issue["state"] != "open":
        return [f"il ramo indica la issue #{n}, che è chiusa"]
    return []


def principale(numero: int) -> int:
    pr = c.richiesta("GET", f"/repos/{c.REPO}/pulls/{numero}")
    ramo = pr["head"]["ref"]
    if ramo.startswith("dependabot/") or pr["user"]["login"].startswith("dependabot"):
        c.riepilogo("Ramo di Dependabot: controllo non applicato.")
        return 0
    m = RE_FORMA.match(ramo)
    if not m or m.group("tipo") not in TIPI:
        return c.esci([f"il ramo {ramo} non ha la forma tipo/nome, con tipo docs, feat, fix o chore e il "
                       "nome in minuscolo (lettere, cifre, trattini, punti e il trattino basso dei file "
                       "con la data)"], f"Nome del ramo della pull request #{numero}")
    tipo, nome = m.group("tipo"), m.group("nome")
    if tipo == "docs":
        file = c.pagine(f"/repos/{c.REPO}/pulls/{numero}/files")
        pdf = [f["filename"] for f in file if f["status"] != "removed"
               and f["filename"].endswith(".pdf") and f["filename"].startswith(CARTELLE_PDF)]
        errori = controlla_docs(nome, pdf, f"origin/{pr['base']['ref']}")
    else:
        errori = controlla_issue(nome, numero)
    return c.esci([f"{ramo}: {e}" for e in errori], f"Nome del ramo della pull request #{numero}")


if __name__ == "__main__":
    ev = c.evento()
    numero = (ev.get("pull_request") or {}).get("number") or (int(sys.argv[1]) if len(sys.argv) > 1 else None)
    if not numero:
        print("Uso: rami.py NUMERO (nella CI il numero viene dall'evento)")
        sys.exit(2)
    sys.exit(principale(int(numero)))
