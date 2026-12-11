// Catalogazione email con Ministral 8B tramite Structured Outputs
// Richiede un server OpenAI-compatibile (Ollama, LM Studio, vLLM, ecc.) raggiungibile dal baseURL.

const STORAGE_KEY = "email-catalog-config";

// Schema JSON: il modello è vincolato a restituire esattamente questa struttura
const EMAIL_SCHEMA = {
  type: "object",
  properties: {
    categoria: {
      type: "string",
      enum: ["assistenza", "supporto", "tecnico", "amministrativo", "altro"],
    },
    priorita: {
      type: "string",
      enum: ["alta", "media", "bassa"],
    },
    riassunto: {
      type: "string",
    },
    richiede_risposta: {
      type: "boolean",
    },
  },
  required: ["categoria", "priorita", "riassunto", "richiede_risposta"],
  additionalProperties: false,
};

const SYSTEM_PROMPT = `Sei un assistente che cataloga le email aziendali.
Assegna una sola categoria:
- assistenza: richieste di informazioni, preventivi, ordini, dati del cliente, cortesia generale.
- supporto: segnalazioni di problemi di servizio o prodotto da parte di clienti, reclami, richieste di aiuto d'uso.
- tecnico: errori, bug, malfunzionamenti, accessi, configurazioni, infrastruttura, sviluppo.
- amministrativo: fatture, pagamenti, contratti, documenti fiscali, scadenze, HR, burocrazia.
- altro: tutto ciò che non rientra nelle categorie sopra.
Priorità: alta se c'è urgenza o blocco operativo, media se va gestita in tempi normali, bassa se è informativa.
Riassumi il contenuto in massimo 20 parole, in italiano.
Rispondi solo con il JSON richiesto.`;

const SAMPLE_EMAILS = [
  {
    from: "cliente@example.it",
    subject: "Informazioni su un preventivo",
    body: "Buongiorno, vorrei ricevere un preventivo per 10 licenze del vostro software. Grazie.",
  },
  {
    from: "utente@example.it",
    subject: "Il login non funziona da stamattina",
    body: "Non riesco ad accedere al portale, mi dà errore 500 dopo la password. Ho una scadenza oggi, potete aiutarmi subito?",
  },
  {
    from: "contabilita@fornitore.it",
    subject: "Fattura n. 2231 scaduta",
    body: "Vi ricordiamo che la fattura 2231 risulta scaduta da 15 giorni. Vi chiediamo il pagamento entro la fine della settimana.",
  },
  {
    from: "marco@example.it",
    subject: "Come si esporta il report mensile?",
    body: "Ciao, non ricordo dove si trova l'opzione per esportare il report in PDF. Mi sai dire dove si trova?",
  },
];

// ---------- Stato ----------
let emails = [];
// per ogni email: { ...email, result?: {...}, error?: string, status: 'pending'|'ok'|'error'|'running' }

// ---------- Riferimenti DOM ----------
const $ = (id) => document.getElementById(id);
const els = {
  baseUrl: $("baseUrl"),
  model: $("model"),
  apiKey: $("apiKey"),
  btnTest: $("btnTest"),
  status: $("status"),
  from: $("from"),
  subject: $("subject"),
  body: $("body"),
  btnAdd: $("btnAdd"),
  btnSample: $("btnSample"),
  btnRun: $("btnRun"),
  btnCsv: $("btnCsv"),
  btnClear: $("btnClear"),
  rows: $("rows"),
  count: $("count"),
};

// ---------- Configurazione ----------
function loadConfig() {
  try {
    const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) || "{}");
    els.baseUrl.value = saved.baseUrl || "http://localhost:8080/v1";
    setModelOptions([saved.model || "ministral-8b"], saved.model || "ministral-8b");
    els.apiKey.value = saved.apiKey || "";
  } catch {
    els.baseUrl.value = "http://localhost:8080/v1";
    setModelOptions(["ministral-8b"], "ministral-8b");
  }
}

function saveConfig() {
  localStorage.setItem(
    STORAGE_KEY,
    JSON.stringify({
      baseUrl: els.baseUrl.value.trim(),
      model: els.model.value.trim(),
      apiKey: els.apiKey.value.trim(),
    })
  );
}

function getConfig() {
  return {
    baseUrl: els.baseUrl.value.trim().replace(/\/+$/, ""),
    model: els.model.value.trim(),
    apiKey: els.apiKey.value.trim(),
  };
}

