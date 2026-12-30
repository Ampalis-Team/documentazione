# Automazioni del repository documentazione

Script e dati delle automazioni descritte nelle Norme di Progetto (paragrafo sulle automazioni). I workflow sono in `.github/workflows/`, gli script qui. Gli script usano solo la libreria standard di Python 3.12, più `pypdf` dove leggono i PDF.

| Workflow | Script | Quando | Controllo obbligatorio |
|---|---|---|---|
| `vista-web.yml` | `vista-web/genera.py` | pull request e `main` | sì: *Genera la vista web* |
| `verifica.yml` | `verifica.py`, poi `riesegui.py` | pull request e revisioni | sì: *Verifica della pull request* |
| `commit.yml` | `commit.py`, poi `riesegui.py` | pull request | sì: *Messaggi dei commit* |
| `rami.yml` | `rami.py` | pull request | sì: *Nome del ramo* |
| `leggibilita.yml` | `leggibilita.py` | pull request con PDF | no, solo segnalazione |
| `project-board-automatica.yml` | `project_board.py` | issue, pull request, push; non per Dependabot, le cui esecuzioni non ricevono i secret | no |
| `scadenze.yml` | `scadenze.py` | ogni giorno, 7:00 (ora di Roma), con un recupero alle 15:33 (paragrafo sui ritardi) | no |
| `ricorrenti.yml` | `ricorrenti.py` | ora di Roma: domenica, 20:00: diario di bordo e, nell'ultima settimana dello sprint, Piano di Progetto (nella milestone dello sprint che si chiude); lunedì, 18:00: verbale interno; martedì, 20:00: report settimanale per l'incontro con M31 del mercoledì; mercoledì, 17:00: verbale esterno; poi ogni due ore, per le issue che mancano (paragrafo sui ritardi) | no |
| `consuntivo.yml` | `consuntivo.py` | solo a mano, a sprint concluso, con le issue dello sprint chiuse tranne il Piano di Progetto | no |
| `consegna.yml` | `consegna.py` | a mano, prima di RTB e PB | no |
| `.github/dependabot.yml` | Dependabot | ogni mese | no |

Dati:
- `ruoli.toml`: componenti e utenti GitHub, sprint con periodo e ruoli (matrice della Dichiarazione degli Impegni), costi orari;
- `calendario-diari.toml`: date dei diari di bordo;
- `parole.txt`: parole corrette che il dizionario italiano non conosce.

Li tiene aggiornati l'Amministratore. Se uno sprint si allunga (Norme di Progetto, metodo di lavoro), sposta le date di quello sprint e dei successivi in `ruoli.toml`, nelle milestone e nelle iterazioni della Project Board.

## Da fare una volta, su GitHub

Lo fanno i proprietari dell'organizzazione. Nessun token e nessuna chiave vanno scritti nei file.

### 1. GitHub App per la Project Board

Il token predefinito delle Actions non può modificare i progetti dell'organizzazione. Una GitHub App dell'organizzazione dà ai workflow un token che dura un'ora, non scade come un token personale e non dipende da una persona. L'app scrive anche le issue e i commenti delle automazioni (issue ricorrenti, promemoria delle scadenze, avvisi del consuntivo): risultano di `ampalis-team-automazioni[bot]`, con il nome e il logo dell'app, e, a differenza di quelle del token predefinito, avviano gli altri workflow, per esempio quello che mette le issue ricorrenti nell'iterazione dello sprint.

Si crea da *Ampalis-Team → Settings → Developer settings → GitHub Apps → New GitHub App*:

