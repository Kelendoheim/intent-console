"""Step 5 — render + save: the human-readable brief and the typed latest.json.

``render_brief`` produces the terminal brief (INTENT / MODE / DONE WHEN / body /
SUMMARY / SOURCES / terminal DONE marker). ``save_brief`` writes it to a dated
``.txt`` and to the machine-readable ``briefs/latest.json`` that the web UI reads.
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

from . import config


def render_brief(intent: str, plan: dict, sources: list[dict], synth: dict | None,
                 stats: dict) -> str:
    """Render the human-readable brief text."""
    now = datetime.now().astimezone()
    lines = [
        f'INTENT     {intent}',
        f'MODE       {plan.get("mode", "informational")}',
        f'DONE WHEN  {plan["done_when"]}',
        '',
    ]
    if synth and synth.get('brief'):
        lines += [synth['brief'], '']
    else:
        lines += [
            'DEGRADED BRIEF — the synthesis model step failed, so this run returns raw sources only.',
            'Nothing below has been verified or synthesized; treat it as a reading list, not an answer.',
            '',
        ]

    if synth and synth.get('summary'):
        lines += [f'SUMMARY (confirm or correct)  {synth["summary"]}', '']

    lines.append('SOURCES')
    for i, src in enumerate(sources, 1):
        note = (synth or {}).get('source_notes', {}).get(str(i), '') if synth else ''
        lines.append(f'[{i}] {src["title"]}')
        lines.append(f'    {src["domain"]} — {src["url"]}')
        if note:
            lines.append(f'    why: {note}')
    lines.append('')

    status = (synth or {}).get('status', 'degraded')
    mark = {'answered': '✓ DONE', 'partial': '~ DONE (partial)',
            'refused': '✕ DONE (refused)'}.get(status, '! DONE (degraded)')
    lines.append(
        f'{mark} — {now.strftime("%Y-%m-%d %H:%M %Z")} — '
        f'{len(sources)} sources, {len(plan["queries"])} queries, {stats["elapsed_s"]:.1f}s'
    )
    return '\n'.join(lines) + '\n'


def slugify(text: str, limit: int = 48) -> str:
    slug = re.sub(r'[^a-z0-9]+', '-', text.lower()).strip('-')
    return slug[:limit].rstrip('-') or 'intent'


def save_brief(intent: str, plan: dict, sources: list[dict], synth: dict | None,
               stats: dict, rendered: str) -> Path:
    """Write the dated .txt brief and the typed latest.json; returns the .txt path."""
    config.BRIEFS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime('%Y%m%d-%H%M%S')
    path = config.BRIEFS_DIR / f'intent-{stamp}-{slugify(intent)}.txt'
    path.write_text(rendered)

    latest = {
        'generated_at': datetime.now().astimezone().isoformat(),
        'intent': intent,
        'mode': plan.get('mode', 'informational'),
        'queries': plan['queries'],
        'done_when': plan['done_when'],
        'status': (synth or {}).get('status', 'degraded'),
        'brief': (synth or {}).get('brief', ''),
        'summary': (synth or {}).get('summary', ''),
        'sources': [
            {'n': i, 'title': s['title'], 'url': s['url'], 'domain': s['domain'],
             'snippet': s.get('snippet', ''),
             'why': (synth or {}).get('source_notes', {}).get(str(i), '')}
            for i, s in enumerate(sources, 1)
        ],
        'stats': stats,
        'confirmation': {
            'mode': plan.get('mode', 'informational'),
            'summary': (synth or {}).get('summary', ''),
            'confirmed': None,
            'responded_at': None,
        },
    }
    (config.BRIEFS_DIR / 'latest.json').write_text(json.dumps(latest, indent=2))
    return path
