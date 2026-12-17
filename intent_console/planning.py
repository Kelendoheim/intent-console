"""Step 1 — plan: decompose the intent into a mode, search queries, and a done-criterion.

The mode (Broder taxonomy: informational / navigational / transactional /
experiential) is inferred and shown, never a forced gate. Planning is best-effort:
on any failure it degrades to using the raw intent as a single query.
"""
from __future__ import annotations

import sys

from .model import chat, parse_json_object

PLAN_SYSTEM = (
    "You are the planning step of a private retrieval agent. The user declares one intent. "
    "Produce strict JSON with exactly three keys:\n"
    "1. \"mode\": classify the intent as one of \"informational\" (acquire knowledge), "
    "\"navigational\" (reach a specific site or place), \"transactional\" (do something: buy, book, "
    "download), or \"experiential\" (browse/explore for pleasure or serendipity).\n"
    "2. \"queries\": 2-4 short web search queries that would retrieve material serving this "
    "intent. Concrete keyword queries, varied angles, no question marks.\n"
    "3. \"done_when\": one sentence describing what would count as the intent being fulfilled.\n"
    "Output raw JSON only, no code fences, no commentary."
)

_VALID_MODES = ('informational', 'navigational', 'transactional', 'experiential')


def plan_intent(key: str, model: str, intent: str) -> dict:
    """Decompose the intent into a mode, search queries, and a done-criterion. Best-effort."""
    try:
        out = parse_json_object(chat(key, model, PLAN_SYSTEM, f'Intent: {intent}', max_tokens=400))
        queries = [str(q).strip() for q in out.get('queries', []) if str(q).strip()][:4]
        done_when = str(out.get('done_when', '')).strip()
        mode = str(out.get('mode', '')).lower().strip()
        if mode not in _VALID_MODES:
            mode = 'informational'
        if queries:
            return {'mode': mode, 'queries': queries,
                    'done_when': done_when or f'The intent is answered: {intent}'}
    except Exception as exc:
        print(f'intent: planning degraded ({exc}); using raw intent as query', file=sys.stderr)
    return {'mode': 'informational', 'queries': [intent],
            'done_when': f'The intent is answered: {intent}'}
