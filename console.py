#!/usr/bin/env python3
"""Intent Console — CLI entry point (thin wrapper).

The implementation lives in the ``intent_console`` package; this script keeps
``python console.py "..."`` (and the web UI's subprocess call) working unchanged.

Usage:
  console.py "cheap x86 VPS for a Valheim server in 2026"
  console.py                 # interactive prompt
  console.py --json "..."    # emit latest.json to stdout
  console.py --no-confirm "..."   # skip the summary confirmation prompt
"""
from intent_console.cli import main

if __name__ == '__main__':
    raise SystemExit(main())
