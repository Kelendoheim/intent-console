"""The pipeline: plan -> route -> retrieve -> (extract -> synthesize | handoff) -> brief.

This is the orchestration layer; each stage lives in its own module. It also owns
the refinement loop (thumbs-down -> "what did I miss?" -> re-run, up to
``max_rounds``) and the mode routing (charter §7.7 item 2): informational and
transactional intents are answered; navigational and experiential intents take
the graceful-handoff path — a light search, then a handoff brief with the
reason and what was already found. No extraction, no synthesis on that path:
a handoff is a served intent (charter §7), not a degraded one.

``max_sources`` is threaded through as a parameter — there is no module-level
mutable state.
"""
from __future__ import annotations

import sys
import time
from urllib.parse import urlparse

from . import config
from .brief import render_brief, save_brief
from .confirmation import confirm_interactively, get_clarification
from .extraction import fetch_and_extract
from .model import read_api_key, resolve_model
from .planning import HANDOFF_REASONS, plan_intent, route_for
from .retrieval import search_all
from .synthesis import synthesize


def _handoff_sources(found: list[dict], max_sources: int) -> list[dict]:
    """Candidates as display-ready sources: domain derived, nothing fetched."""
    out = []
    for res in found[:max_sources]:
        url = res.get('url', '')
        out.append({
            'title': res.get('title', ''),
            'url': url,
            'domain': (urlparse(url).netloc or '').removeprefix('www.'),
            'snippet': res.get('snippet', ''),
        })
    return out


def run(intent: str, max_sources: int, as_json: bool, confirm: bool = True,
        max_rounds: int = 3, mode_override: str | None = None) -> int:
    """Run the intent loop (with refinement) and return a process exit code."""
    key = read_api_key()
    model = resolve_model(key)

    for round_num in range(1, max_rounds + 1):
        t0 = time.time()
        print(f'intent> {intent}', file=sys.stderr)

        plan = plan_intent(key, model, intent, mode_override=mode_override)
        route = route_for(plan['mode'])
        print(f'intent: mode={plan["mode"]} route={route} queries={plan["queries"]}',
              file=sys.stderr)

        found = search_all(plan['queries'], max_sources)
        print(f'intent: {len(found)} candidate results', file=sys.stderr)

        handoff = None
        synth = None
        if route == 'handoff':
            # Graceful handoff (charter §7): point at the browser with context
            # and reason — the candidates ARE the handoff links.
            handoff = {'reason': HANDOFF_REASONS.get(plan['mode'], ''),
                       'found': len(found)}
            sources = _handoff_sources(found, max_sources)
            stats = {
                'elapsed_s': round(time.time() - t0, 1),
                'model': model,
                'candidates': len(found),
                'extracted': 0,
                'round': round_num,
            }
        else:
            sources: list[dict] = []
            for res in found:
                if len(sources) >= max_sources:
                    break
                extracted = fetch_and_extract(res)
                if extracted:
                    sources.append(extracted)
            print(f'intent: {len(sources)} sources extracted', file=sys.stderr)

            if sources:
                for attempt in (1, 2):
                    try:
                        synth = synthesize(key, model, intent, plan['done_when'], sources)
                        break
                    except Exception as exc:
                        print(f'intent: synthesis attempt {attempt}/2 failed ({exc})',
                              file=sys.stderr)
                        if attempt == 2:
                            print('intent: synthesis degraded; emitting raw source list',
                                  file=sys.stderr)

            stats = {
                'elapsed_s': round(time.time() - t0, 1),
                'model': model,
                'candidates': len(found),
                'extracted': len(sources),
                'round': round_num,
            }

        rendered = render_brief(intent, plan, sources, synth, stats, handoff=handoff)
        path = save_brief(intent, plan, sources, synth, stats, rendered,
                          route=route, handoff=handoff)
        print(f'intent: brief saved to {path}', file=sys.stderr)

        if as_json:
            print((config.BRIEFS_DIR / 'latest.json').read_text())
            return 0
        print(rendered)
        if not confirm:
            return 0

        action = confirm_interactively(config.BRIEFS_DIR / 'latest.json')
        if action != 'refined':
            return 0
        clarification = get_clarification()
        if not clarification:
            return 0
        intent = f'{intent} — clarification: {clarification}'
        print(f'intent: refining (round {round_num + 1}/{max_rounds})', file=sys.stderr)

    print('intent: refinement rounds exhausted; stopping here', file=sys.stderr)
    return 0
