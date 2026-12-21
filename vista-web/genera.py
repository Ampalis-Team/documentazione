#!/usr/bin/env python3
"""Genera la vista web della documentazione di Ampalis Team.

La pagina si costruisce dai PDF presenti in documentazione-esterna/ e
documentazione-interna/, senza un elenco dei documenti da aggiornare a mano:

- tipo e uso: dalla cartella e dal nome del file;
- data di verbali, diari di bordo, report settimanali e Lettera di Presentazione:
  dal nome del file (AAAAMMGG_...);
- versione: dalla copertina del PDF ("Versione X.Y.Z");
- titolo: per i documenti dai metadati del PDF, che il preambolo comune imposta;
  per i verbali esterni l'azienda si legge tra i destinatari in copertina;
- consegna: verbali, diari, report e Lettera vanno nella prima consegna con data uguale
  o successiva alla loro; un documento va nella consegna della sua ultima
  approvazione per il rilascio, letta nel registro delle modifiche, oppure, se
  non è mai stato approvato, nella prima consegna dopo la data in copertina.

vista-web/documenti.toml contiene solo i testi della pagina e le consegne.

Glossario web (Norme di Progetto, punto sul Glossario web; VI13-D15): la pagina
glossario-web.html si genera dal file glossario-voci.txt che la compilazione del
Glossario allega al suo PDF, con le voci campo per campo (chiave, termine, termine
inglese, definizione e fonte), e non dal testo delle pagine. Le voci usano pochi comandi
LaTeX, che diventano HTML: rimandi tra le voci (\\vedi), corsivo (\\emph, \\textit),
testo a spaziatura fissa (\\texttt), nomi del gruppo e del proponente (\\gruppo,
\\proponente) e alcuni caratteri. Un comando diverso, l'allegato mancante, chiavi
diverse dalle destinazioni con nome del PDF o versione e data dell'allegato diverse
dalla copertina sono errori del controllo.

Uso, dalla radice del repository:
- python3 vista-web/genera.py
    genera la pagina in _site (la CI lo fa dopo ogni merge su main);
- python3 vista-web/genera.py --controlla [--base origin/main]
    controlla i PDF senza generare (la CI lo fa su ogni pull request); con
    --base controlla anche che ogni PDF già presente nel riferimento indicato,
    se modificato, abbia una versione più alta, e che i PDF modificati non
    abbiano testo rosso né segnaposti (senza --base li controlla tutti);
    controlla anche che i collegamenti dei PDF modificati al Glossario portino
    a una chiave che esiste e, se il Glossario cambia, che non perda chiavi;
    controlla sempre che dal Glossario si possa generare il Glossario web.

Opzioni: --uscita CARTELLA

Requisiti: Python 3.11 o successivo, le librerie pypdf e, per il controllo del
testo rosso, pdfplumber.
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import io
import os
import re
import shutil
import string
import subprocess
import sys
import tomllib
from pathlib import Path

try:
    from pypdf import PdfReader
except ImportError:
    print("ERRORE: serve la libreria pypdf (python3 -m pip install pypdf)", file=sys.stderr)
    sys.exit(1)

RADICE = Path(__file__).resolve().parent.parent
ELENCO = RADICE / "vista-web" / "documenti.toml"
MODELLO = RADICE / "vista-web" / "modello.html"
MODELLO_GLOSSARIO = RADICE / "vista-web" / "modello-glossario.html"
CARTELLE = {"esterno": "documentazione-esterna", "interno": "documentazione-interna"}
ETICHETTE = {"esterno": ("Documentazione esterna", "Verbali esterni"),
             "interno": ("Documentazione interna", "Verbali interni")}

# Nomi con la data in testa: tipo e uso che ne derivano. Tutti gli altri PDF sono documenti.
NOMI_CON_DATA = {
    "lettera-di-presentazione": ("lettera", "esterno", "Lettera di Presentazione"),
    "verbale-interno": ("verbale", "interno", "Verbale interno"),
    "verbale-esterno": ("verbale", "esterno", "Verbale esterno"),
    "diario-di-bordo": ("diario", "esterno", "Diario di bordo"),
    "report-settimanale": ("report", "esterno", "Report settimanale"),
}
CON_VERSIONE = ("documento", "verbale")

RE_ID = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
RE_DATA = re.compile(r"^\d{4}-\d{2}-\d{2}$")
RE_NOME = re.compile(r"^(?:(\d{4})(\d{2})(\d{2})_)?([a-z0-9]+(?:-[a-z0-9]+)*)\.pdf$")
RE_VERSIONE_COPERTINA = re.compile(r"Versione ?(\d+\.\d+\.\d+)")
RE_DATA_COPERTINA = re.compile(r"Data ?(\d{4}-\d{2}-\d{2})")
RE_RIGA_REGISTRO = re.compile(r"(\d+\.\d+\.\d+) (\d{4}-\d{2}-\d{2})")
RE_APPROVAZIONE = re.compile(r"(\d+)\.0\.0 (\d{4}-\d{2}-\d{2}) \D{0,80}?Approvazione per il rilascio")
RE_DESTINATARI = re.compile(r"Destinatari (.+?)(?: Redazione |$)")
REGISTRO = "Registro delle modifiche"
RE_DATA_ISO = re.compile(r"\d{4}-\d{2}-\d{2}")
# Collegamenti dei termini al Glossario (comando \gl del preambolo comune): indirizzo del
# Glossario nella vista web, seguito da #nameddest= e dalla chiave della voce
GLOSSARIO = "documentazione-interna/glossario.pdf"
URL_GLOSSARIO = "https://ampalis-team.github.io/documentazione/" + GLOSSARIO
# Destinazioni con nome che non sono chiavi del Glossario: quelle che hyperref crea da solo
# e quelle dei gruppi alfabetici (\lettera del Glossario: lettera-parte-A)
RE_DESTINAZIONE_LATEX = re.compile(r"^Doc-Start$|\.|^lettera-[a-z]+-[A-Z]$")
# Glossario web: allegato del PDF del Glossario e pagina generata (VI13-D15)
ALLEGATO_GLOSSARIO = "glossario-voci.txt"
PAGINA_GLOSSARIO = "glossario-web.html"
# Dall'Analisi dei Requisiti 0.3.0 i collegamenti dei termini portano al Glossario web
# (indirizzo, # e chiave); quelli dei documenti precedenti restano al PDF
URL_GLOSSARIO_WEB = "https://ampalis-team.github.io/documentazione/" + PAGINA_GLOSSARIO
# Segnaposti dei modelli che non devono restare in copertina e nel registro
RE_SEGNAPOSTO = re.compile(r"\[(?:X\.Y\.Z|AAAA-MM-GG|AAAAMMGG|Nome Cognome|Stato|azienda|"
                           r"Esterno / Interno|Una frase[^\]]*)\]")


class Errore(Exception):
    """Errore che interrompe il programma, con un messaggio leggibile nel log."""


# Testi della pagina e consegne
def carica_elenco() -> dict:
    try:
        with ELENCO.open("rb") as f:
            dati = tomllib.load(f)
    except FileNotFoundError:
        raise Errore(f"file non trovato: {ELENCO.relative_to(RADICE)}")
    except tomllib.TOMLDecodeError as err:
        raise Errore(f"{ELENCO.name}: sintassi non valida ({err})")

    sito = dati.get("sito")
    if not isinstance(sito, dict):
        raise Errore("manca la sezione [sito]")
    for chiave in ("nome", "gruppo", "corso", "email", "repository", "logo",
                   "sottotitolo", "presentazione", "componenti"):
        if chiave not in sito:
            raise Errore(f'[sito]: manca la chiave "{chiave}"')
    if not (RADICE / sito["logo"]).is_file():
        raise Errore(f"[sito]: logo non trovato ({sito['logo']})")

    consegne = dati.get("consegne", [])
    if not consegne:
        raise Errore("serve almeno una consegna ([[consegne]])")
    visti: set[str] = set()
    for c in consegne:
        for chiave in ("id", "titolo", "data"):
            if chiave not in c:
                raise Errore(f'consegna "{c.get("titolo", "?")}": manca la chiave "{chiave}"')
        if "documenti" in c:
            raise Errore(f'consegna "{c["id"]}": i documenti non si elencano più, '
                         "la vista web li ricava dai PDF")
        if not RE_ID.match(c["id"]):
            raise Errore(f'consegna "{c["id"]}": l\'id usa solo minuscole, cifre e trattini')
        if c["id"] in visti:
            raise Errore(f'consegna "{c["id"]}": id ripetuto')
        visti.add(c["id"])
        if not RE_DATA.match(c["data"]):
            raise Errore(f'consegna "{c["id"]}": data non nel formato AAAA-MM-GG')
    dati["consegne"] = sorted(consegne, key=lambda c: c["data"])
    return dati


def consegna_dopo(consegne: list[dict], data: str) -> dict | None:
    """Prima consegna con data uguale o successiva a quella indicata."""
    return next((c for c in consegne if c["data"] >= data), None)


# Lettura dei PDF
def leggi_pdf(sorgente: Path | bytes) -> tuple[list[str], str]:
    """Testo delle prime pagine, con gli spazi normalizzati, e titolo nei metadati.

    Legge almeno le prime 4 pagine e, se il registro delle modifiche continua, prosegue fino
    alla pagina dell'indice, che viene dopo il registro, e comunque non oltre la pagina 12."""
    lettore = PdfReader(io.BytesIO(sorgente) if isinstance(sorgente, bytes) else sorgente)
    pagine = []
    for numero, pagina in enumerate(lettore.pages[:12]):
        pagine.append(" ".join((pagina.extract_text() or "").split()))
        if numero >= 3 and (REGISTRO not in " ".join(pagine) or "Indice" in pagine[-1]):
            break
    titolo = ""
    if lettore.metadata and lettore.metadata.title:
        titolo = " ".join(str(lettore.metadata.title).split())
    return pagine, titolo


