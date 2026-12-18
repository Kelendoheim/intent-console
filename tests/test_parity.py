"""Parity tests: the typed output contract and the public interfaces.

These lock in what the v0.5 baseline produced, so refactors can't silently
change the brief schema or the CLI surface ("maintain parity"). The schema test
is the contract the web UI (index.html) and any future consumer depend on.
"""
import json
import subprocess
import sys
from pathlib import Path

import intent_console
from intent_console import brief, cli, config


def test_package_has_version():
    assert intent_console.__version__


def test_latest_json_schema_matches_v05(tmp_path, monkeypatch):
    monkeypatch.setattr(config, 'BRIEFS_DIR', tmp_path)
    plan = {'mode': 'informational', 'queries': ['q1'], 'done_when': 'dw'}
    sources = [{'title': 'T', 'url': 'https://x.com', 'domain': 'x.com', 'snippet': 'sn'}]
    synth = {'status': 'answered', 'brief': 'b', 'summary': 's', 'source_notes': {'1': 'why'}}
    stats = {'elapsed_s': 1.0, 'model': 'm', 'candidates': 1, 'extracted': 1, 'round': 1}
    rendered = brief.render_brief('intent', plan, sources, synth, stats)
    brief.save_brief('intent', plan, sources, synth, stats, rendered)

    latest = json.loads((tmp_path / 'latest.json').read_text())
    assert set(latest) == {
        'generated_at', 'intent', 'mode', 'route', 'handoff', 'queries', 'done_when',
        'status', 'brief', 'summary', 'sources', 'stats', 'confirmation',
    }
    assert latest['route'] == 'answer'          # informational default route
    assert latest['handoff'] is None            # answer runs carry no handoff
    assert set(latest['sources'][0]) == {'n', 'title', 'url', 'domain', 'snippet', 'why'}
    assert set(latest['confirmation']) == {'mode', 'summary', 'confirmed', 'responded_at'}
    assert set(latest['stats']) == {'elapsed_s', 'model', 'candidates', 'extracted', 'round'}
    assert latest['confirmation']['confirmed'] is None


def test_cli_exposes_main():
    assert callable(cli.main)


def test_console_wrapper_stays_working():
    # the root console.py is the web UI's subprocess target; it must keep working
    root = Path(__file__).resolve().parent.parent / 'console.py'
    proc = subprocess.run([sys.executable, str(root), '--help'],
                          capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0
    for flag in ('--max-sources', '--json', '--no-confirm', '--mode'):
        assert flag in proc.stdout
