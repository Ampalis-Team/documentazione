# Automazioni del repository documentazione

Script e dati delle automazioni descritte nelle Norme di Progetto (paragrafo sulle automazioni). I workflow sono in `.github/workflows/`, gli script qui. Gli script usano solo la libreria standard di Python 3.12, più `pypdf` dove leggono i PDF.

| Workflow | Script | Quando | Controllo obbligatorio |
|---|---|---|---|
| `vista-web.yml` | `vista-web/genera.py` | pull request e `main` | sì: *Genera la vista web* |
| `verifica.yml` | `verifica.py`, poi `riesegui.py` | pull request e revisioni | sì: *Verifica della pull request* |
| `commit.yml` | `commit.py`, poi `riesegui.py` | pull request | sì: *Messaggi dei commit* |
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

- Campi (*Settings* della Project Board), con i nomi in italiano (Norme di Progetto, paragrafo sulla lingua): `Status` con le opzioni Sprint Backlog, Attivo, In corso, In revisione, Completato, Scartato; `Iterazione` di due settimane, con un'iterazione per sprint (*Primo sprint* dal 2026-11-04, *Secondo sprint* dal 2026-11-16 e così via); due campi *Number* da creare: `Ore effettive` e `Ore di verifica` (le ore previste non sono un campo: il consuntivo le legge da `ruoli.toml`, chiave `previste`); un campo *Multi select* da creare: `Verificatori`, con un'opzione per ogni componente scritta come in `ruoli.toml` (Nome Cognome), da compilare con tutti i verificatori della issue; un campo *Single select* da creare: `Ruolo (se diverso)`, con le opzioni Responsabile, Amministratore, Analista, Progettista, Programmatore e Verificatore, da compilare solo quando l'assegnatario svolge la issue in un ruolo diverso dal suo nello sprint (le ore di verifica contano sempre come Verificatore). Il consuntivo divide le ore di verifica in parti uguali tra i verificatori selezionati. Se `Verificatori` è vuoto, le ore di verifica vanno a chi ha approvato la pull request che ha chiuso la issue; se la issue l'ha chiusa un commit (con `Closes #N` nel messaggio), a chi ha approvato la pull request unita che contiene quel commit o, se non c'è, quella unita che cita la issue, e il riepilogo lo segnala tra le note. Ore di verifica senza nessun verificatore sono un dato mancante: il consuntivo non le conta e le segnala. Se per eccezione una issue ha più assegnatari, le `Ore effettive` scritte contano per ciascuno, e il riepilogo del consuntivo lo segnala tra le note. I quattro campi sono campi delle issue dell'organizzazione (*issue fields*) mostrati nella Project Board: il consuntivo li legge con l'API REST dei progetti, perché quella GraphQL non li restituisce tra i valori degli elementi. Gli script cercano questi nomi esatti: se cambiano, vanno cambiati anche in `project_board.py` e `consuntivo.py`.
- Automazioni comprese (*Workflows* della Project Board): *Auto-add to project* dal repository `documentazione`, filtro `is:issue,pr is:open` (con il piano Free se ne attiva una sola); *Item added to project*: Status Attivo; *Item closed* e *Pull request merged*: Status Completato. Una issue chiusa come non pianificata (*Close as not planned*) la sposta in Scartato `project_board.py`.

### 3. Foglio delle ore di orologio

