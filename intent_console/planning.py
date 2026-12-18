"""Step 1 — plan: decompose the intent into a mode, search queries, and a done-criterion.

The mode (Broder taxonomy: informational / navigational / transactional /
experiential) is inferred and shown, never a forced gate. Planning is best-effort:
on any failure it degrades to using the raw intent as a single query.

The mode also drives routing (charter §7.7 item 2, approved 2026-12-17):
informational/transactional intents are answered by the console; navigational/
experiential intents are handed off to a real browser — graceful, limited, and
logged (charter §7). Routing is a deterministic Broder rule, never a model
judgment, so the same intent always routes the same way.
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

VALID_MODES = ('informational', 'navigational', 'transactional', 'experiential')

# The Broder routing rule (charter §7.7 item 2): which modes the console answers
# itself vs. hands off to a browser. Transactional stays 'answer' in v0 — gated
# write actions arrive in v1 behind an explicit human gate (charter §8).
MODE_ROUTES = {
    'informational': 'answer',
    'transactional': 'answer',
    'navigational': 'handoff',
    'experiential': 'handoff',
}

# Charter §7: a handoff is graceful — it carries the context and the reason,
# not just a URL. These are the reasons, one per handoff mode.
HANDOFF_REASONS = {
    'navigational': (
        'Navigational intent — you are reaching for a specific site or place. '
        'That is browsing territory: the console points you directly at it '
        'instead of summarizing around it.'
    ),
    'experiential': (
        'Experiential intent — exploration and serendipity belong in a real '
        'browser. These are entry points, not answers; the console stays out '
        'of the way.'
    ),
}


def route_for(mode: str) -> str:
    """Deterministic Broder routing: 'answer' or 'handoff'. Unknown → 'answer'."""
    return MODE_ROUTES.get(mode, 'answer')


def plan_intent(key: str, model: str, intent: str, mode_override: str | None = None) -> dict:
    """Decompose the intent into a mode, search queries, and a done-criterion. Best-effort.

    ``mode_override`` (the CLI ``--mode`` flag) replaces the inferred mode when
    valid — the mode is shown and overridable, never a forced gate.
    """
    override = mode_override if mode_override in VALID_MODES else None
    try:
        out = parse_json_object(chat(key, model, PLAN_SYSTEM, f'Intent: {intent}', max_tokens=400))
        queries = [str(q).strip() for q in out.get('queries', []) if str(q).strip()][:4]
        done_when = str(out.get('done_when', '')).strip()
        mode = str(out.get('mode', '')).lower().strip()
        if mode not in VALID_MODES:
            mode = 'informational'
        if override:
            mode = override
        if queries:
            return {'mode': mode, 'queries': queries,
                    'done_when': done_when or f'The intent is answered: {intent}'}
    except Exception as exc:
        print(f'intent: planning degraded ({exc}); using raw intent as query', file=sys.stderr)
    return {'mode': override or 'informational', 'queries': [intent],
            'done_when': f'The intent is answered: {intent}'}
