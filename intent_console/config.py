"""Configuration: paths, model endpoint, and retrieval limits.

Every value can be overridden via an environment variable, so the tool stays
configurable without code edits (charter: local-first and private). Values are
read once at import time.
"""
from __future__ import annotations

import os
from pathlib import Path

# --- paths -----------------------------------------------------------------
WORKSPACE = Path(os.environ.get('HAL_WORKSPACE') or Path.home() / 'hermes-workspace')
INTENT_DIR = WORKSPACE / 'intent'
BRIEFS_DIR = INTENT_DIR / 'briefs'

# --- language model (a loopback llama-server; OpenAI-compatible) -----------
BASE_URL = os.environ.get('INTENT_MODEL_URL', 'http://127.0.0.1:19435')
API_KEY_FILE = Path(os.environ.get('INTENT_API_KEY_FILE')
                    or Path.home() / '.hermes' / 'runtimes' / 'llamacpp' / '.api_key')
FALLBACK_MODEL = 'Qwen4-35B-A3B-Q4_K_M'
MODEL_TIMEOUT = 180

# --- retrieval limits ------------------------------------------------------
DEFAULT_MAX_SOURCES = int(os.environ.get('INTENT_MAX_SOURCES', '8'))
PER_QUERY_RESULTS = int(os.environ.get('INTENT_PER_QUERY', '4'))
MAX_PER_DOMAIN = 2                 # source hygiene: no single domain dominates
FETCH_TIMEOUT = 20
MAX_CONTENT_CHARS = 4500           # per-source excerpt budget for the prompt
USER_AGENT = 'Mozilla/5.0 (X11; Linux x86_64) intent-console/0.1 (private local use)'