def versione_copertina(pagine: list[str]) -> str | None:
    m = RE_VERSIONE_COPERTINA.search(pagine[0]) if pagine else None
    return m.group(1) if m else None


def numeri(versione: str) -> tuple[int, ...]:
    return tuple(int(x) for x in versione.split("."))


def ripulisci(nome: str) -> str:
    # L'estrazione del testo può separare una maiuscola dal resto della parola ("T eam").
    return re.sub(r"\b([A-ZÀ-Ý]) (?=[a-zà-ÿ])", r"\1", nome).strip()


def azienda(pagine: list[str]) -> str | None:
    m = RE_DESTINATARI.search(pagine[0]) if pagine else None
    if not m:
        return None
    for parte in (p.strip() for p in m.group(1).split(",")):
        semplice = parte.replace(" ", "").lower()
        if parte and not semplice.startswith("ampalisteam") and not semplice.startswith("prof"):
            return ripulisci(parte)
    return None


def analizza(relativo: str, consegne: list[dict]) -> tuple[dict | None, list[str]]:
    """Ricava una voce della pagina da un PDF. Restituisce la voce (None se non si
    può pubblicare) e l'elenco dei problemi trovati."""
    percorso = Path(relativo)
    uso = next((u for u, cartella in CARTELLE.items() if percorso.parts[0] == cartella), None)
    m = RE_NOME.match(percorso.name)
    if not m:
        return None, [f"{relativo}: nome in minuscolo con parole separate da trattini, "
                      "eventuale data AAAAMMGG in testa seguita da un trattino basso"]
    data = f"{m.group(1)}-{m.group(2)}-{m.group(3)}" if m.group(1) else None
    base = m.group(4)
    if data:
        try:
            dt.date.fromisoformat(data)
        except ValueError:
            return None, [f"{relativo}: {data} non è una data valida"]

    chiave = next((k for k in NOMI_CON_DATA if base == k or base.startswith(k + "-")), None)
    if chiave:
        tipo, uso_atteso, titolo = NOMI_CON_DATA[chiave]
        if not data:
            return None, [f"{relativo}: il nome deve iniziare con la data, AAAAMMGG_{base}.pdf"]
    else:
        if data:
            return None, [f"{relativo}: la data nel nome è solo per verbali, diari di bordo, "
                          "report settimanali e "
                          "Lettera di Presentazione (verbale-interno, verbale-esterno, "
                          "diario-di-bordo, report-settimanale, lettera-di-presentazione)"]
        tipo, uso_atteso, titolo = "documento", uso, ""
    problemi = []
    if uso != uso_atteso:
        problemi.append(f"{relativo}: va nella cartella {CARTELLE[uso_atteso]}/")

    try:
        pagine, titolo_pdf = leggi_pdf(RADICE / relativo)
    except Exception as err:  # PDF danneggiato o non leggibile
        return None, problemi + [f"{relativo}: PDF non leggibile ({err})"]

    d = {"file": relativo, "tipo": tipo, "uso": uso_atteso, "titolo": titolo}
    if data:
        d["data"] = data
    riferimento = data   # data che decide la consegna

    if tipo in CON_VERSIONE:
        versione = versione_copertina(pagine)
        if not versione:
            return None, problemi + [f"{relativo}: manca la versione in copertina (Versione X.Y.Z)"]
        d["versione"] = versione
        testo = " ".join(pagine)
        inizio = testo.find(REGISTRO)
        if inizio < 0:
            problemi.append(f"{relativo}: manca il registro delle modifiche")
            approvazioni = []
        else:
            prima = RE_RIGA_REGISTRO.search(testo, inizio)
            if prima and prima.group(1) != versione:
                problemi.append(f"{relativo}: versione {versione} in copertina, ma {prima.group(1)} "
                                "nella prima riga del registro")
            approvazioni = [(int(x), giorno) for x, giorno in RE_APPROVAZIONE.findall(testo, inizio)]
        if tipo == "documento" and inizio >= 0 and prima:
            m_data = RE_DATA_COPERTINA.search(pagine[0])
            if m_data and m_data.group(1) != prima.group(2):
                problemi.append(f"{relativo}: data {m_data.group(1)} in copertina, ma "
                                f"{prima.group(2)} nella prima riga del registro")
        if tipo == "verbale" and data:
            m_data = RE_DATA_COPERTINA.search(pagine[0])
            if m_data and m_data.group(1) != data:
                problemi.append(f"{relativo}: data {data} nel nome del file, ma "
                                f"{m_data.group(1)} in copertina")
        x = numeri(versione)[0]
        if x >= 1 and not any(a == x for a, _ in approvazioni):
            problemi.append(f"{relativo}: versione {versione}, ma nel registro manca la riga "
                            f"di approvazione per il rilascio della {x}.0.0")

        if tipo == "documento":
            if not titolo_pdf:
                return None, problemi + [f"{relativo}: manca il titolo nei metadati del PDF "
                                         "(lo imposta il preambolo con \\TitoloDoc)"]
            d["titolo"] = titolo_pdf
            if approvazioni:
                riferimento = max(approvazioni)[1]
            else:
                m_data = RE_DATA_COPERTINA.search(pagine[0])
                if not m_data:
                    return None, problemi + [f"{relativo}: manca la data in copertina (Data AAAA-MM-GG)"]
                riferimento = m_data.group(1)
        elif uso_atteso == "esterno":
            nome = azienda(pagine)
            if not nome:
                return None, problemi + [f"{relativo}: manca l'azienda tra i destinatari in copertina"]
            d["titolo"] = f"Verbale esterno con {nome}"

    if tipo in ("diario", "report"):
        m_data = RE_DATA_ISO.search(pagine[0]) if pagine else None
        if not m_data or m_data.group(0) != data:
            problemi.append(f"{relativo}: data {data} nel nome del file, ma "
                            f"{m_data.group(0) if m_data else 'nessuna data'} in copertina")

    consegna = consegna_dopo(consegne, riferimento)
    if not consegna:
        return None, problemi + [f"{relativo}: nessuna consegna dal {riferimento} in poi "
                                 "in vista-web/documenti.toml"]
    d["consegna"] = consegna["id"]
    return d, problemi