// Riempie il menu a tendina dei modelli. Se "selected" è nella lista lo seleziona.
function setModelOptions(ids, selected) {
  const list = ids.length ? ids : [selected].filter(Boolean);
  els.model.innerHTML = "";
  list.forEach((id) => {
    const opt = document.createElement("option");
    opt.value = id;
    opt.textContent = id.split(/[\\/]/).pop() || id; // mostra solo il nome file se è un percorso
    opt.title = id;
    els.model.append(opt);
  });
  if (selected && list.includes(selected)) els.model.value = selected;
}

function setStatus(msg, isError = false) {
  els.status.textContent = msg;
  els.status.className = isError ? "err" : "";
}

function authHeaders(cfg) {
  const h = { "Content-Type": "application/json" };
  if (cfg.apiKey) h.Authorization = `Bearer ${cfg.apiKey}`;
  return h;
}

// ---------- Chiamate al modello ----------
async function testConnection() {
  const cfg = getConfig();
  if (!cfg.baseUrl) return setStatus("Inserisci il baseURL.", true);
  setStatus("Test in corso...");
  try {
    const res = await fetch(`${cfg.baseUrl}/models`, { headers: authHeaders(cfg) });
    if (!res.ok) throw new Error(`HTTP ${res.status}: ${await res.text()}`);
    const data = await res.json();
    const ids = (data.data || []).map((m) => m.id);
    const found = ids.includes(cfg.model);
    setModelOptions(ids, cfg.model);
    setStatus(
      `Connesso. Modelli disponibili: ${ids.join(", ") || "nessuno"}\n` +
        (found ? `Il modello "${cfg.model}" è presente.` : `ATTENZIONE: "${cfg.model}" non compare nella lista.`),
      !found
    );
  } catch (err) {
    setStatus(`Errore di connessione: ${err.message}`, true);
  }
}

async function classifyEmail(email, cfg) {
  const userContent = `Mittente: ${email.from}\nOggetto: ${email.subject}\n\n${email.body}`;

  const res = await fetch(`${cfg.baseUrl}/chat/completions`, {
    method: "POST",
    headers: authHeaders(cfg),
    body: JSON.stringify({
      model: cfg.model,
      temperature: 0,
      // Niente reasoning/thinking: disattivato per i template che lo supportano (es. Qwen3)
      chat_template_kwargs: { enable_thinking: false },
      reasoning_effort: "none",
      // Nessun campo "tools" nella richiesta: il modello non può usare web search o altri strumenti
      messages: [
        { role: "system", content: SYSTEM_PROMPT },
        { role: "user", content: userContent },
      ],
      // Structured Outputs: risposta vincolata allo schema
      response_format: {
        type: "json_schema",
        json_schema: {
          name: "catalogazione_email",
          schema: EMAIL_SCHEMA,
          strict: true,
        },
      },
    }),
  });

  if (!res.ok) throw new Error(`HTTP ${res.status}: ${await res.text()}`);

  const data = await res.json();
  const content = data?.choices?.[0]?.message?.content;
  if (!content) throw new Error("Risposta vuota dal modello.");

  return JSON.parse(content); // garantito valido dallo schema
}

// ---------- Lista e rendering ----------
function addEmail(email) {
  emails.push({ ...email, status: "pending", result: null, error: null });
  render();
}

