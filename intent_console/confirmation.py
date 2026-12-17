"""Interactive confirmation of the summary mirror (CLI only).

The web UI renders its own confirm/refine controls; this module is the terminal
equivalent. Both record a per-run quality signal about the tool's OUTPUT (did I
understand and answer?), never a user-level engagement metric (charter §10).
"""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path


def confirm_interactively(latest_path: Path) -> str:
    """TTY-only confirmation of the summary mirror; records it and returns the action.

    Returns 'confirmed' (thumbs up), 'refined' (thumbs down -> clarify + re-run), or
    'skipped'. Returns 'skipped' when stdin is not a TTY, so piped/scripted runs
    never block.
    """
    if not sys.stdin.isatty():
        return 'skipped'
    try:
        data = json.loads(latest_path.read_text())
    except Exception:
        return 'skipped'
    try:
        ans = input('\nis this what you wanted? [Y/n] (Enter=confirm, q=skip) ').strip().lower()
    except (EOFError, KeyboardInterrupt):
        print(file=sys.stderr)
        return 'skipped'
    if ans in ('n', 'no'):
        confirmed: bool | None = False
        action = 'refined'
    elif ans in ('q', 'skip'):
        confirmed = None
        action = 'skipped'
    else:
        confirmed = True
        action = 'confirmed'
    data.setdefault('confirmation', {})['confirmed'] = confirmed
    data['confirmation']['responded_at'] = datetime.now().astimezone().isoformat()
    try:
        latest_path.write_text(json.dumps(data, indent=2))
    except Exception:
        pass
    print(f'confirmation: recorded ({confirmed})', file=sys.stderr)
    return action


def get_clarification() -> str:
    """Ask what the summary got wrong (free text). Empty string means stop refining."""
    if not sys.stdin.isatty():
        return ''
    try:
        note = input("what did I miss, or what's wrong? (Enter to stop here) ").strip()
    except (EOFError, KeyboardInterrupt):
        print(file=sys.stderr)
        return ''
    return note