def analizza_tutti(consegne: list[dict]) -> tuple[list[dict], list[str]]:
    documenti, problemi = [], []
    for cartella in CARTELLE.values():
        for pdf in sorted((RADICE / cartella).rglob("*.pdf")):
            d, trovati = analizza(pdf.relative_to(RADICE).as_posix(), consegne)
            problemi += trovati
            if d:
                documenti.append(d)
    for c in consegne:
        lettere = [d["file"] for d in documenti if d["tipo"] == "lettera" and d["consegna"] == c["id"]]
        if len(lettere) > 1:
            problemi.append(f'consegna "{c["id"]}": più di una Lettera di Presentazione '
                            f'({", ".join(lettere)})')
    return documenti, problemi


def rosso(colore) -> bool:
    """Colore di riempimento rosso puro, come quello di \\daconf (RGB 1 0 0 o CMYK 0 1 1 0)."""
    if not isinstance(colore, (tuple, list)):
        return False
    c = [float(v) for v in colore]
    if len(c) == 3:
        return c[0] > 0.9 and c[1] < 0.1 and c[2] < 0.1
    if len(c) == 4:
        return c[0] < 0.1 and c[1] > 0.9 and c[2] > 0.9 and c[3] < 0.1
    return False


def controlla_contenuto(relativo: str) -> list[str]:
    """Testo rosso in tutto il PDF e segnaposti in copertina e nel registro."""
    try:
        import pdfplumber
    except ImportError:
        raise Errore("per il controllo del testo rosso serve pdfplumber "
                     "(python3 -m pip install pdfplumber)")
    problemi = []
    with pdfplumber.open(RADICE / relativo) as pdf:
        for numero, pagina in enumerate(pdf.pages, 1):
            parole = [w["text"] for w in pagina.extract_words(extra_attrs=["non_stroking_color"])
                      if rosso(w.get("non_stroking_color"))]
            if parole:
                estratto = " ".join(parole)[:60]
                problemi.append(f"{relativo}: testo rosso a pagina {numero} ({estratto}...)")
    pagine, _ = leggi_pdf(RADICE / relativo)
    for numero, testo in enumerate(pagine[:3], 1):
        for m in RE_SEGNAPOSTO.finditer(testo):
            problemi.append(f"{relativo}: segnaposto {m.group(0)} a pagina {numero}")
    return problemi


