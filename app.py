#!/usr/bin/env python3
"""Intent Console — v0.5 thin web UI.

A local, loopback-only web front-end over the typed brief (briefs/latest.json)
produced by console.py. Declare an intent, watch the loop run, then confirm or
refine the summary mirror.

The charter (CHARTER.md) binds the UI exactly as it binds the CLI: loopback-only
and private, provenance shown, graceful handoff via source links, and the
thumbs-up is a per-run OUTPUT-quality signal — never a user-level engagement
metric (charter §10). No feed, no dwell metrics, no recommendations.

Run:  .venv/bin/python app.py        # binds 127.0.0.1:8420
"""
from __future__ import annotations

import json
import subprocess
import threading
import time
from datetime import datetime
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory

from intent_console.oembed import embed_for

INTENT_DIR = Path(__file__).resolve().parent
BRIEFS_DIR = INTENT_DIR / 'briefs'
LATEST = BRIEFS_DIR / 'latest.json'
PYTHON = INTENT_DIR / '.venv' / 'bin' / 'python'
CONSOLE = INTENT_DIR / 'console.py'
HOST = '127.0.0.1'          # loopback-only: this tool is private by construction
PORT = 8420

app = Flask(__name__)

# Single-job state: one intent at a time (a run is ~30-60s). The subprocess
# writes briefs/latest.json on completion; the UI polls /api/job then reads it.
_job = {'running': False, 'intent': '', 'started_at': None, 'returncode': None, 'error': ''}
_job_lock = threading.Lock()


def _run_subprocess(intent: str) -> None:
    """Run the console loop for one intent. console.py writes latest.json itself."""
    with _job_lock:
        _job.update(running=True, intent=intent, started_at=time.time(),
                    returncode=None, error='')
    try:
        proc = subprocess.run(
            [str(PYTHON), str(CONSOLE), '--no-confirm', '--json', intent],
            capture_output=True, text=True, timeout=600, cwd=str(INTENT_DIR),
        )
        with _job_lock:
            _job['returncode'] = proc.returncode
            if proc.returncode != 0:
                _job['error'] = (proc.stderr or '')[-500:]
    except Exception as exc:
        with _job_lock:
            _job['error'] = str(exc)
    finally:
        with _job_lock:
            _job['running'] = False


def _read_latest() -> dict | None:
    if not LATEST.exists():
        return None
    try:
        return json.loads(LATEST.read_text())
    except Exception:
        return None


@app.get('/')
def index():
    return send_from_directory(INTENT_DIR, 'index.html')


@app.get('/api/brief')
def brief():
    latest = _read_latest()
    if latest is None:
        return jsonify({'error': 'no brief yet'}), 404
    return jsonify(latest)


@app.get('/api/job')
def job():
    with _job_lock:
        return jsonify(dict(_job))


@app.post('/api/run')
def run():
    data = request.get_json(force=True, silent=True) or {}
    intent = (data.get('intent') or '').strip()
    if not intent:
        return jsonify({'error': 'empty intent'}), 400
    with _job_lock:
        if _job['running']:
            return jsonify({'error': 'a run is already in progress'}), 409
    threading.Thread(target=_run_subprocess, args=(intent,), daemon=True).start()
    return jsonify({'status': 'started', 'intent': intent})


@app.post('/api/refine')
def refine():
    """Thumbs-down path: fold the clarification into the intent and re-run."""
    data = request.get_json(force=True, silent=True) or {}
    clarification = (data.get('clarification') or '').strip()
    if not clarification:
        return jsonify({'error': 'empty clarification'}), 400
    latest = _read_latest()
    if latest is None:
        return jsonify({'error': 'no brief to refine'}), 404
    refined = f"{latest.get('intent', '')} — clarification: {clarification}"
    with _job_lock:
        if _job['running']:
            return jsonify({'error': 'a run is already in progress'}), 409
    threading.Thread(target=_run_subprocess, args=(refined,), daemon=True).start()
    return jsonify({'status': 'started', 'intent': refined})


@app.post('/api/confirm')
def confirm():
    """Record the thumbs up/down against the current brief (output-quality signal)."""
    data = request.get_json(force=True, silent=True) or {}
    confirmed = data.get('confirmed')
    if not isinstance(confirmed, bool):
        return jsonify({'error': 'confirmed must be a boolean'}), 400
    latest = _read_latest()
    if latest is None:
        return jsonify({'error': 'no brief to confirm'}), 404
    latest.setdefault('confirmation', {})['confirmed'] = confirmed
    latest['confirmation']['responded_at'] = datetime.now().astimezone().isoformat()
    LATEST.write_text(json.dumps(latest, indent=2))
    return jsonify({'status': 'recorded', 'confirmed': confirmed})


@app.get('/api/embed')
def api_embed():
    """oEmbed lookup (§7.7 item 4): pure URL matching — no network calls server-side."""
    result = embed_for(request.args.get('url', ''))
    return jsonify(result or {'provider': None, 'embed_url': None})


if __name__ == '__main__':
    # debug=False, threaded=True: a calm single-user local server.
    app.run(host=HOST, port=PORT, threaded=True, debug=False)