| Campo | Valore |
|---|---|
| GitHub App name | `Ampalis Team Automazioni` (deve essere unico su GitHub: se è già preso, aggiungere per esempio `C4`) |
| Description | `Automazioni della Project Board e del consuntivo delle ore del repository documentazione.` |
| Homepage URL | `https://github.com/Ampalis-Team/documentazione` |
| Callback URL | vuoto |
| Expire user authorization tokens | lasciare come è |
| Request user authorization (OAuth) during installation | non selezionato |
| Enable Device Flow | non selezionato |
| Setup URL | vuoto |
| Webhook, Active | **non selezionato** (l'app non riceve eventi: la usano solo i workflow) |
| Repository permissions | *Issues*: Read and write; *Pull requests*: Read-only; *Metadata*: Read-only (obbligatorio, si imposta da solo) |
| Organization permissions | *Projects*: Read and write |
| Account permissions | nessuno |
| Where can this GitHub App be installed? | *Only on this account* |

Poi:
1. *Create GitHub App*. Nella pagina dell'app copiare il **Client ID** (comincia con `Iv`; non serve l'App ID). Nella sezione *Display information* si può caricare il logo del gruppo, che compare accanto alle issue aperte dall'app.
2. In fondo alla stessa pagina, *Private keys → Generate a private key*: si scarica un file `.pem`.
3. Nel menu a sinistra, *Install App → Install* su `Ampalis-Team`, scegliendo *Only select repositories* e il repository `documentazione` (dal PoC si aggiunge quello del codice).
4. In *documentazione → Settings → Secrets and variables → Actions*:
   - scheda *Variables*: `APP_CLIENT_ID` con il Client ID e `PROGETTO_NUMERO` con il numero che compare nell'indirizzo della Project Board (`.../orgs/Ampalis-Team/projects/N`), per la Project Board del gruppo `1`;
   - scheda *Secrets*: `APP_PRIVATE_KEY` con tutto il contenuto del file `.pem`, righe `BEGIN` ed `END` comprese.
5. Cancellare il file `.pem` dal computer: se serve, se ne genera una nuova dalla pagina dell'app.

Fino a quando `APP_CLIENT_ID`, `APP_PRIVATE_KEY` e `PROGETTO_NUMERO` non ci sono, i workflow della Project Board e del consuntivo terminano senza fare nulla, mentre issue ricorrenti e scadenze usano il token predefinito e risultano di `github-actions[bot]`.

### 2. Project Board