def chiavi_glossario(sorgente: Path | bytes) -> set[str]:
    """Chiavi delle voci del Glossario: le destinazioni con nome del PDF."""
    lettore = PdfReader(io.BytesIO(sorgente) if isinstance(sorgente, bytes) else sorgente)
    return {str(n) for n in lettore.named_destinations if not RE_DESTINAZIONE_LATEX.search(str(n))}


def controlla_collegamenti(relativo: str, chiavi: set[str]) -> list[str]:
    """Collegamenti al Glossario che portano a una chiave che non esiste."""
    problemi = []
    lettore = PdfReader(RADICE / relativo)
    for numero, pagina in enumerate(lettore.pages, 1):
        annotazioni = pagina.get("/Annots")
        for annotazione in (annotazioni.get_object() if annotazioni else []):
            azione = annotazione.get_object().get("/A")
            azione = azione.get_object() if azione else {}
            uri = str(azione.get("/URI") or "")
            if not uri.startswith((URL_GLOSSARIO + "#", URL_GLOSSARIO_WEB + "#")):
                continue
            frammento = uri.split("#", 1)[1]
            chiave = frammento.removeprefix("nameddest=")
            if chiave not in chiavi:
                problemi.append(f"{relativo}: a pagina {numero} un collegamento al Glossario porta alla "
                                f"chiave {chiave}, che non esiste nel Glossario")
    return sorted(set(problemi), key=problemi.index)


def controlla_glossario(base: str | None) -> tuple[set[str], list[str]]:
    """Chiavi del Glossario attuale e, se il Glossario è cambiato rispetto a base,
    le chiavi tolte: una chiave non cambia più e non si toglie."""
    if not (RADICE / GLOSSARIO).exists():
        return set(), []
    chiavi = chiavi_glossario(RADICE / GLOSSARIO)
    problemi = []
    if base and GLOSSARIO in file_modificati(base):
        try:
            prima = chiavi_glossario(git("show", f"{base}:{GLOSSARIO}", testo=False))
        except Errore:
            prima = set()
        for chiave in sorted(prima - chiavi):
            problemi.append(f"{GLOSSARIO}: tolta la chiave {chiave}; una chiave non cambia più: se la voce "
                            "si toglie o si unisce a un'altra, la chiave passa alla voce che la sostituisce")
    return chiavi, problemi


def file_modificati(base: str) -> set[str]:
    righe = git("diff", "--name-status", base, "--", *CARTELLE.values()).splitlines()
    return {r.split("\t")[-1] for r in righe if r and not r.startswith("D")}


def git(*argomenti: str, testo: bool = True):
    esito = subprocess.run(["git", *argomenti], cwd=RADICE, capture_output=True, text=testo)
    if esito.returncode != 0:
        errore = esito.stderr if testo else esito.stderr.decode(errors="replace")
        raise Errore(f"git {' '.join(argomenti)}: {errore.strip()}")
    return esito.stdout


