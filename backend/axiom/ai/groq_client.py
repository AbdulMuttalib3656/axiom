"""Optional Groq client. Never used for decisions; every output is validated by deterministic code before use."""
from __future__ import annotations
import json, re
import httpx
from .. import config
from ..errors import ApiError

SYSTEM = {}
def _prompts() -> dict:
    if not SYSTEM:
        text = (config.ROOT / "prompts" / "optional_groq_system.md").read_text(encoding="utf-8")
        for name, key in (("Policy draft", "draft"), ("Scenario candidates", "scenarios"), ("Finding explanation", "explain")):
            m = re.search(rf"## {name}\nSystem: (.*?)(?:\n\n## |\Z)", text, re.S)
            SYSTEM[key] = m.group(1).strip()
    return SYSTEM

def configured() -> bool:
    return config.groq_key() is not None

def chat(kind: str, user: str, max_tokens: int = 2000, json_mode: bool = False) -> str:
    key = config.groq_key()
    if not key:
        raise ApiError("provider_not_configured", "Groq is not configured. Set GROQ_API_KEY to use this feature.")
    body = {"model": config.GROQ_MODEL, "temperature": 0.2, "max_tokens": max_tokens,
            "messages": [{"role": "system", "content": _prompts()[kind]}, {"role": "user", "content": user}]}
    if json_mode: body["response_format"] = {"type": "json_object"}
    try:
        r = httpx.post("https://api.groq.com/openai/v1/chat/completions", json=body, headers={"Authorization": f"Bearer {key}"}, timeout=30)
    except httpx.HTTPError as e:
        raise ApiError("provider_error", f"Groq request failed ({type(e).__name__})")
    if r.status_code >= 400:
        raise ApiError("provider_error", f"Groq returned HTTP {r.status_code}")
    try:
        return r.json()["choices"][0]["message"]["content"]
    except (KeyError, IndexError, ValueError):
        raise ApiError("provider_error", "Groq returned an unexpected response")

def parse_json(text: str):
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    try: return json.loads(text)
    except ValueError: raise ApiError("provider_error", "Groq did not return valid JSON")
