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
| Modello | Ministral 8B in locale (target). Al momento risponde Qwen3.5 9B | Richiesta dell'utente. Il server di test è già pronto e il modello si cambia da `LLM_MODEL` |
| Server | Server OpenAI-compatibile su `http://localhost:8080/v1` (llama.cpp) | Il server esiste già e risponde a `/v1/models` e `/v1/chat/completions` |
| Output strutturato | `response_format` con `json_schema`, `strict: true` | Garantisce un JSON valido senza parsing fragile |
| Reasoning | Disattivato: `enable_thinking: false`, `reasoning_effort: "none"` | Richiesta dell'utente: niente ragionamento, più rapidità |
| Tool / web search | Nessun campo `tools` nella richiesta | Richiesta dell'utente: il modello non cerca sul web |
| Temperatura | 0 | Classificazione deterministica |
| Conversione allegati | `pymupdf4llm` per PDF, `python-docx` per Word, `openpyxl` per Excel | Librerie leggere, senza servizi esterni |
| Orchestrazione | Solo Python | Un solo linguaggio e nessuna dipendenza da n8n. n8n è stato valutato e non scelto |
| Ascolto posta | Polling IMAP ogni 60 s (configurabile con `POLL_INTERVAL_SECONDS`) |
| Stato delle email | Database SQLite locale (`data/state.sqlite3`): ogni email è `pending`, `done` o `error` | Nulla deve perdersi: lo stato sopravvive ai riavvii e non dipende dalla casella |
| Flag sulla casella | Non si usa `\Seen` e non si spostano le email. La lettura avviene con `BODY.PEEK` | Richiesta dell'utente: le email non devono risultare lette |
| Coda | Un solo worker, elaborazione sequenziale, chiave univoca per Message-ID (o `cartella:uidvalidity:uid` se manca) | Il server locale regge una richiesta alla volta. La chiave evita i duplicati |
| Tentativi | Massimo 3 per email. Dopo, lo stato diventa `error` con l'ultimo errore | Un errore temporaneo del modello non fa perdere l'email | Più semplice e robusto di IDLE per la posta in arrivo |
| Credenziali | File `.env` escluso da git (`.gitignore`) | Nessuna password nel codice |
| Contesto del modello | Testo degli allegati troncato a `ATTACHMENT_MAX_CHARS` (default 4000) | Il server attuale ha un contesto di 2048 token |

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
- [x] `store.py`: stato SQLite (`pending`/`done`/`error`), tentativi, meta per l'ultimo UID. Testato su database temporaneo.
- [ ] `pipeline.py`: salvataggio allegati, conversione, troncamento, classificazione, scrittura CSV. Da implementare.
- [ ] `mail_listener.py`: connessione IMAP e lettura email non lette. Da implementare. Dipende dal provider.
- [ ] Modalità `--once` in `main.py`.
- [ ] Autenticazione della casella (password app o OAuth2).
- [ ] Ministral 8B caricato sul server (ora risponde Qwen3.5 9B).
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
- Da fare sul listener: il polling deve leggere solo le email con UID maggiore dell'ultimo registrato (meta `last_uid:<cartella>:<uidvalidity>`), senza usare `UNSEEN`, perché le email non vengono marcate come lette.