Dallo Sprint 2 il foglio Google Sheets serve solo alle ore di orologio che un'automazione non può ricavare (verbali, formazione e altro): una riga per componente e per sprint, nella scheda *Ore*, con le colonne `Sprint` (2, S2 o Sprint 2), `Componente`, `Verbali`, `Formazione`, `Altro` e `Note`. L'automazione trova le colonne dal nome e ignora `Note`, quindi i nomi non si cambiano. Le righe dello Sprint 1, con ore produttive e costi, sono nella scheda *Archivio Sprint 1*, che non si pubblica. Per farlo leggere al consuntivo:
1. nel foglio, *File → Condividi → Pubblica sul web*;
2. scegliere la scheda *Ore* (non *Intero documento* né l'archivio) e il formato *Valori separati da virgola (.csv)*, poi *Pubblica*;
3. copiare l'indirizzo e salvarlo in *documentazione → Settings → Secrets and variables → Actions → Variables* come `FOGLIO_ORE_CSV`.

La pubblicazione si aggiorna da sola quando cambia il foglio. Chi ha l'indirizzo può leggere la scheda, non modificarla. Le ore di riunione non si scrivono nel foglio: il consuntivo le prende dai verbali, contando solo i componenti nella lista dei partecipanti; chi è presente solo in parte si scrive nel verbale con l'orario tra parentesi, per esempio `Nome Cognome (dalle 17:00)`. La stesura dei verbali invece si scrive nel foglio, colonna `Verbali`: non è produttiva, quindi nelle issue della stesura (titolo che comincia con `Scrivere verbale`) il consuntivo non legge le Ore effettive. La verifica dei verbali è invece produttiva: il verificatore scrive le sue Ore di verifica nella issue del verbale, come per gli altri prodotti. Approvazione e firma dei verbali esterni sono lavoro del Responsabile, con le Ore effettive nella loro issue. L'indirizzo da salvare è quello del CSV (`.../pub?...&output=csv`), non quello della pagina web (`pubhtml`).

Il consuntivo non parte da solo: si avvia a mano (*Actions → Consuntivo delle ore → Run workflow*) a sprint concluso, di norma il lunedì di inizio del nuovo sprint, quando il foglio è compilato, i campi delle ore delle issue sono compilati e tutte le issue dello sprint sono chiuse, tranne l'aggiornamento del Piano di Progetto. Se nella milestone dello sprint restano altre issue aperte, l'esecuzione non calcola nulla: le elenca nel riepilogo e termina con un errore. Senza il numero dello sprint, vale l'ultimo sprint finito (compreso quello che finisce il giorno stesso). Il consuntivo non comprende l'aggiornamento del Piano di Progetto, la cui issue si chiude dopo la riunione: dopo l'unione l'Amministratore riesegue la stessa run con *Re-run all jobs*. Una riesecuzione usa il codice del giorno della prima esecuzione: per questo una run avviata prima di questa versione di `consuntivo.py`, che sceglieva lo sprint di ieri, non va rieseguita nei giorni seguenti, perché calcolerebbe lo sprint nuovo.

### 4. Etichette e tipi

- Creare l'etichetta `infrastructure` (*Issues → Labels*), con la descrizione della tabella delle etichette delle Norme di Progetto.
- Creare l'etichetta `automatic`, con la descrizione *Issue creata da un'automazione del repository*: `ricorrenti.py` la mette su ogni issue che crea, `consuntivo.py` sulle issue di avviso.
- Nell'organizzazione (*Settings → Issue types*) devono esistere Task, Feature e Bug.

### 5. Ruleset *Protezione di main*

Quando i nuovi workflow sono su `main`, in *Settings → Rules → Rulesets*: in *Require status checks to pass* aggiungere *Verifica della pull request* e *Messaggi dei commit* accanto a *Genera la vista web*. Il resto non cambia: una approvazione, bypass solo per il Responsabile (diari di bordo, report settimanali e firme dei verbali esterni), *Block force pushes*, *Restrict deletions*, solo *merge commit*.

### 6. Repository

Lasciare disattivata *Automatically delete head branches*.

## Verifica della pull request

`verifica.py` controlla, su ogni pull request e a ogni revisione:
- che l'autore della pull request sia l'autore della riga nuova del registro e che approvino tutti i verificatori scritti nella riga e nessun altro;
- che un verbale abbia almeno la versione 1.0.0, cioè l'approvazione per il rilascio del Responsabile;
- che dopo ogni approvazione sia arrivato al più il commit di approvazione per il rilascio del Responsabile in carica (messaggio `Approvato per il rilascio ...`, autore il Responsabile dello sprint del giorno del commit, letto da `ruoli.toml`): ogni altro commit, comprese le unioni di `main` nel ramo, richiede una nuova approvazione. Il ruleset non annulla le approvazioni con i nuovi commit (*Dismiss stale pull request approvals* spento), perché annullerebbe quella del verificatore al commit del Responsabile: questo controllo ne prende il posto. Vale anche per le pull request senza registro, come quelle delle automazioni;
- che ogni file aggiunto o modificato stia nella cartella del suo tipo (Norme di Progetto, tabella delle cartelle dei documenti): i PDF solo in `documentazione-esterna/`, `documentazione-interna/` e `template/`; verbali, diari di bordo e report settimanali nelle loro sottocartelle; i documenti senza data nella cartella dell'elenco `CARTELLE_DOCUMENTI`; i modelli direttamente in `template/`, con il nome `template-<documento>.pdf`; nelle cartelle dei documenti solo PDF. Un documento nuovo senza data entra prima nella tabella delle Norme di Progetto e poi in `CARTELLE_DOCUMENTI`, con una pull request di tipo `chore`.

## Controlli rossi risolti

Un controllo rosso non deve restare rosso dopo che la causa è stata risolta, altrimenti la pull request risulta *unstable* e si rischia di unirla con il bypass. Se la causa si risolve con un nuovo commit, i controlli ripartono da soli sul nuovo commit. Se invece si risolve sullo stesso commit (l'approvazione del verificatore per *Verifica della pull request*, il titolo o la descrizione corretti per *Messaggi dei commit*), il controllo riparte e diventa verde, ma resta visibile anche il rosso di prima. Per questo `verifica.yml` e `commit.yml`, quando il controllo è verde, finiscono con `riesegui.py`, che riesegue (*rerun-failed-jobs*) le esecuzioni rosse dello stesso workflow sullo stesso commit della stessa pull request; serve il permesso `actions: write`. `verifica.yml` non ha più un gruppo di concorrenza: la riesecuzione vi entrerebbe e annullerebbe l'esecuzione in corso.

Gli altri workflow non ne hanno bisogno: *Genera la vista web* dipende solo dai file del commit e da `main` e si risolve sempre con un nuovo commit; *Leggibilità e ortografia* non è obbligatorio e diventa rosso solo per un guasto; quelli a orario o a mano non sono legati alle pull request. Il Responsabile unisce solo dopo che i controlli sono ripartiti dopo l'ultima approvazione e, per *Genera la vista web*, controlla che nel frattempo non sia stata unita un'altra pull request sullo stesso documento.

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