def controlla_versioni(base: str, documenti: list[dict]) -> list[str]:
    """Ogni PDF con versione già presente in base e poi modificato deve avere una versione più alta."""
    try:
        git("rev-parse", "--verify", f"{base}^{{commit}}")
    except Errore:
        raise Errore(f"--base {base}: riferimento non trovato (nella CI serve il checkout "
                     "completo, con fetch-depth: 0)")
    per_file = {d["file"]: d for d in documenti}
    problemi = []
    for riga in git("diff", "--name-status", base, "--", *CARTELLE.values()).splitlines():
        stato, _, percorso = riga.partition("\t")
        d = per_file.get(percorso)
        if stato != "M" or not d or "versione" not in d:
            continue
        precedente = versione_copertina(leggi_pdf(git("show", f"{base}:{percorso}", testo=False))[0])
        if precedente and numeri(d["versione"]) <= numeri(precedente):
            problemi.append(f"{percorso}: PDF modificato senza una versione più alta "
                            f"({precedente} in {base}, {d['versione']} ora)")
    return problemi


# Glossario web
class ErroreVoce(Exception):
    """Testo di una voce del Glossario che non si può convertire in HTML."""


# Comandi delle voci che diventano un testo fisso
COSTANTI_GLOSSARIO = {"gruppo": "Ampalis Team", "proponente": "M31 S.r.l.",
                      "textless": "<", "textgreater": ">", "textperiodcentered": "·"}
# Caratteri speciali scritti con la barra rovesciata (\% e simili)
CARATTERI_GLOSSARIO = {"%": "%", "&": "&", "_": "_", "#": "#", "$": "$", "{": "{", "}": "}"}


class Convertitore:
    """Converte il testo di un campo dell'allegato, scritto come nel sorgente LaTeX, in HTML.
    Conosce solo i comandi ammessi nelle voci: un altro comando è un errore."""

    def __init__(self, chiavi: set[str]):
        self.chiavi = chiavi

    def converti(self, testo: str) -> str:
        self.t, self.i = testo, 0
        return self._fino_a(None)

    def _spazi(self) -> None:
        while self.i < len(self.t) and self.t[self.i] == " ":
            self.i += 1

    def _fino_a(self, chiusura: str | None) -> str:
        fuori = []
        while self.i < len(self.t):
            c = self.t[self.i]
            if chiusura and c == chiusura:
                self.i += 1
                return "".join(fuori)
            if c == "\\":
                fuori.append(self._comando())
            elif c == "{":
                self.i += 1
                fuori.append(self._fino_a("}"))
            elif c == "}":
                raise ErroreVoce("graffa chiusa senza apertura")
            elif self.t.startswith("---", self.i):
                fuori.append("—")
                self.i += 3
            elif self.t.startswith("--", self.i):
                fuori.append("–")
                self.i += 2
            elif c == "~":
                fuori.append("&nbsp;")
                self.i += 1
            else:
                fuori.append(e(c))
                self.i += 1
        if chiusura:
            raise ErroreVoce("graffa aperta e mai chiusa")
        return "".join(fuori)

    def _argomento(self) -> str:
        self._spazi()
        if not self.t.startswith("{", self.i):
            raise ErroreVoce("manca l'argomento tra graffe")
        self.i += 1
        return self._fino_a("}")

    def _grezzo(self, chiude: str) -> str:
        """Testo dalla parentesi aperta in posizione corrente fino a chiude, senza conversione
        (chiave o testo di un rimando); le graffe interne devono essere bilanciate."""
        profondita = 1 if chiude == "}" else 0
        for j in range(self.i + 1, len(self.t)):
            c = self.t[j]
            if c == "{":
                profondita += 1
            elif c == "}":
                profondita -= 1
            if (c == chiude and profondita == 0) or profondita < 0:
                if profondita < 0:
                    break
                valore, self.i = self.t[self.i + 1:j], j + 1
                return valore
        raise ErroreVoce(f"parentesi aperta e mai chiusa con {chiude}")

    def _comando(self) -> str:
        self.i += 1
        if self.i >= len(self.t):
            raise ErroreVoce("barra rovesciata alla fine del testo")
        if not self.t[self.i].isalpha():
            c = self.t[self.i]
            self.i += 1
            if c in CARATTERI_GLOSSARIO:
                return e(CARATTERI_GLOSSARIO[c])
            raise ErroreVoce(f"comando \\{c} non ammesso nelle voci")
        nome = re.match(r"[A-Za-z]+", self.t[self.i:]).group(0)
        self.i += len(nome)
        self._spazi()                      # come in TeX, gli spazi dopo un comando non contano
        if nome in COSTANTI_GLOSSARIO:
            if self.t.startswith("{}", self.i):
                self.i += 2
            return e(COSTANTI_GLOSSARIO[nome])
        if nome in ("emph", "textit"):
            return f"<em>{self._argomento()}</em>"
        if nome == "texttt":
            return f"<code>{self._argomento()}</code>"
        if nome == "vedi":
            testo = None
            if self.t.startswith("[", self.i):
                testo = self._grezzo("]")
                self._spazi()
            if not self.t.startswith("{", self.i):
                raise ErroreVoce("\\vedi senza chiave")
            chiave = self._grezzo("}").strip()
            if chiave not in self.chiavi:
                raise ErroreVoce(f"rimando alla chiave {chiave}, che non esiste")
            mostrato = Convertitore(self.chiavi).converti(testo) if testo else e(chiave.replace("-", " "))
            return f'<a class="rimando" href="#{e(chiave)}">{mostrato}</a>'
        raise ErroreVoce(f"comando \\{nome} non ammesso nelle voci (ammessi: \\vedi, \\emph, \\textit, "
                         "\\texttt, \\gruppo, \\proponente e i caratteri speciali)")


