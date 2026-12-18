"""Step 5 — render + save: the human-readable brief and the typed latest.json.

``render_brief`` produces the terminal brief (INTENT / MODE / DONE WHEN / body /
SUMMARY / SOURCES / terminal DONE marker). ``save_brief`` writes it to a dated
``.txt`` and to the machine-readable ``briefs/latest.json`` that the web UI reads.

Handoff runs (route: handoff, charter §7) render a HANDOFF block instead of a
synthesized body: the reason plus what was already found, as browser links. A
handoff is a served intent, not a failure — it terminates 'answered', never
'degraded' (charter §2 + §7).
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

from . import config


def render_brief(intent: str, plan: dict, sources: list[dict], synth: dict | None,
                 stats: dict, handoff: dict | None = None) -> str:
    """Render the human-readable brief text."""
    now = datetime.now().astimezone()
    mode = plan.get('mode', 'informational')
    lines = [
        f'INTENT     {intent}',
        f'MODE       {mode}' + ('  ·  route: handoff' if handoff else ''),
        f'DONE WHEN  {plan["done_when"]}',
        '',
    ]
    if handoff:
        lines += [
            f'HANDOFF    {handoff["reason"]}',
            '',
            f'what was already found ({handoff["found"]} candidates) — open in your browser:',
            '',
        ]
    elif synth and synth.get('brief'):
        lines += [synth['brief'], '']
    else:
        lines += [
            'DEGRADED BRIEF — the synthesis model step failed, so this run returns raw sources only.',
            'Nothing below has been verified or synthesized; treat it as a reading list, not an answer.',
            '',
        ]

    if not handoff and synth and synth.get('summary'):
        lines += [f'SUMMARY (confirm or correct)  {synth["summary"]}', '']

    if not handoff:
        lines.append('SOURCES')
    for i, src in enumerate(sources, 1):
        note = (synth or {}).get('source_notes', {}).get(str(i), '') if synth else ''
        lines.append(f'[{i}] {src["title"]}')
        lines.append(f'    {src["domain"]} — {src["url"]}')
        if note:
            lines.append(f'    why: {note}')
    lines.append('')

    status = 'answered' if handoff else (synth or {}).get('status', 'degraded')
    mark = {'answered': '✓ DONE', 'partial': '~ DONE (partial)',
            'refused': '✕ DONE (refused)'}.get(status, '! DONE (degraded)')
    noun = 'links' if handoff else 'sources'
    lines.append(
        f'{mark} — {now.strftime("%Y-%m-%d %H:%M %Z")} — '
        f'{len(sources)} {noun}, {len(plan["queries"])} queries, {stats["elapsed_s"]:.1f}s'
    )
    return '\n'.join(lines) + '\n'


def slugify(text: str, limit: int = 48) -> str:
    slug = re.sub(r'[^a-z0-9]+', '-', text.lower()).strip('-')
    return slug[:limit].rstrip('-') or 'intent'


def save_brief(intent: str, plan: dict, sources: list[dict], synth: dict | None,
               stats: dict, rendered: str, route: str = 'answer',
               handoff: dict | None = None) -> Path:
    """Write the dated .txt brief and the typed latest.json; returns the .txt path."""
    config.BRIEFS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime('%Y%m%d-%H%M%S')
    path = config.BRIEFS_DIR / f'intent-{stamp}-{slugify(intent)}.txt'
    path.write_text(rendered)

    latest = {
        'generated_at': datetime.now().astimezone().isoformat(),
        'intent': intent,
        'mode': plan.get('mode', 'informational'),
        'route': route,
        'handoff': handoff,
        'queries': plan['queries'],
        'done_when': plan['done_when'],
        'status': 'answered' if handoff else (synth or {}).get('status', 'degraded'),
        'brief': (synth or {}).get('brief', ''),
        'summary': handoff['reason'] if handoff else (synth or {}).get('summary', ''),
        'sources': [
            {'n': i, 'title': s['title'], 'url': s['url'], 'domain': s['domain'],
             'snippet': s.get('snippet', ''),
             'why': (synth or {}).get('source_notes', {}).get(str(i), '')}
            for i, s in enumerate(sources, 1)
        ],
        'stats': stats,
        'confirmation': {
            'mode': plan.get('mode', 'informational'),
            'summary': handoff['reason'] if handoff else (synth or {}).get('summary', ''),
            'confirmed': None,
            'responded_at': None,
        },
    }
    (config.BRIEFS_DIR / 'latest.json').write_text(json.dumps(latest, indent=2))
    return path
