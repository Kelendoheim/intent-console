"""Command-line interface: argument parsing and the interactive intent prompt."""
from __future__ import annotations

import argparse
import sys

from . import config
from .pipeline import run
from .planning import VALID_MODES


def main() -> int:
    ap = argparse.ArgumentParser(
        description='Intent Console — declare an intent, get a cited brief, done.')
    ap.add_argument('intent', nargs='?', help='the intent (omitting it prompts interactively)')
    ap.add_argument('--max-sources', type=int, default=config.DEFAULT_MAX_SOURCES,
                    help=f'cap sources (default {config.DEFAULT_MAX_SOURCES})')
    ap.add_argument('--json', action='store_true',
                    help='print latest.json to stdout instead of the brief')
    ap.add_argument('--no-confirm', action='store_true',
                    help='skip the interactive summary confirmation (thumbs up/down)')
    ap.add_argument('--mode', choices=VALID_MODES,
                    help='override the auto-detected mode; navigational/experiential '
                         'intents route to a graceful browser handoff by default '
                         '(charter §7)')
    args = ap.parse_args()

    intent = (args.intent or '').strip()
    if not intent:
        try:
            intent = input('intent> ').strip()
        except (EOFError, KeyboardInterrupt):
            print(file=sys.stderr)
            return 1
    if not intent:
        print('intent: empty intent; nothing to do', file=sys.stderr)
        return 1
    return run(intent, args.max_sources, args.json, confirm=not args.no_confirm,
               mode_override=args.mode)