def voci_glossario(sorgente: Path | bytes) -> tuple[dict, list[dict], list[str]]:
    """Legge l'allegato del Glossario: versione e data, parti con i gruppi alfabetici e le
    voci, e i problemi trovati (allegato mancante, righe non riconosciute, chiavi doppie,
    chiavi diverse dalle destinazioni con nome, versione e data diverse dalla copertina)."""
    lettore = PdfReader(io.BytesIO(sorgente) if isinstance(sorgente, bytes) else sorgente)
    if ALLEGATO_GLOSSARIO not in lettore.attachments:
        return {}, [], [f"{GLOSSARIO}: manca l'allegato {ALLEGATO_GLOSSARIO} con le voci, da cui si genera "
                        "il Glossario web: il Glossario va compilato con il sorgente che scrive l'allegato"]
    righe = lettore.attachments[ALLEGATO_GLOSSARIO][0].decode("utf-8").splitlines()
    info, parti, problemi, voce = {}, [], [], None
    for numero, riga in enumerate(righe, 1):
        campo, _, valore = riga.partition(" ")
        campo = campo.removeprefix("@")
        if not riga.strip():
            continue
        if campo in ("versione", "data"):
            info[campo] = valore.strip()
        elif campo == "parte":
            parti.append({"titolo": valore.strip(), "lettere": []})
        elif campo == "lettera" and parti:
            parti[-1]["lettere"].append({"lettera": valore.strip(), "voci": []})
        elif campo == "voce" and parti and parti[-1]["lettere"]:
            voce = {"chiave": valore.strip()}
            parti[-1]["lettere"][-1]["voci"].append(voce)
        elif campo in ("termine", "inglese", "definizione", "fonte") and voce is not None:
            voce[campo] = valore
        else:
            problemi.append(f"{GLOSSARIO}: riga {numero} dell'allegato non riconosciuta ({riga[:50]})")
    voci = [v for p in parti for g in p["lettere"] for v in g["voci"]]
    viste: set[str] = set()
    for v in voci:
        if v["chiave"] in viste:
            problemi.append(f"{GLOSSARIO}: chiave {v['chiave']} usata da più voci")
        viste.add(v["chiave"])
        for campo in ("termine", "definizione"):
            if not v.get(campo, "").strip():
                problemi.append(f"{GLOSSARIO}: la voce {v['chiave']} non ha {campo}")
    destinazioni = {str(n) for n in lettore.named_destinations if not RE_DESTINAZIONE_LATEX.search(str(n))}
    for chiave in sorted(viste - destinazioni):
        problemi.append(f"{GLOSSARIO}: la chiave {chiave} è nell'allegato ma non è una destinazione del PDF")
    for chiave in sorted(destinazioni - viste):
        problemi.append(f"{GLOSSARIO}: la destinazione {chiave} del PDF non è una voce dell'allegato")
    pagine, _ = leggi_pdf(sorgente)
    copertina = versione_copertina(pagine)
    if copertina and info.get("versione") != copertina:
        problemi.append(f"{GLOSSARIO}: allegato della versione {info.get('versione', '?')}, ma {copertina} "
                        "in copertina: l'allegato va rigenerato con il PDF")
    m_data = RE_DATA_COPERTINA.search(pagine[0]) if pagine else None
    if m_data and info.get("data") != m_data.group(1):
        problemi.append(f"{GLOSSARIO}: allegato del {info.get('data', '?')}, ma {m_data.group(1)} in copertina")
    return info, parti, problemi


def html_voci(parti: list[dict]) -> tuple[list[str], list[str], list[str]]:
    """Voci in HTML, menu delle parti e problemi di conversione, uno per campo."""
    chiavi = {v["chiave"] for p in parti for g in p["lettere"] for v in g["voci"]}
    conv = Convertitore(chiavi)
    corpo, menu, problemi = [], [], []

    def campo(v: dict, nome: str) -> str:
        try:
            return conv.converti(v.get(nome, ""))
        except ErroreVoce as err:
            problemi.append(f"{GLOSSARIO}: voce {v['chiave']}, {nome}: {err}")
            return e(v.get(nome, ""))

    for parte in parti:
        pid = re.sub(r"[^a-z0-9]+", "-", parte["titolo"].lower()).strip("-")
        menu.append(f'<a href="#{e(pid)}">{e(parte["titolo"])}</a>')
        corpo.append(f'<h2 id="{e(pid)}">{e(parte["titolo"])}</h2>')
        corpo.append('<p class="lettere">' + " ".join(
            f'<a href="#{e(pid)}-{e(g["lettera"])}">{e(g["lettera"])}</a>' for g in parte["lettere"]) + "</p>")
        for g in parte["lettere"]:
            corpo.append(f'<h3 class="lettera" id="{e(pid)}-{e(g["lettera"])}">{e(g["lettera"])}</h3>')
            for v in g["voci"]:
                k = e(v["chiave"])
                inglese = (f' <span class="en" lang="en">· {campo(v, "inglese")}</span>'
                           if v.get("inglese", "").strip() else "")
                fonte = (f'<p class="fonte">Fonte: {campo(v, "fonte")}</p>'
                         if v.get("fonte", "").strip() else "")
                corpo.append(f'<article class="voce" id="{k}"><h4>{campo(v, "termine")}{inglese}'
                             f'<a class="ancora" href="#{k}" aria-label="Collegamento a questa voce">#</a></h4>'
                             f'<p>{campo(v, "definizione")}</p>{fonte}</article>')
    return corpo, menu, problemi


