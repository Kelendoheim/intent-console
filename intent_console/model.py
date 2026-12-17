"""The language-model client: key resolution, model discovery, chat, JSON parsing.

This is the only module that talks to the model endpoint. Everything upstream
(planning, synthesis) goes through :func:`chat`, which keeps the charter's
prompt-injection hardening and the local-first endpoint in one place.
"""
from __future__ import annotations

import json
import os
import re

import requests

from . import config


def read_api_key() -> str:
    """Resolve the model API key: env var first, then the local key file."""
    env_key = os.environ.get('INTENT_API_KEY')
    if env_key:
        return env_key.strip()
    return config.API_KEY_FILE.read_text().strip()


def resolve_model(key: str) -> str:
    """Ask the endpoint which model is loaded; fall back to a known default."""
    try:
        r = requests.get(f'{config.BASE_URL}/v1/models',
                         headers={'Authorization': f'Bearer {key}'}, timeout=8)
        if r.status_code == 200:
            models = (r.json() or {}).get('models') or []
            if models and isinstance(models[0], dict) and models[0].get('name'):
                return str(models[0]['name'])
    except Exception:
        pass
    return config.FALLBACK_MODEL


def chat(key: str, model: str, system: str, user: str, max_tokens: int = 2000,
         temperature: float = 0.2) -> str:
    """One non-streaming chat completion; returns the assistant message text."""
    response = requests.post(
        f'{config.BASE_URL}/v1/chat/completions',
        headers={'Authorization': f'Bearer {key}', 'Content-Type': 'application/json'},
        json={
            'model': model,
            'messages': [
                {'role': 'system', 'content': system},
                {'role': 'user', 'content': user},
            ],
            'temperature': temperature,
            'max_tokens': max_tokens,
            'stream': False,
        },
        timeout=config.MODEL_TIMEOUT,
    )
    response.raise_for_status()
    return ((response.json() or {}).get('choices') or [{}])[0].get('message', {}).get('content', '')


def parse_json_object(text: str) -> dict:
    """Extract a JSON object from model output, tolerating code fences and prose.

    Raises ValueError when no JSON object is present (callers degrade honestly).
    """
    text = (text or '').strip()
    fenced = re.search(r'```(?:json)?\s*(\{.*\})\s*```', text, re.DOTALL)
    if fenced:
        text = fenced.group(1)
    start, end = text.find('{'), text.rfind('}')
    if start == -1 or end <= start:
        raise ValueError('no JSON object in model output')
    data = json.loads(text[start:end + 1])
    if not isinstance(data, dict):
        raise ValueError('model output is not a JSON object')
    return data
