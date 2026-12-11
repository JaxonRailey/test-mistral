"""Classificazione delle email tramite Structured Outputs (server OpenAI-compatibile)."""

import json
import urllib.request

from config import Settings, settings as default_settings

# Lo schema deve restare allineato con app.js (stesso prompt e stessi campi).
EMAIL_SCHEMA = {
    "type": "object",
    "properties": {
        "categoria": {
            "type": "string",
            "enum": ["assistenza", "supporto", "tecnico", "amministrativo", "altro"],
        },
        "priorita": {"type": "string", "enum": ["alta", "media", "bassa"]},
        "riassunto": {"type": "string"},
        "richiede_risposta": {"type": "boolean"},
    },
    "required": ["categoria", "priorita", "riassunto", "richiede_risposta"],
    "additionalProperties": False,
}

SYSTEM_PROMPT = """Sei un assistente che cataloga le email aziendali.
Assegna una sola categoria:
- assistenza: richieste di informazioni, preventivi, ordini, dati del cliente, cortesia generale.
- supporto: segnalazioni di problemi di servizio o prodotto da parte di clienti, reclami, richieste di aiuto d'uso.
- tecnico: errori, bug, malfunzionamenti, accessi, configurazioni, infrastruttura, sviluppo.
- amministrativo: fatture, pagamenti, contratti, documenti fiscali, scadenze, HR, burocrazia.
- altro: tutto ciò che non rientra nelle categorie sopra.
Priorità: alta se c'è urgenza o blocco operativo, media se va gestita in tempi normali, bassa se è informativa.
Riassumi il contenuto in massimo 20 parole, in italiano.
Rispondi solo con il JSON richiesto."""


def classify_email(user_content: str, cfg: Settings = default_settings) -> dict:
    """Restituisce un dict con categoria, priorita, riassunto, richiede_risposta."""
    if not cfg.llm_model:
        raise ValueError("LLM_MODEL non impostato: specifica il modello nel file .env")
    body = {
        "model": cfg.llm_model,
        "temperature": 0,
        # Niente reasoning/thinking e nessun campo "tools" (niente web search)
        "chat_template_kwargs": {"enable_thinking": False},
        "reasoning_effort": "none",
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_content},
        ],
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "catalogazione_email", "strict": True, "schema": EMAIL_SCHEMA},
        },
    }

    headers = {"Content-Type": "application/json"}
    if cfg.llm_api_key:
        headers["Authorization"] = f"Bearer {cfg.llm_api_key}"

    req = urllib.request.Request(
        f"{cfg.llm_base_url}/chat/completions",
        data=json.dumps(body).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=cfg.llm_timeout_seconds) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    content = data["choices"][0]["message"]["content"]
    return json.loads(content)


def _headers(cfg: Settings) -> dict:
    headers = {"Content-Type": "application/json"}
    if cfg.llm_api_key:
        headers["Authorization"] = f"Bearer {cfg.llm_api_key}"
    return headers


def list_models(cfg: Settings = default_settings) -> list[str]:
    """Id dei modelli offerti dal server. Solleva un'eccezione se il server non risponde."""
    req = urllib.request.Request(f"{cfg.llm_base_url}/models", headers=_headers(cfg))
    with urllib.request.urlopen(req, timeout=10) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return [m.get("id", "") for m in data.get("data", [])]


def warm_up(cfg: Settings = default_settings) -> None:
    """Richiesta minima per far caricare il modello in memoria prima della prima email."""
    body = {
        "model": cfg.llm_model,
        "max_tokens": 1,
        "chat_template_kwargs": {"enable_thinking": False},
        "reasoning_effort": "none",
        "messages": [{"role": "user", "content": "ok"}],
    }
    req = urllib.request.Request(
        f"{cfg.llm_base_url}/chat/completions",
        data=json.dumps(body).encode("utf-8"),
        headers=_headers(cfg),
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=max(cfg.llm_timeout_seconds, 300)) as resp:
        resp.read()