def controlla_glossario_web() -> list[str]:
    """Problemi che impediscono di generare il Glossario web dal Glossario attuale."""
    if not (RADICE / GLOSSARIO).exists():
        return []
    _, parti, problemi = voci_glossario(RADICE / GLOSSARIO)
    if parti:
        problemi += html_voci(parti)[2]
    return problemi


def pagina_glossario(sito: dict, logo: str) -> tuple[str | None, list[str]]:
    """HTML del Glossario web, oppure None con i problemi che lo impediscono."""
    if not (RADICE / GLOSSARIO).exists():
        return None, []
    info, parti, problemi = voci_glossario(RADICE / GLOSSARIO)
    if not parti:
        return None, problemi
    corpo, menu, problemi_html = html_voci(parti)
    problemi += problemi_html
    if problemi:
        return None, problemi
    n = sum(len(g["voci"]) for p in parti for g in p["lettere"])
    versione, data = e(info.get("versione", "")), e(info.get("data", ""))
    pagina = string.Template(MODELLO_GLOSSARIO.read_text(encoding="utf-8")).substitute(
        nome=e(sito["nome"]),
        sottotitolo=e(sito["sottotitolo"]),
        logo=logo,
        versione=versione,
        data=data,
        numero_voci=n,
        glossario_pdf=e(GLOSSARIO),
        allegato=e(ALLEGATO_GLOSSARIO),
        menu="".join(menu),
        voci="\n".join(corpo),
    )
    return pagina, []


# Pagina
def e(testo) -> str:
    return html.escape(str(testo), quote=True)


def titolo_html(d: dict) -> str:
    # I nomi dei documenti vanno in corsivo; i verbali, il diario e il report no.
    if d["tipo"] in ("documento", "lettera"):
        return f"<em>{e(d['titolo'])}</em>"
    return e(d["titolo"])


def collegamento(d: dict, contenuto: str, etichetta: str, classe: str = "") -> str:
    attributo_classe = f' class="{classe}"' if classe else ""
    return (f'<a{attributo_classe} href="{e(d["file"])}" target="_blank" rel="noopener" '
            f'aria-label="{e(etichetta)} (PDF, si apre in una nuova scheda)">{contenuto}</a>')


def riga(d: dict, web: bool = False) -> str:
    data = (f'<time class="doc-data" datetime="{e(d["data"])}">{e(d["data"])}</time>'
            if d["tipo"] in ("verbale", "diario", "report") else "")
    versione = f'<span class="doc-meta">v{e(d["versione"])}</span>' if "versione" in d else ""
    etichetta = d["titolo"]
    if "data" in d:
        etichetta += f' del {d["data"]}'
    if "versione" in d:
        etichetta += f', versione {d["versione"]}'
    contenuto = (f'{data}<span class="doc-titolo">{titolo_html(d)}</span>{versione}'
                 '<span class="doc-freccia" aria-hidden="true">↗</span>')
    if web and d["file"] == GLOSSARIO:     # accanto al Glossario in PDF, la sua versione web
        return (f'<li class="con-web">{collegamento(d, contenuto, etichetta)}'
                f'<a class="versione-web" href="{PAGINA_GLOSSARIO}">versione web</a></li>')
    return f"<li>{collegamento(d, contenuto, etichetta)}</li>"


def elenco_html(titolo: str, voci: list[dict], web: bool = False) -> str:
    if not voci:
        return ""
    return f"<h4>{e(titolo)}</h4><ul class=\"documenti\">" + "".join(riga(d, web) for d in voci) + "</ul>"


def blocco(uso: str, documenti: list[dict], web: bool = False) -> str:
    del_uso = [d for d in documenti if d["uso"] == uso and d["tipo"] != "lettera"]
    piu_recenti = lambda tipo: sorted((d for d in del_uso if d["tipo"] == tipo),
                                      key=lambda d: (d["data"], d["titolo"]), reverse=True)
    titolo_blocco, titolo_verbali = ETICHETTE[uso]
    parti = [f'<section class="blocco"><h3>{titolo_blocco}</h3>']
    if not del_uso:
        parti.append('<p class="vuoto">Nessun documento.</p>')
    parti.append(elenco_html("Documenti", sorted((d for d in del_uso if d["tipo"] == "documento"),
                                                 key=lambda d: d["titolo"].casefold()), web))
    parti.append(elenco_html(titolo_verbali, piu_recenti("verbale")))
    parti.append(elenco_html("Diari di bordo", piu_recenti("diario")))
    parti.append(elenco_html("Report settimanali per M31", piu_recenti("report")))
    parti.append("</section>")
    return "".join(parti)


def sezione(c: dict, documenti: list[dict], web: bool = False) -> str:
    parti = [f'<section class="consegna" id="{e(c["id"])}" aria-labelledby="titolo-{e(c["id"])}">',
             '<div class="consegna-testata">'
             f'<h2 id="titolo-{e(c["id"])}">{e(c["titolo"])}</h2>'
             f'<time datetime="{e(c["data"])}">{e(c["data"])}</time></div>']
    lettera = next((d for d in documenti if d["tipo"] == "lettera"), None)
    if lettera:
        contenuto = ('<span><span class="lettera-etichetta">Da leggere per prima</span>'
                     f'<span class="lettera-titolo">{titolo_html(lettera)}</span>'
                     f'<span class="lettera-meta"><time datetime="{e(lettera["data"])}">'
                     f'{e(lettera["data"])}</time> · PDF</span></span>'
                     '<span class="lettera-freccia" aria-hidden="true">↗</span>')
        parti.append(collegamento(lettera, contenuto, f'{lettera["titolo"]} del {lettera["data"]}', "lettera"))
    parti.append('<div class="blocchi">' + blocco("esterno", documenti, web) + blocco("interno", documenti, web)
                 + "</div>")
    parti.append("</section>")
    return "\n".join(parti)


