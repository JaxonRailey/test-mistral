# Catalogazione email con modello locale

Comandi utili. Tutti vanno lanciati in PowerShell dalla cartella `python`:

```powershell
cd C:\Users\JaxonRailey\Desktop\test-mistral\python
```

Per le scelte tecniche e lo storico del progetto vedi [PROJECT.md](PROJECT.md).

## 1. Installazione

Serve Python 3.10 o successivo.

```powershell
python --version
```

Installa le librerie:

```powershell
python -m pip install -r requirements.txt
```

Controlla che siano installate:

```powershell
python -m pip show python-dotenv pymupdf4llm python-docx openpyxl
```

## 2. Configurazione (`.env`)

Se il file `.env` non c'è, crealo dall'esempio e poi compilalo:

```powershell
Copy-Item .env.example .env
```

```powershell
notepad .env
```

Valori principali:

| Variabile | Cosa contiene |
|---|---|
| `IMAP_HOST`, `IMAP_PORT` | Server della posta (Gmail: `imap.gmail.com`, `993`) |
| `IMAP_SECURITY` | `ssl` per la porta 993, `starttls` (o `tls`, come lo chiamano le app di posta) per la porta 143. Vuoto = scelto in base alla porta |
| `MAIL_USER`, `MAIL_PASSWORD` | Indirizzo e password (Gmail: password per le app) |
| `MAIL_FOLDER` | Cartella da leggere, di solito `INBOX` |
| `MAIL_LABEL` | Etichetta messa sulle email elaborate (default `Catalogata`) |
| `MAIL_ERROR_LABEL` | Etichetta per le email fallite dopo `MAX_ATTEMPTS` tentativi |
| `CATEGORY_LABELS` | `true` (default): ogni email riceve anche l'etichetta della sua categoria, ad esempio `assistenza` o `altro`. `false` per disattivarla |
| `CATEGORY_LABEL_PREFIX` | Prefisso facoltativo delle etichette di categoria. Con `Catalogata/` Gmail le mostra annidate sotto `Catalogata` |
| `PROCESS_SINCE` | Elabora solo le email arrivate da questa data (`AAAA-MM-GG`) |
| `LLM_BASE_URL` | Indirizzo del server del modello |
| `LLM_MODEL` | **Obbligatorio.** Id del modello, come lo restituisce il server (vedi sotto) |
| `BODY_MAX_CHARS` | Caratteri massimi del corpo dell'email inviati al modello (default 1500) |
| `ATTACHMENT_MAX_CHARS` | Caratteri massimi di testo degli allegati inviati al modello, in totale per email (default 4000) |

Il file `.env` contiene password: non va mai condiviso né messo su git.

## 3. Server del modello

Controlla che il server risponda e leggi l'id del modello caricato:

```powershell
(Invoke-RestMethod http://localhost:8080/v1/models).data.id
```

Copia il risultato in `LLM_MODEL` nel `.env`, tra apici singoli:

```
LLM_MODEL='C:\percorso\del\modello.gguf'
```

Ogni volta che cambi modello sul server, ripeti questo passaggio.

Controlla quale modello legge il programma:

```powershell
python -c "from config import settings; print(settings.llm_model)"
```

## 4. Test

Se nel terminale le lettere accentate escono rovinate, lancia prima:

```powershell
$env:PYTHONIOENCODING = "utf-8"
```

### Classificazione di un testo

```powershell
python -c "from classifier import classify_email; print(classify_email('Oggetto: Fattura errata. La fattura 123 ha un importo sbagliato, potete correggerla?'))"
```

Risponde dopo qualche secondo con categoria, priorità, riassunto e se serve una risposta.

### Conversione degli allegati

Il risultato viene salvato accanto al file originale. Con `-o cartella` si sceglie un'altra cartella. Al posto di un file si può indicare una cartella intera.

```powershell
python converters\pdf_to_md.py C:\percorso\allegato.pdf
```

```powershell
python converters\word_to_md.py C:\percorso\documento.docx
```

```powershell
python converters\excel_to_csv.py C:\percorso\foglio.xlsx
```

### Pagina di test

Apre la pagina per classificare un testo a mano dal browser:

```powershell
Start-Process ..\index.html
```

## 5. Esecuzione

Un solo controllo della casella, poi termina:

```powershell
python main.py --once
```

Ascolto continuo (controllo ogni `POLL_INTERVAL_SECONDS` secondi, fermare con `Ctrl+C`):

```powershell
python main.py
```

Le email elaborate ricevono l'etichetta `Catalogata` e restano non lette. Per rielaborare un'email basta togliere l'etichetta dalla casella.

### Cosa compare sulla console

All'avvio il programma mostra le impostazioni, controlla il server del modello e lo carica. Poi, per ogni email:

```
[11:07:02] Catalogazione email avviata
[11:07:02] Casella:   ufficio@esempio.it su imap.esempio.it:993 (ssl), cartella INBOX
[11:07:02] Modello:   Ministral-3-8B-Instruct-2512-Q4_K_M.gguf su http://localhost:8080/v1
[11:07:02] Controllo del server del modello...
[11:07:04] Modello in caricamento (la prima volta può richiedere qualche minuto)...
[11:07:21] Modello pronto (17.1 s)
[11:07:21] Controllo della casella INBOX...
[11:07:21] Email da catalogare: 1
[11:07:21] [1/1] "Il gestionale non si apre" da Mario Rossi <mario@cliente.it>
[11:07:21]   Classificazione in corso...
[11:07:35]   Catalogata in 14.4 s: tecnico, priorità alta, risposta sì
[11:07:35]   Riassunto: Errore 500 al gestionale da stamattina, blocco operativo urgente da risolvere.
[11:07:35] Etichette aggiunte: tecnico, Catalogata
[11:07:35] Prossimo controllo tra 60 s
```

Se il server del modello non risponde all'avvio, `main.py` riprova ogni `POLL_INTERVAL_SECONDS` secondi; `main.py --once` invece si ferma con un errore.

### Risultati

- `data\classificazioni.csv`: una riga per email (data, mittente, oggetto, allegati, categoria, priorità, riassunto, se serve risposta). Separatore `;`, si apre direttamente con Excel.
- `data\allegati\`: gli allegati salvati, una cartella per email.

Aprire il CSV:

```powershell
Start-Process data\classificazioni.csv
```

Allegati convertiti in testo: PDF, Word (`.docx`), Excel (`.xlsx`, `.xlsm`), `.txt`, `.csv`, `.md`. Gli altri formati vengono salvati ma non letti dal modello.

## 6. Esecuzione continua (sempre attivo)

`avvia.cmd` lancia `main.py` e, se si ferma per qualsiasi motivo, lo riavvia dopo 60 secondi. Tutto l'output finisce in `data\listener.log`.

Avvio a mano (si apre una finestra, chiuderla ferma tutto):

```powershell
Start-Process .\avvia.cmd
```

### Avvio automatico all'accesso a Windows

Registra un'attività pianificata che parte quando entri in Windows (da lanciare una volta sola, in PowerShell nella cartella `python`):

```powershell
$action = New-ScheduledTaskAction -Execute "$PWD\avvia.cmd" -WorkingDirectory "$PWD"; $trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME; $settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries; Register-ScheduledTask -TaskName "CatalogazioneEmail" -Action $action -Trigger $trigger -Settings $settings
```

Avviarla subito, senza aspettare il prossimo accesso:

```powershell
Start-ScheduledTask -TaskName "CatalogazioneEmail"
```

Controllarne lo stato:

```powershell
Get-ScheduledTask -TaskName "CatalogazioneEmail" | Select-Object TaskName, State
```

Fermarla:

```powershell
Stop-ScheduledTask -TaskName "CatalogazioneEmail"
```

Rimuoverla:

```powershell
Unregister-ScheduledTask -TaskName "CatalogazioneEmail" -Confirm:$false
```

### Log

Ultime righe, aggiornate in tempo reale (`Ctrl+C` per uscire):

```powershell
Get-Content data\listener.log -Tail 50 -Wait
```

### Da sapere

- Il PC deve restare acceso e non andare in sospensione (Impostazioni > Sistema > Alimentazione).
- Anche il server del modello deve essere avviato. Se è spento, il giro si interrompe e le email restano in attesa senza consumare tentativi: vengono elaborate quando il server torna attivo.
- Dopo ogni modifica al `.env` o al codice, ferma e riavvia l'attività.
