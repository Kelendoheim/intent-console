"""Routing + handoff tests (charter §7.7 items 2-3): the Broder routing rule,
the graceful-handoff path (light search, no extraction/synthesis, 'answered'
terminal state), and the --mode override. All stages mocked — offline."""
import json
import sys

from intent_console import cli, config, pipeline
from intent_console.planning import MODE_ROUTES, VALID_MODES, plan_intent, route_for

_NAV_PLAN = {'mode': 'navigational', 'queries': ['q1'], 'done_when': 'dw'}
_CAND = {'title': 't', 'url': 'https://example.com/page', 'snippet': 'sn'}


# --- route_for -----------------------------------------------------------------

def test_route_for_maps_broder_modes():
    assert route_for('informational') == 'answer'
    assert route_for('transactional') == 'answer'
    assert route_for('navigational') == 'handoff'
    assert route_for('experiential') == 'handoff'


def test_route_for_unknown_defaults_to_answer():
    assert route_for('') == 'answer'
    assert route_for('something-else') == 'answer'


def test_every_valid_mode_has_a_route():
    assert set(MODE_ROUTES) == set(VALID_MODES)


# --- plan_intent override -------------------------------------------------------

def test_plan_intent_mode_override_wins(monkeypatch):
    import intent_console.planning as planning
    payload = json.dumps({'mode': 'experiential', 'queries': ['q'], 'done_when': 'd'})
    monkeypatch.setattr(planning, 'chat', lambda *a, **k: payload)
    plan = plan_intent('k', 'm', 'some intent', mode_override='informational')
    assert plan['mode'] == 'informational'
    assert plan['queries'] == ['q']


def test_plan_intent_no_override_keeps_model_mode(monkeypatch):
    import intent_console.planning as planning
    payload = json.dumps({'mode': 'navigational', 'queries': ['q'], 'done_when': 'd'})
    monkeypatch.setattr(planning, 'chat', lambda *a, **k: payload)
    assert plan_intent('k', 'm', 'some intent')['mode'] == 'navigational'


def test_plan_intent_invalid_override_ignored(monkeypatch):
    import intent_console.planning as planning
    payload = json.dumps({'mode': 'informational', 'queries': ['q'], 'done_when': 'd'})
    monkeypatch.setattr(planning, 'chat', lambda *a, **k: payload)
    plan = plan_intent('k', 'm', 'x', mode_override='not-a-mode')
    assert plan['mode'] == 'informational'


def test_plan_intent_degraded_uses_override(monkeypatch):
    import intent_console.planning as planning

    def boom(*a, **k):
        raise RuntimeError('model down')

    monkeypatch.setattr(planning, 'chat', boom)
    plan = plan_intent('k', 'm', 'x', mode_override='experiential')
    assert plan['mode'] == 'experiential'
    assert plan['queries'] == ['x']


# --- pipeline handoff path ------------------------------------------------------

def _mock_run(monkeypatch, tmp_path, *, plan=_NAV_PLAN, found=None):
    """Patch every external effect of pipeline.run; returns extract/synth counters."""
    state = {'extract': 0, 'synth': 0}
    monkeypatch.setattr(config, 'BRIEFS_DIR', tmp_path)
    monkeypatch.setattr(pipeline, 'read_api_key', lambda: 'k')
    monkeypatch.setattr(pipeline, 'resolve_model', lambda key: 'm')
    monkeypatch.setattr(pipeline, 'plan_intent',
                        lambda key, model, intent, mode_override=None: plan)
    monkeypatch.setattr(pipeline, 'search_all',
                        lambda queries, max_sources: [_CAND] if found is None else found)

    def fake_extract(res):
        state['extract'] += 1
        return None

    def fake_synth(*a, **k):
        state['synth'] += 1
        return {'status': 'answered', 'brief': 'b', 'summary': 's', 'source_notes': {}}

    monkeypatch.setattr(pipeline, 'fetch_and_extract', fake_extract)
    monkeypatch.setattr(pipeline, 'synthesize', fake_synth)
    monkeypatch.setattr(pipeline, 'confirm_interactively', lambda path: 'confirmed')
    monkeypatch.setattr(pipeline, 'get_clarification', lambda: '')
    return state


def test_handoff_route_skips_extraction_and_synthesis(monkeypatch, tmp_path):
    state = _mock_run(monkeypatch, tmp_path)
    rc = pipeline.run('go to example.com', 8, as_json=True, confirm=False)
    assert rc == 0
    assert state == {'extract': 0, 'synth': 0}    # the handoff path stays light


def test_handoff_latest_json_contract(monkeypatch, tmp_path):
    _mock_run(monkeypatch, tmp_path)
    pipeline.run('go to example.com', 8, as_json=True, confirm=False)
    latest = json.loads((tmp_path / 'latest.json').read_text())
    assert latest['route'] == 'handoff'
    assert latest['mode'] == 'navigational'
    assert latest['status'] == 'answered'          # a handoff is a served intent
    assert latest['handoff']['reason']             # graceful: it carries a reason
    assert latest['handoff']['found'] == 1
    assert latest['summary'] == latest['handoff']['reason']
    src = latest['sources'][0]
    assert src['domain'] == 'example.com'          # derived, not fetched
    assert src['url'] == 'https://example.com/page'


def test_handoff_brief_renders_handoff_block(monkeypatch, tmp_path, capsys):
    _mock_run(monkeypatch, tmp_path)
    pipeline.run('go to example.com', 8, as_json=False, confirm=False)
    out = capsys.readouterr().out
    assert 'HANDOFF' in out
    assert 'route: handoff' in out
    assert '✓ DONE' in out                          # not a failure state
    assert 'DEGRADED' not in out


def test_experiential_handoff_uses_its_own_reason(monkeypatch, tmp_path):
    _mock_run(monkeypatch, tmp_path,
              plan={'mode': 'experiential', 'queries': ['q'], 'done_when': 'dw'})
    pipeline.run('explore something', 8, as_json=True, confirm=False)
    latest = json.loads((tmp_path / 'latest.json').read_text())
    assert 'serendipity' in latest['handoff']['reason']


def test_handoff_zero_candidates_stays_honest(monkeypatch, tmp_path, capsys):
    _mock_run(monkeypatch, tmp_path, found=[])
    pipeline.run('explore something', 8, as_json=False, confirm=False)
    latest = json.loads((tmp_path / 'latest.json').read_text())
    assert latest['handoff']['found'] == 0
    assert latest['sources'] == []
    assert '✓ DONE' in capsys.readouterr().out


def test_answer_route_unchanged(monkeypatch, tmp_path):
    _mock_run(monkeypatch, tmp_path,
              plan={'mode': 'informational', 'queries': ['q'], 'done_when': 'dw'})
    pipeline.run('x', 8, as_json=True, confirm=False)
    latest = json.loads((tmp_path / 'latest.json').read_text())
    assert latest['route'] == 'answer'
    assert latest['handoff'] is None


# --- CLI ------------------------------------------------------------------------

def test_cli_mode_override_passthrough(monkeypatch):
    seen = {}

    def fake_run(intent, max_sources, as_json, confirm=True, mode_override=None):
        seen['mode_override'] = mode_override
        return 0

    monkeypatch.setattr(cli, 'run', fake_run)
    monkeypatch.setattr(sys, 'argv', ['console.py', 'x', '--mode', 'navigational'])
    assert cli.main() == 0
    assert seen['mode_override'] == 'navigational'