def oggi() -> str:
    try:
        from zoneinfo import ZoneInfo
        return dt.datetime.now(ZoneInfo("Europe/Rome")).date().isoformat()
    except Exception:
        return dt.date.today().isoformat()


# Logica centrale
def main() -> int:
    ap = argparse.ArgumentParser(description="Genera la vista web della documentazione.")
    ap.add_argument("--uscita", default="_site", help="cartella di uscita (predefinita: _site)")
    ap.add_argument("--controlla", action="store_true", help="controlla i PDF, senza generare")
    ap.add_argument("--base", help="con --controlla, riferimento git con cui confrontare le versioni "
                                   "(per esempio origin/main)")
    args = ap.parse_args()

    try:
        dati = carica_elenco()
        consegne = dati["consegne"]
        documenti, problemi = analizza_tutti(consegne)
        if args.controlla and args.base:
            problemi += controlla_versioni(args.base, documenti)
        if args.controlla:
            da_leggere = file_modificati(args.base) if args.base else {d["file"] for d in documenti}
            chiavi, problemi_glossario = controlla_glossario(args.base)
            problemi += problemi_glossario
            problemi += controlla_glossario_web()
            for d in documenti:
                if d["tipo"] in CON_VERSIONE and d["file"] in da_leggere:
                    problemi += controlla_contenuto(d["file"])
                    problemi += controlla_collegamenti(d["file"], chiavi)
    except Errore as err:
        print(f"ERRORE: {err}", file=sys.stderr)
        return 1

    if args.controlla:
        for d in sorted(documenti, key=lambda d: (d["consegna"], d["file"])):
            print(f'{d["consegna"]:<12} {d["tipo"]:<9} {d.get("versione", "-"):<8} {d["file"]}')
        for p in problemi:
            print(f"ERRORE {p}", file=sys.stderr)
        n = len(problemi)
        print(f"Controllo completato: {len(documenti)} documenti, {n} {'errore' if n == 1 else 'errori'}.")
        return 1 if problemi else 0

    # Su main un problema non ferma la pubblicazione: lo segnala il controllo sulla pull request.
    for p in problemi:
        print(f"AVVISO {p}", file=sys.stderr)

    sito = dati["sito"]
    uscita = Path(args.uscita)
    if not uscita.is_absolute():
        uscita = RADICE / uscita
    if uscita.exists():
        shutil.rmtree(uscita)
    uscita.mkdir(parents=True)

    logo = "logo" + Path(sito["logo"]).suffix.lower()
    shutil.copyfile(RADICE / sito["logo"], uscita / logo)

    # Glossario web: se non si può generare, la pagina principale resta senza collegamento
    glossario_web, problemi_glossario = pagina_glossario(sito, logo)
    for p in problemi_glossario:
        print(f"AVVISO {p}", file=sys.stderr)
    if glossario_web:
        (uscita / PAGINA_GLOSSARIO).write_text(glossario_web, encoding="utf-8")
    web = glossario_web is not None

    sezioni: list[str] = []
    for c in reversed(consegne):   # dalla più recente
        della_consegna = [d for d in documenti if d["consegna"] == c["id"]]
        for d in della_consegna:
            destinazione = uscita / d["file"]
            destinazione.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(RADICE / d["file"], destinazione)
        if della_consegna:
            sezioni.append(sezione(c, della_consegna, web))
    if not sezioni:
        sezioni.append('<p class="nessuno">Nessun documento ancora pubblicato.</p>')

    sha = os.environ.get("GITHUB_SHA", "")[:7]
    versione_sito = (f' dal <a href="{e(sito["repository"])}/commit/{e(sha)}">commit {e(sha)}</a>'
                     if sha else "")
    componenti = "\n".join(f"      <li>{e(n)}</li>" for n in sito["componenti"])

    pagina = string.Template(MODELLO.read_text(encoding="utf-8")).substitute(
        nome=e(sito["nome"]),
        gruppo=e(sito["gruppo"]),
        corso=e(sito["corso"]),
        sottotitolo=e(sito["sottotitolo"]),
        presentazione=e(" ".join(sito["presentazione"].split())),
        componenti=componenti,
        email=e(sito["email"]),
        repository=e(sito["repository"]),
        logo=logo,
        consegne="\n".join(sezioni),
        glossario_web=(f'<nav class="pulsanti" aria-label="Glossario"><a class="pulsante" '
                       f'href="{PAGINA_GLOSSARIO}">Glossario web</a></nav>' if web else ""),
        data_generazione=oggi(),
        versione_sito=versione_sito,
    )
    (uscita / "index.html").write_text(pagina, encoding="utf-8")

    dove = uscita.relative_to(RADICE) if uscita.is_relative_to(RADICE) else uscita
    print(f"Vista web in {dove}: {len(documenti)} documenti pubblicati"
          + (f", con il {PAGINA_GLOSSARIO}." if web else ", senza il Glossario web."))
    return 0


if __name__ == "__main__":
    sys.exit(main())
