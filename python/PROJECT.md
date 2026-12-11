# Catalogazione email con modello locale

Storico del progetto. Aggiornare ad ogni modifica significativa: obiettivo, decisioni, stato, storico.

## Obiettivo

Catalogare automaticamente le email in arrivo in categorie (`assistenza`, `supporto`, `tecnico`, `amministrativo`, `altro`), con priorità, riassunto e indicazione se serve risposta. Il modello gira in locale. L'output è vincolato da uno schema JSON (Structured Outputs).

Il flusso completo:
1. Ascolto della casella IMAP a intervalli.
2. Salvataggio degli allegati e conversione (PDF e Word in Markdown, Excel in CSV).
3. Classificazione dell'email con il modello.
4. Scrittura del risultato in un CSV.

## Scelte tecniche

| Tema | Scelta | Motivo |
|---|---|---|
| Modello | Ministral 3 8B Instruct (2512, Q4_K_M) in locale | Richiesta dell'utente. Il modello si sceglie solo da `LLM_MODEL` nel file `.env` (id come in `/v1/models`), senza valori di riserva nel codice |
| Server | Server OpenAI-compatibile su `http://localhost:8080/v1` (llama.cpp) | Il server esiste già e risponde a `/v1/models` e `/v1/chat/completions` |
| Output strutturato | `response_format` con `json_schema`, `strict: true` | Garantisce un JSON valido senza parsing fragile |
| Reasoning | Disattivato: `enable_thinking: false`, `reasoning_effort: "none"` | Richiesta dell'utente: niente ragionamento, più rapidità |
| Tool / web search | Nessun campo `tools` nella richiesta | Richiesta dell'utente: il modello non cerca sul web |
| Temperatura | 0 | Classificazione deterministica |
| Conversione allegati | `pymupdf4llm` per PDF, `python-docx` per Word, `openpyxl` per Excel | Librerie leggere, senza servizi esterni |
| Orchestrazione | Solo Python | Un solo linguaggio e nessuna dipendenza da n8n. n8n è stato valutato e non scelto |
| Ascolto posta | Polling IMAP ogni 60 s (configurabile con `POLL_INTERVAL_SECONDS`) |
| Stato delle email | Nessun database. Lo stato è un'etichetta nella casella: `MAIL_LABEL` (default `Catalogata`) dopo l'elaborazione riuscita, `MAIL_ERROR_LABEL` (default `Catalogata-Errore`) dopo `MAX_ATTEMPTS` fallimenti. Si cercano solo le email senza nessuna delle due | Richiesta dell'utente: niente SQLite, le email elaborate si riconoscono dall'etichetta |
| Meccanismo dell'etichetta | Gmail: etichetta vera (`X-GM-LABELS`). Altri server: keyword IMAP, se `PERMANENTFLAGS` contiene `\*`. Altrimenti errore esplicito | Il provider non è ancora deciso: la scelta avviene a runtime |
| Etichetta di categoria | Oltre a `Catalogata`, ogni email riceve l'etichetta della categoria (`assistenza`, `supporto`, `tecnico`, `amministrativo`, `altro`), con prefisso facoltativo `CATEGORY_LABEL_PREFIX`. Disattivabile con `CATEGORY_LABELS=false` | Richiesta dell'utente: vedere la categoria direttamente nella casella |
| Flag sulla casella | Non si usa `\Seen` e non si spostano le email. La lettura avviene con `BODY.PEEK[]`. L'unica modifica è l'etichetta | Richiesta dell'utente: le email non devono risultare lette |
| Finestra di lettura | `PROCESS_SINCE` (data): si leggono solo le email arrivate da quel giorno | Senza database, il primo avvio elaborerebbe tutta la casella |
| Coda | Un solo worker, elaborazione sequenziale. L'etichetta si aggiunge solo dopo l'elaborazione riuscita (almeno una volta: un'interruzione tra CSV ed etichetta può duplicare una riga) | Il server locale regge una richiesta alla volta. Nulla si perde |
| Tentativi | Massimo `MAX_ATTEMPTS` (default 3) per email, contati in memoria. Dopo, etichetta di errore | Un errore temporaneo del modello non fa perdere l'email, e un'email difettosa non viene ritentata all'infinito |
| Credenziali | File `.env` escluso da git (`.gitignore`) | Nessuna password nel codice |
| Contesto del modello | Corpo troncato a `BODY_MAX_CHARS` (default 1500), allegati a `ATTACHMENT_MAX_CHARS` in totale per email (default 4000) | Il server ha un contesto di 2048 token. Misurato: 7000 caratteri di input occupano circa 1920 token con il prompt di sistema |
| Output | `data/classificazioni.csv` (separatore `;`, UTF-8 con BOM per Excel), allegati in `data/allegati/<uid>_<oggetto>/` | Si apre direttamente con Excel |
| Server del modello spento | Il giro si interrompe senza contare tentativi | Un'interruzione del server non deve far finire le email in errore |

## Vincoli noti

- **Hotmail/Outlook.com**: Microsoft non accetta più il login IMAP con password. Serve OAuth2 con un'app registrata in Microsoft Entra. Da decidere con l'utente.
- **Gmail**: alternativa semplice, con una password per le app generata da Google.
- **PDF scansionati**: serve OCR (ad esempio RapidOCR). Non ancora installato.
- **Formati vecchi**: `.doc` e `.xls` non supportati, vanno convertiti in `.docx` e `.xlsx`.

## Stato attuale

- [x] Pagina HTML di test (`../index.html`, `../app.js`): classificazione manuale, selezione del modello da `/v1/models`.
- [x] Convertitori: `converters/pdf_to_md.py`, `converters/word_to_md.py`, `converters/excel_to_csv.py`. Testati su file di esempio.
- [x] Scaffolding Python: `config.py`, `classifier.py`, `main.py`, `requirements.txt`, `.env.example`, `.gitignore`.
- [x] `classifier.py`: chiamata al modello con schema e parametri di disattivazione del reasoning. Da verificare in esecuzione.
- [x] `pipeline.py`: salvataggio allegati, conversione, troncamento, classificazione, scrittura CSV. Testato su un'email di prova con allegati Word ed Excel.
- [x] `mail_listener.py`: connessione IMAP (login con password), ricerca delle email senza etichetta, lettura con `BODY.PEEK[]`, etichetta dopo l'elaborazione. Testato con un server IMAP finto, non ancora su una casella reale.
- [x] Modalità `--once` in `main.py`.
- [ ] Autenticazione della casella (password app o OAuth2).
- [x] Ministral 8B caricato sul server e impostato in `.env`. Testato su 3 email di esempio: categorie corrette, circa 11-17 secondi per email.
- [ ] OCR per PDF scansionati (opzionale).

## Da decidere

- Provider della casella: Gmail, Outlook/Hotmail o altro.
- Dove salvare i risultati: CSV locale (default), Google Sheets, database.

## Storico

### 2026-12-11

- Obiettivo definito: catalogazione email con modello locale e Structured Outputs.
- Creata la pagina HTML di test con JS separato. Il modello è selezionabile da `/v1/models`.
- Il server su `localhost:8080` risponde con Qwen3.5 9B. Ministral 8B non è ancora caricato.
- Disattivati reasoning e tool nelle richieste. Test: JSON valido allo schema in circa 8,5 secondi.
- Creati e testati i convertitori PDF, Word ed Excel.
- Valutato n8n: scelto Python da solo per orchestrare il flusso.
- Creata la cartella `python/` con lo scaffolding. I convertitori sono stati spostati in `python/converters/`.
- Intervallo di polling portato da 5 minuti a 60 secondi (default in `config.py` e `.env.example`).
- Definito il modello di stato: nessuna perdita, casella non modificata, coda persistente in SQLite con tentativi limitati. Creato `store.py` e testato.
- Rimosso SQLite (`store.py`). Lo stato delle email è ora un'etichetta nella casella (`Catalogata` / `Catalogata-Errore`), le email restano non lette. Implementato il listener e la modalità `--once`.
- `LLM_MODEL` reso obbligatorio e letto solo da `.env`. Creato `.env`.
- Passati a Ministral 3 8B Instruct sul server locale. Test di classificazione riuscito.
- Aggiunto il supporto alla porta 143 con STARTTLS (`IMAP_SECURITY`). La password non viene mai inviata in chiaro.
- Implementata `process_email`: allegati salvati e convertiti, classificazione, riga in `data/classificazioni.csv`. Se il server del modello è spento le email restano in attesa senza consumare tentativi. Aggiunto `BODY_MAX_CHARS`.
- Aggiunti messaggi di stato sulla console (`console.py`): impostazioni all'avvio, controllo e caricamento del modello, controllo della casella, avanzamento e risultato per ogni email. `Ctrl+C` chiude senza errori.
- Aggiunta l'etichetta della categoria su ogni email catalogata (`CATEGORY_LABELS`, `CATEGORY_LABEL_PREFIX`).