- Campi (*Settings* della Project Board), con i nomi in italiano (Norme di Progetto, paragrafo sulla lingua): `Status` con le opzioni Sprint Backlog, Attivo, In corso, In revisione, Completato, Scartato; `Iterazione` di due settimane, con un'iterazione per sprint (*Primo sprint* dal 2026-11-04, *Secondo sprint* dal 2026-11-16 e così via); due campi *Number* da creare: `Ore effettive` e `Ore di verifica` (le ore previste non sono un campo: il consuntivo le legge da `ruoli.toml`, chiave `previste`); un campo *Multi select* da creare: `Verificatori`, con un'opzione per ogni componente scritta come in `ruoli.toml` (Nome Cognome), da compilare con tutti i verificatori della issue; un campo *Single select* da creare: `Ruolo (se diverso)`, con le opzioni Responsabile, Amministratore, Analista, Progettista, Programmatore e Verificatore, da compilare solo quando l'assegnatario svolge la issue in un ruolo diverso dal suo nello sprint (le ore di verifica contano sempre come Verificatore). Dalle *Norme di Progetto* 1.9.0 (VI13-D16) il campo `Ore di verifica` serve solo per le issue verificate prima di quella versione; dalla 1.11.0 (VI15-D10) il campo `Verificatori` dice chi verifica una issue senza pull request, e se quel componente non scrive le ore nel suo commento il consuntivo segnala la issue. Per il resto ogni verificatore scrive la durata di ogni sua revisione, *Request changes* o *Approve*, nel testo della revisione, e il consuntivo le somma per verificatore. Dalla versione 1.10.0 (VI14-D06) la forma richiesta è la riga finale `Ore di verifica: 0,5`, con la virgola o con il punto: quando c'è, il consuntivo conta solo quella e ignora le altre durate scritte nel testo, per esempio `max_age 1h`. Senza la riga, come nelle revisioni precedenti, vale la durata scritta nel testo (`45 min`, `1h30`, `mezz'ora`). Legge le revisioni e i commenti dei verificatori nelle pull request unite che chiudono la issue (se l'ha chiusa un commit, quella che lo contiene; se è chiusa a mano, quelle unite che la citano) o, per le impostazioni senza file, i commenti con l'esito o con la riga `Ore di verifica` nella issue; ogni pull request si conta una sola volta, anche se cita più issue. Una revisione con esito senza durata, con più durate o oltre otto ore è un dato mancante, segnalato con il collegamento, a meno che il verificatore abbia scritto la durata in un suo commento nella pull request. Per le issue precedenti, senza durate nelle revisioni: il consuntivo divide le ore di verifica in parti uguali tra i verificatori selezionati; se `Verificatori` è vuoto, le ore di verifica vanno a chi ha approvato la pull request che ha chiuso la issue; se la issue l'ha chiusa un commit (con `Closes #N` nel messaggio), a chi ha approvato la pull request unita che contiene quel commit o, se non c'è, quella unita che cita la issue, e il riepilogo lo segnala tra le note. Ore di verifica senza nessun verificatore sono un dato mancante: il consuntivo non le conta e le segnala. I campi non si sommano mai alle durate delle revisioni. Se per eccezione una issue ha più assegnatari, le `Ore effettive` scritte contano per ciascuno, e il riepilogo del consuntivo lo segnala tra le note. I quattro campi sono campi delle issue dell'organizzazione (*issue fields*) mostrati nella Project Board: il consuntivo li legge con l'API REST dei progetti, perché quella GraphQL non li restituisce tra i valori degli elementi. Gli script cercano questi nomi esatti: se cambiano, vanno cambiati anche in `project_board.py` e `consuntivo.py`.
- Automazioni comprese (*Workflows* della Project Board): *Auto-add to project* dal repository `documentazione`, filtro `is:issue,pr is:open` (con il piano Free se ne attiva una sola); *Item added to project*: Status Attivo; *Item closed* e *Pull request merged*: Status Completato. Una issue chiusa come non pianificata (*Close as not planned*) la sposta in Scartato `project_board.py`.

### 3. Foglio delle ore di orologio

Dallo Sprint 2 il foglio Google Sheets serve solo alle ore di orologio che un'automazione non può ricavare (verbali, formazione e altro): una riga per componente e per sprint, nella scheda *Ore*, con le colonne `Sprint` (2, S2 o Sprint 2), `Componente`, `Verbali`, `Formazione`, `Altro` e `Note`. L'automazione trova le colonne dal nome e ignora `Note`, quindi i nomi non si cambiano. Le righe dello Sprint 1, con ore produttive e costi, sono nella scheda *Archivio Sprint 1*, che non si pubblica. Per farlo leggere al consuntivo:
1. nel foglio, *File → Condividi → Pubblica sul web*;
2. scegliere la scheda *Ore* (non *Intero documento* né l'archivio) e il formato *Valori separati da virgola (.csv)*, poi *Pubblica*;
3. copiare l'indirizzo e salvarlo in *documentazione → Settings → Secrets and variables → Actions → Variables* come `FOGLIO_ORE_CSV`.

La pubblicazione si aggiorna da sola quando cambia il foglio. Chi ha l'indirizzo può leggere la scheda, non modificarla. Le ore di riunione non si scrivono nel foglio: il consuntivo le prende dai verbali, contando solo i componenti nella lista dei partecipanti; chi è presente solo in parte si scrive nel verbale con l'orario tra parentesi, per esempio `Nome Cognome (dalle 17:00)`. La stesura dei verbali invece si scrive nel foglio, colonna `Verbali`: non è produttiva, quindi nelle issue della stesura (titolo che comincia con `Scrivere verbale`) il consuntivo non legge le Ore effettive. La verifica dei verbali è invece produttiva: il verificatore scrive la sua durata nella revisione della pull request del verbale, come per gli altri prodotti. Approvazione e firma dei verbali esterni sono lavoro del Responsabile, con le Ore effettive nella loro issue. L'indirizzo da salvare è quello del CSV (`.../pub?...&output=csv`), non quello della pagina web (`pubhtml`).

Il consuntivo non parte da solo: si avvia a mano (*Actions → Consuntivo delle ore → Run workflow*) a sprint concluso, di norma il lunedì di inizio del nuovo sprint, quando il foglio è compilato, i campi delle ore delle issue sono compilati e tutte le issue dello sprint sono chiuse, tranne l'aggiornamento del Piano di Progetto. Se nella milestone dello sprint restano altre issue aperte, l'esecuzione non calcola nulla: le elenca nel riepilogo e termina con un errore. Per una prova si sceglie *Prova* in *Run workflow*: l'esecuzione calcola anche con issue aperte e non apre né chiude le issue di avviso; si può avviare anche dal ramo di una pull request, scegliendolo in *Use workflow from*. Il numero dello sprint è un dato di avvio obbligatorio: non si ricava dal giorno, perché una riesecuzione in un altro giorno deve calcolare lo stesso sprint.

La prima esecuzione non comprende l'aggiornamento del Piano di Progetto, la cui issue si chiude dopo la riunione: è un consuntivo provvisorio, e il titolo del riepilogo lo dice (*Consuntivo provvisorio dello Sprint N*). Quando quella issue è chiusa con le sue Ore effettive, il Responsabile dello sprint riesegue la stessa run con *Re-run all jobs*: la riesecuzione conta anche quelle ore, il titolo diventa *Consuntivo dello Sprint N* e il link citato nel Piano di Progetto resta lo stesso (VI14-D04). Il titolo dipende dallo stato della issue, non dalla data. Una riesecuzione usa il codice e i dati di avvio della prima: una run avviata prima di questa versione di `consuntivo.py` non prende quindi il titolo provvisorio o definitivo.

### 4. Etichette e tipi

- Creare l'etichetta `infrastructure` (*Issues → Labels*), con la descrizione della tabella delle etichette delle Norme di Progetto.
- Creare l'etichetta `automatic`, con la descrizione *Issue creata da un'automazione del repository*: `ricorrenti.py` la mette su ogni issue che crea, `consuntivo.py` sulle issue di avviso.
- Nell'organizzazione (*Settings → Issue types*) devono esistere Task, Feature e Bug.

### 5. Ruleset

In *Settings → Rules → Rulesets* ci sono due ruleset (Norme di Progetto, paragrafo sui ruleset):
- *Protezione dei push verso main*, sul ramo predefinito: pull request con almeno un'approvazione, *Dismiss stale pull request approvals* spento, solo *merge commit*, *Block force pushes*; in *Require status checks to pass* i controlli obbligatori *Genera la vista web*, *Verifica della pull request*, *Messaggi dei commit* e, dopo l'unione di `rami.yml`, *Nome del ramo*, tutti con origine GitHub Actions e senza *Require branches to be up to date*;
- *Protezione cancellazione dei branch*, su tutti i rami: *Restrict deletions*.

In entrambi la lista delle eccezioni (*Bypass list*) ha solo il Responsabile in carica: a ogni cambio di sprint l'Amministratore del nuovo sprint vi sostituisce il Responsabile uscente con quello nuovo, insieme a `ruoli.toml`. Il Responsabile usa il bypass del primo ruleset solo per diari di bordo, report settimanali e firme dei verbali esterni, e quello del secondo per cancellare i rami uniti.

### 6. Repository

Lasciare disattivata *Automatically delete head branches*: i rami di lavoro li cancella il Responsabile subito dopo l'unione, dalla pagina della pull request (*Delete branch*), perché il ruleset vieta la cancellazione agli altri componenti.

### 7. Repository del codice

Le issue del codice stanno nel repository del codice e nella stessa Project Board (Norme di Progetto, paragrafo sul PoC e sul repository del codice). Le automazioni restano qui:

- *Consuntivo delle ore* legge le issue di tutti i repository della Project Board. Le distingue per repository e numero, perché i numeri si ripetono tra un repository e l'altro, e nel riepilogo e nella issue di avviso cita quelle degli altri repository con il nome completo (`Ampalis-Team/nome#N`), che GitHub collega alla issue. Le issue aperte nella milestone dello sprint fermano il calcolo in qualunque repository; per questo il repository del codice ha le stesse milestone, con gli stessi nomi (`Sprint N`).
- *Project Board automatica* si richiama dal repository del codice con un workflow breve, `.github/workflows/project-board-automatica.yml`:

```yaml
name: Project Board automatica

on:
  issues:
    types: [opened, closed]
  pull_request:
    types: [opened, reopened]
  push:

permissions:
  contents: read
  issues: read

jobs:
  project:
    uses: Ampalis-Team/documentazione/.github/workflows/project-board-automatica.yml@main
    with:
      app-client-id: ${{ vars.APP_CLIENT_ID }}
      progetto-numero: ${{ vars.PROGETTO_NUMERO }}
    secrets:
      APP_PRIVATE_KEY: ${{ secrets.APP_PRIVATE_KEY }}
```

  Il workflow di questo repository scarica gli script da `main` della documentazione e lavora sul repository che lo richiama: aggiunge issue e pull request alla Project Board, le mette nell'iterazione in corso e sposta in *In corso* le issue citate con `Refs #N` nei commit.
- La GitHub App va installata anche sul repository del codice (*Settings* dell'organizzazione, *GitHub Apps*, *Configure*, *Repository access*), altrimenti il suo token non ne legge le issue. `APP_CLIENT_ID`, `PROGETTO_NUMERO` e `APP_PRIVATE_KEY` conviene definirli a livello di organizzazione, così valgono per entrambi i repository; se il piano dell'organizzazione non li rende disponibili al repository del codice, si copiano nelle sue impostazioni.
- *Scadenze* e *Issue ricorrenti* riguardano per ora solo questo repository.

## Nome del ramo

`rami.py` controlla il nome del ramo di ogni pull request (i rami `dependabot/` sono esclusi):
- forma `tipo/nome`, con tipo `docs`, `feat`, `fix` o `chore` e il nome in minuscolo, con lettere, cifre, trattini, punti e il trattino basso dei file con la data;
- `docs/` con un solo PDF: il nome del file senza estensione, seguito dalla versione della issue (`docs/norme-di-progetto-1.7.0`); solo il nome per la prima pubblicazione di un documento con la data (`docs/20261207_verbale-interno`), per diari di bordo, report settimanali e modelli. La versione in copertina ha lo stesso X del ramo e Y uguale o maggiore (le correzioni chieste dalla verifica alzano Z, le aggiunte Y), oppure è la X+1.0.0 dell'approvazione per il rilascio aggiunta nella stessa pull request. Con più PDF il controllo guarda solo la forma;
- `feat/`, `fix/` e `chore/`: il numero di una issue aperta, citata nei commit con ` - Refs #N`, in fondo al nome (`fix/consuntivo-154`).

## Avvisi delle esecuzioni programmate

GitHub avvisa di un errore in un workflow programmato solo chi ha modificato per ultimo l'orario (`cron`) nel file. A ogni cambio di ruolo il nuovo Amministratore modifica una riga dell'orario in `scadenze.yml` e `ricorrenti.yml`, per esempio spostando i minuti di uno (da `3 7 * * *` a `4 7 * * *`), con una pull request come le altre. Il consuntivo non ha orario: gli errori li vede chi lo avvia, e a tutti arrivano con la issue di avviso.

## Ritardi delle esecuzioni programmate

GitHub può far partire in ritardo le esecuzioni programmate, anche di ore, soprattutto allo scoccare dell'ora, oppure saltarle: tra il 2026-11-29 e il 2026-12-02 sono partite da 6 a 20 ore dopo l'orario e alcune non sono partite. Per questo `scadenze.yml` e `ricorrenti.yml` usano gli orari di Roma (campo `timezone`, che segue anche l'ora legale), partono qualche minuto dopo l'ora e non fanno partire due esecuzioni insieme.

`scadenze.yml` parte alle 7:03 e di nuovo alle 15:33. Il promemoria si manda una sola volta per scadenza, il giorno prima; se quel giorno non è partito, per esempio perché l'esecuzione è slittata dopo la mezzanotte, `scadenze.py` lo manda il giorno della scadenza, solo per le issue che esistevano già da prima del giorno del promemoria.

`ricorrenti.yml` parte tre minuti dopo ogni orario e poi ogni due ore. `ricorrenti.py` non guarda quale orario lo ha avviato, ma l'ora di Roma in cui parte: crea solo le issue il cui orario è già passato e che mancano ancora, fino alla loro scadenza (il lunedì per diario di bordo e Piano di Progetto, il giorno dell'incontro per il report settimanale, quattro giorni dopo per i verbali). Così un ritardo non anticipa e non sposta di giorno nessuna issue, e un'esecuzione saltata si recupera con la successiva.

Una issue non si ricrea se ce n'è già una, aperta o chiusa, con lo stesso titolo, oppure una dello stesso tipo creata dopo l'orario, anche se poi il titolo è stato corretto (per esempio perché l'incontro ha cambiato giorno). Le issue appena create che l'elenco di GitHub non mostra ancora si cercano per numero. Una issue che non serve si chiude come non pianificata: se si cancellasse, l'automazione la ricreerebbe fino alla scadenza.

## Prove in locale

Dalla cartella `automazioni`:

```
ADESSO="2026-12-06 20:05" PROVA=1 GITHUB_TOKEN=... python3 ricorrenti.py   # la domenica: diario di bordo e Piano di Progetto
ADESSO="2026-12-08 20:05" PROVA=1 GITHUB_TOKEN=... python3 ricorrenti.py   # il martedì: report settimanale del 2026-12-09
ADESSO="2026-12-09 17:05" PROVA=1 GITHUB_TOKEN=... python3 ricorrenti.py   # il mercoledì: verbale esterno del 2026-12-09
python3 consegna.py                                                         # documenti da approvare
python3 leggibilita.py ../documentazione-interna/norme-di-progetto.pdf
python3 ../vista-web/genera.py --controlla
GITHUB_TOKEN=... python3 verifica.py NUMERO                                 # su una pull request
```
