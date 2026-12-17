"""Tests for the v0.5 web UI backend (app.py), via Flask's test client.

The console.py subprocess is mocked and latest.json is redirected to tmp_path, so
no pipeline runs and the real briefs/ directory is never touched. These lock in
the JSON API the single-page UI (index.html) depends on: validation, the
already-running guard (409), the refine fold-in, and the confirm write-back.
"""
import json

import pytest

import app as web


class _ImmediateThread:
    """Stand-in for threading.Thread that runs the target synchronously, so the
    endpoint's spawned 'job' is deterministic under test (no real threads)."""

    def __init__(self, target, args=(), daemon=None, **kwargs):
        self._target, self._args = target, args

    def start(self):
        self._target(*self._args)


def _write_latest(tmp_path, **over):
    data = {'intent': 'orig intent', 'status': 'answered', 'summary': 's',
            'confirmation': {'confirmed': None, 'responded_at': None}}
    data.update(over)
    (tmp_path / 'latest.json').write_text(json.dumps(data))


@pytest.fixture
def client(tmp_path, monkeypatch):
    # redirect latest.json to a temp file; never touch the real briefs/
    monkeypatch.setattr(web, 'LATEST', tmp_path / 'latest.json')
    monkeypatch.setattr(web, 'BRIEFS_DIR', tmp_path)
    # reset the single-job state so tests don't bleed into each other
    with web._job_lock:
        web._job.update(running=False, intent='', started_at=None,
                        returncode=None, error='')
    web.app.config['TESTING'] = True
    return web.app.test_client()


# --- GET / -------------------------------------------------------------------

def test_index_serves_html(client):
    resp = client.get('/')
    assert resp.status_code == 200
    assert resp.content_type.startswith('text/html')


# --- GET /api/brief ----------------------------------------------------------

def test_brief_404_when_no_latest(client):
    resp = client.get('/api/brief')
    assert resp.status_code == 404
    assert resp.get_json()['error'] == 'no brief yet'


def test_brief_returns_latest(client, tmp_path):
    _write_latest(tmp_path)
    resp = client.get('/api/brief')
    assert resp.status_code == 200
    assert resp.get_json()['intent'] == 'orig intent'


# --- GET /api/job ------------------------------------------------------------

def test_job_state(client):
    resp = client.get('/api/job')
    assert resp.status_code == 200
    assert resp.get_json()['running'] is False


# --- POST /api/run -----------------------------------------------------------

def test_run_rejects_empty_intent(client):
    resp = client.post('/api/run', json={'intent': '   '})
    assert resp.status_code == 400
    assert resp.get_json()['error'] == 'empty intent'


def test_run_starts_subprocess(client, monkeypatch):
    called = []
    monkeypatch.setattr(web, '_run_subprocess', lambda intent: called.append(intent))
    monkeypatch.setattr(web.threading, 'Thread', _ImmediateThread)
    resp = client.post('/api/run', json={'intent': 'my intent'})
    assert resp.status_code == 200
    assert resp.get_json()['status'] == 'started'
    assert called == ['my intent']


def test_run_409_when_already_running(client):
    with web._job_lock:
        web._job['running'] = True
    resp = client.post('/api/run', json={'intent': 'x'})
    assert resp.status_code == 409
    assert resp.get_json()['error'] == 'a run is already in progress'


# --- POST /api/refine --------------------------------------------------------

def test_refine_rejects_empty_clarification(client, tmp_path):
    _write_latest(tmp_path)
    resp = client.post('/api/refine', json={'clarification': ''})
    assert resp.status_code == 400
    assert resp.get_json()['error'] == 'empty clarification'


def test_refine_404_when_no_brief(client):
    resp = client.post('/api/refine', json={'clarification': 'more'})
    assert resp.status_code == 404


def test_refine_folds_clarification_and_reruns(client, tmp_path, monkeypatch):
    _write_latest(tmp_path, intent='orig intent')
    called = []
    monkeypatch.setattr(web, '_run_subprocess', lambda i: called.append(i))
    monkeypatch.setattr(web.threading, 'Thread', _ImmediateThread)
    resp = client.post('/api/refine', json={'clarification': 'focus on batteries'})
    assert resp.status_code == 200
    assert resp.get_json()['status'] == 'started'
    assert len(called) == 1
    assert called[0].startswith('orig intent')
    assert 'clarification: focus on batteries' in called[0]


# --- POST /api/confirm -------------------------------------------------------

def test_confirm_rejects_non_boolean(client, tmp_path):
    _write_latest(tmp_path)
    resp = client.post('/api/confirm', json={'confirmed': 'yes'})
    assert resp.status_code == 400
    assert resp.get_json()['error'] == 'confirmed must be a boolean'


def test_confirm_404_when_no_brief(client):
    resp = client.post('/api/confirm', json={'confirmed': True})
    assert resp.status_code == 404


def test_confirm_records(client, tmp_path):
    _write_latest(tmp_path)
    resp = client.post('/api/confirm', json={'confirmed': True})
    assert resp.status_code == 200
    assert resp.get_json() == {'status': 'recorded', 'confirmed': True}
    data = json.loads((tmp_path / 'latest.json').read_text())
    assert data['confirmation']['confirmed'] is True
    assert data['confirmation']['responded_at']