function render() {
  els.count.textContent = emails.length;
  els.rows.innerHTML = "";

  emails.forEach((e, i) => {
    const tr = document.createElement("tr");

    // Mittente / oggetto
    const tdInfo = document.createElement("td");
    const strong = document.createElement("strong");
    strong.textContent = e.subject || "(senza oggetto)";
    const small = document.createElement("div");
    small.className = "muted";
    small.textContent = e.from || "(mittente sconosciuto)";
    tdInfo.append(strong, small);

    // Categoria
    const tdCat = document.createElement("td");
    if (e.result) {
      tdCat.append(badge(e.result.categoria, `cat-${e.result.categoria}`));
    } else {
      tdCat.textContent = statusLabel(e);
      tdCat.className = e.status === "error" ? "err-text" : "muted";
    }

    // Priorità
    const tdPrio = document.createElement("td");
    if (e.result) tdPrio.append(badge(e.result.priorita, `prio-${e.result.priorita}`));

    // Riassunto
    const tdSum = document.createElement("td");
    if (e.result) tdSum.textContent = e.result.riassunto;
    if (e.error) {
      tdSum.textContent = e.error;
      tdSum.className = "err-text";
    }

    // Risposta
    const tdAns = document.createElement("td");
    if (e.result) tdAns.textContent = e.result.richiede_risposta ? "Sì" : "No";

    // Azioni
    const tdAct = document.createElement("td");
    const del = document.createElement("button");
    del.textContent = "Rimuovi";
    del.className = "secondary";
    del.style.marginTop = "0";
    del.addEventListener("click", () => {
      emails.splice(i, 1);
      render();
    });
    tdAct.append(del);

    tr.append(tdInfo, tdCat, tdPrio, tdSum, tdAns, tdAct);
    els.rows.append(tr);
  });

  if (emails.length === 0) {
    const tr = document.createElement("tr");
    const td = document.createElement("td");
    td.colSpan = 6;
    td.className = "muted";
    td.textContent = "Nessuna email. Aggiungine una dal pannello a sinistra.";
    tr.append(td);
    els.rows.append(tr);
  }
}

function badge(text, cls) {
  const span = document.createElement("span");
  span.className = `badge ${cls}`;
  span.textContent = text;
  return span;
}

function statusLabel(e) {
  if (e.status === "running") return "in elaborazione...";
  if (e.status === "error") return "errore";
  return "da catalogare";
}

// ---------- Azioni ----------
async function runAll() {
  const cfg = getConfig();
  if (!cfg.baseUrl || !cfg.model) return setStatus("Compila baseURL e nome modello.", true);
  if (emails.length === 0) return setStatus("Nessuna email da catalogare.", true);

  saveConfig();
  els.btnRun.disabled = true;
  let ok = 0;
  let ko = 0;

  for (let i = 0; i < emails.length; i++) {
    const e = emails[i];
    if (e.status === "ok") continue; // già catalogata
    e.status = "running";
    e.error = null;
    render();
    setStatus(`Catalogazione ${i + 1}/${emails.length}...`);
    try {
      e.result = await classifyEmail(e, cfg);
      e.status = "ok";
      ok++;
    } catch (err) {
      e.status = "error";
      e.error = err.message;
      ko++;
    }
    render();
  }

  els.btnRun.disabled = false;
  setStatus(`Completato: ${ok} catalogate, ${ko} errori.`, ko > 0);
}

function exportCsv() {
  const done = emails.filter((e) => e.result);
  if (done.length === 0) return setStatus("Nessuna email catalogata da esportare.", true);

  const header = ["mittente", "oggetto", "categoria", "priorita", "riassunto", "richiede_risposta"];
  const esc = (v) => `"${String(v ?? "").replace(/"/g, '""')}"`;
  const lines = [header.join(",")];
  done.forEach((e) => {
    lines.push(
      [e.from, e.subject, e.result.categoria, e.result.priorita, e.result.riassunto, e.result.richiede_risposta]
        .map(esc)
        .join(",")
    );
  });

  const blob = new Blob(["﻿" + lines.join("\n")], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "email_catalogate.csv";
  a.click();
  URL.revokeObjectURL(url);
}

// ---------- Eventi ----------
els.btnTest.addEventListener("click", testConnection);

els.btnAdd.addEventListener("click", () => {
  const from = els.from.value.trim();
  const subject = els.subject.value.trim();
  const body = els.body.value.trim();
  if (!body && !subject) return setStatus("Inserisci almeno oggetto o testo.", true);
  addEmail({ from, subject, body });
  els.from.value = "";
  els.subject.value = "";
  els.body.value = "";
  setStatus("");
});

els.btnSample.addEventListener("click", () => {
  SAMPLE_EMAILS.forEach((e) => emails.push({ ...e, status: "pending", result: null, error: null }));
  render();
});

els.btnRun.addEventListener("click", runAll);
els.btnCsv.addEventListener("click", exportCsv);
els.btnClear.addEventListener("click", () => {
  emails = [];
  render();
  setStatus("");
});

["baseUrl", "model", "apiKey"].forEach((id) => {
  els[id].addEventListener("change", saveConfig);
});

// ---------- Avvio ----------
loadConfig();
render();
testConnection(); // carica subito la lista dei modelli dal server
