#!/usr/bin/env python3
"""Automazione "Leggibilità e ortografia": per ogni PDF modificato nella pull
request calcola l'indice di Gulpease e cerca le parole sospette con hunspell
(dizionario italiano più le parole del Glossario e di automazioni/parole.txt).
Scrive i risultati nel riepilogo; non blocca la pull request.

Indice di Gulpease = 89 + (300 * frasi - 10 * lettere) / parole
(Lucisano e Piemontese, 1988): sotto 80 il testo è difficile per chi ha la
licenza elementare, sotto 60 per chi ha la licenza media, sotto 40 per chi ha
un diploma superiore. Le righe degli indici non si contano: i puntini fino al
numero di pagina sembrerebbero altrettante frasi e porterebbero il valore anche
oltre 100. Restano nel conto tabelle e registro, che hanno poche frasi complete
e spostano un po' il valore: per questo è una segnalazione, che il verificatore
legge insieme alle soglie del Piano di Qualifica (misura MD01).
Uso: leggibilita.py --base origin/main  (oppure i PDF come argomenti)
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

from pypdf import PdfReader

import comune as c

RE_PAROLA = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ']+")
RE_FRASE = re.compile(r"[.!?]+(?:\s|$)")
# Riga di un indice: titolo, almeno quattro puntini (". . . ." oppure "....") e numero di pagina
RE_INDICE = re.compile(r"^.*(?:\. ?){4,}.*$", re.MULTILINE)


def testo(pdf) -> str:
    return " ".join((p.extract_text() or "") for p in PdfReader(pdf).pages)


def gulpease(t: str) -> tuple[float, int]:
    """Indice di Gulpease e parole contate, senza le righe degli indici."""
    t = RE_INDICE.sub("", t)
    parole = RE_PAROLA.findall(t)
    if not parole:
        return 0.0, 0
    lettere = sum(len(p.replace("'", "")) for p in parole)
    frasi = max(1, len(RE_FRASE.findall(t)))
    return 89 + (300 * frasi - 10 * lettere) / len(parole), len(parole)


def parole_note() -> set[str]:
    note = set()
    elenco = c.CARTELLA / "parole.txt"
    if elenco.exists():
        note |= {r.strip().lower() for r in elenco.read_text(encoding="utf-8").splitlines()
                 if r.strip() and not r.startswith("#")}
    glossario = c.RADICE / "documentazione-interna" / "glossario.pdf"
    if glossario.exists():
        note |= {p.lower() for p in RE_PAROLA.findall(testo(glossario))}
    note |= {p.lower() for n in c.carica_ruoli()["componenti"] for p in n.split()}
    return note


def sospette(t: str, note: set[str]) -> list[str]:
    if not shutil.which("hunspell"):
        return ["(hunspell non installato)"]
    candidati = sorted({p for p in RE_PAROLA.findall(t) if len(p) > 2 and p.lower() not in note})
    esito = subprocess.run(["hunspell", "-d", "it_IT", "-l"], input="\n".join(candidati),
                           capture_output=True, text=True)
    return sorted(set(esito.stdout.split()))


def principale() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base")
    ap.add_argument("pdf", nargs="*")
    a = ap.parse_args()
    if a.base:
        diff = subprocess.run(["git", "diff", "--name-only", "--diff-filter=AM", a.base, "--",
                               "documentazione-esterna", "documentazione-interna"],
                              cwd=c.RADICE, capture_output=True, text=True, check=True).stdout
        file = [f for f in diff.split() if f.endswith(".pdf")]
    else:
        file = a.pdf
    if not file:
        c.riepilogo("### Leggibilità e ortografia\nNessun PDF modificato.")
        return 0
    note = parole_note()
    righe = ["### Leggibilità e ortografia", "",
             "| PDF | Gulpease | Parole | Parole sospette |", "|---|---|---|---|"]
    for f in file:
        percorso = Path(f) if Path(f).exists() else c.RADICE / f
        t = testo(percorso)
        g, n = gulpease(t)
        s = sospette(t, note)
        elenco = ", ".join(s[:25]) + (f" e altre {len(s) - 25}" if len(s) > 25 else "")
        righe.append(f"| `{f}` | {g:.0f} | {n} | {elenco or 'nessuna'} |")
    righe += ["", "Segnalazione non bloccante: il verificatore ne tiene conto nella revisione. "
              "Le parole corrette ma sconosciute al dizionario si aggiungono ad automazioni/parole.txt."]
    c.riepilogo("\n".join(righe))
    return 0


if __name__ == "__main__":
    sys.exit(principale())
