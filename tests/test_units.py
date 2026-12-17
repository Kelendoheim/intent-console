"""Unit tests for pure functions and the model-backed stages (I/O mocked).

Everything that would reach the network or the model is mocked, so this suite
runs fast and offline. These tests lock in the charter's invariants at the unit
level: mode/status validation, source hygiene (dedupe, per-domain cap), JSON
tolerance, and honest degradation.
"""
from unittest import mock

import pytest

from intent_console import retrieval
from intent_console.brief import render_brief, slugify
from intent_console.model import parse_json_object
from intent_console.planning import plan_intent
from intent_console.synthesis import synthesize


# --- model.parse_json_object -------------------------------------------------

def test_parse_json_plain():
    assert parse_json_object('{"a": 1}') == {'a': 1}


def test_parse_json_fenced():
    assert parse_json_object('```json\n{"a": 1}\n```') == {'a': 1}


def test_parse_json_embedded_in_prose():
    assert parse_json_object('here you go: {"a": 1} hope that helps') == {'a': 1}


def test_parse_json_raises_when_absent():
    with pytest.raises(ValueError):
        parse_json_object('no json here at all')


# --- brief.slugify -----------------------------------------------------------

def test_slugify_basic():
    assert slugify('Hello, World!') == 'hello-world'


def test_slugify_empty_falls_back():
    assert slugify('???') == 'intent'


def test_slugify_respects_limit():
    assert len(slugify('word ' * 40, limit=20)) <= 20


# --- retrieval._normalize ----------------------------------------------------

def test_normalize_strips_utm_and_lowercases_host():
    # host is lowercased, UTM params dropped, trailing slash removed; path case is
    # preserved (URL paths are case-sensitive).
    a = retrieval._normalize('https://Example.com/Path/?utm_source=x&id=5')
    b = retrieval._normalize('https://example.com/Path?id=5')
    assert a == b == 'https://example.com/Path?id=5'


# --- planning.plan_intent (mocked model) ------------------------------------

def _plan_from(chat_return):
    with mock.patch('intent_console.planning.chat', return_value=chat_return):
        return plan_intent('k', 'm', 'my intent')


def test_plan_valid_mode_kept():
    p = _plan_from('{"mode": "navigational", "queries": ["q1", "q2"], "done_when": "dw"}')
    assert p['mode'] == 'navigational'
    assert p['queries'] == ['q1', 'q2']
    assert p['done_when'] == 'dw'


def test_plan_invalid_mode_falls_back_to_informational():
    p = _plan_from('{"mode": "bogus", "queries": ["q1"], "done_when": "dw"}')
    assert p['mode'] == 'informational'


def test_plan_queries_capped_at_four():
    p = _plan_from('{"mode": "informational", "queries": ["1","2","3","4","5","6"], "done_when": "dw"}')
    assert len(p['queries']) == 4


def test_plan_degrades_on_model_failure():
    with mock.patch('intent_console.planning.chat', side_effect=RuntimeError('down')):
        p = plan_intent('k', 'm', 'my intent')
    assert p == {'mode': 'informational', 'queries': ['my intent'],
                 'done_when': 'The intent is answered: my intent'}


# --- synthesis.synthesize (mocked model) ------------------------------------

_SRC = [{'title': 'T', 'url': 'https://x.com', 'content': 'c'}]


def _synth_from(chat_return):
    with mock.patch('intent_console.synthesis.chat', return_value=chat_return):
        return synthesize('k', 'm', 'intent', 'dw', _SRC)


def test_synth_valid_passthrough():
    s = _synth_from('{"status": "answered", "brief": "b", "summary": "s", "source_notes": {"1": "why"}}')
    assert s == {'status': 'answered', 'brief': 'b', 'summary': 's', 'source_notes': {'1': 'why'}}


def test_synth_invalid_status_falls_back_to_partial():
    s = _synth_from('{"status": "bogus", "brief": "b", "summary": "s"}')
    assert s['status'] == 'partial'


def test_synth_non_dict_source_notes_coerced_to_empty():
    s = _synth_from('{"status": "answered", "brief": "b", "summary": "s", "source_notes": "oops"}')
    assert s['source_notes'] == {}


def test_synth_enriches_error_with_raw_snippet():
    with mock.patch('intent_console.synthesis.chat', return_value='total garbage no json'):
        with pytest.raises(ValueError) as exc:
            synthesize('k', 'm', 'intent', 'dw', _SRC)
    assert 'raw output began' in str(exc.value)


# --- brief.render_brief ------------------------------------------------------

_PLAN = {'mode': 'informational', 'queries': ['q1'], 'done_when': 'dw'}
_STATS = {'elapsed_s': 1.0}
_SRC_FULL = [{'title': 'T', 'url': 'https://x.com', 'domain': 'x.com', 'snippet': ''}]


def test_render_answered_brief():
    synth = {'status': 'answered', 'brief': 'the answer [1]', 'summary': 'mirror',
             'source_notes': {'1': 'why'}}
    out = render_brief('intent', _PLAN, _SRC_FULL, synth, _STATS)
    assert 'MODE       informational' in out
    assert 'the answer [1]' in out
    assert 'SUMMARY (confirm or correct)  mirror' in out
    assert 'why: why' in out
    assert '✓ DONE' in out


def test_render_degraded_without_synth():
    out = render_brief('intent', _PLAN, _SRC_FULL, None, _STATS)
    assert 'DEGRADED BRIEF' in out
    assert '! DONE (degraded)' in out


def test_render_status_markers():
    cases = [('partial', '~ DONE (partial)'), ('refused', '✕ DONE (refused)')]
    for status, marker in cases:
        synth = {'status': status, 'brief': 'b', 'summary': 's', 'source_notes': {}}
        assert marker in render_brief('i', _PLAN, _SRC_FULL, synth, _STATS)


# --- retrieval.search_all (mocked search) -----------------------------------

def _res(url, title='t'):
    return {'title': title, 'url': url, 'snippet': ''}


def test_search_dedupes_and_caps_per_domain():
    batch = [
        _res('https://a.com/x?utm_source=t'),  # normalizes to a.com/x
        _res('https://a.com/x'),               # duplicate -> dropped
        _res('https://a.com/y'),               # 2nd a.com -> at cap
        _res('https://a.com/z'),               # 3rd a.com -> over cap, dropped
        _res('https://b.com/w'),
    ]
    with mock.patch.object(retrieval, '_ddgs_search', return_value=batch):
        out = retrieval.search_all(['q'], max_sources=10)
    assert [r['url'] for r in out] == [
        'https://a.com/x?utm_source=t', 'https://a.com/y', 'https://b.com/w']


def test_search_respects_max_sources():
    batch = [_res(f'https://{c}.com/') for c in 'abcdef']
    with mock.patch.object(retrieval, '_ddgs_search', return_value=batch):
        out = retrieval.search_all(['q'], max_sources=2)
    assert len(out) == 2


def test_search_skips_non_http_schemes():
    batch = [_res('/relative/path'), _res('https://ok.com/')]
    with mock.patch.object(retrieval, '_ddgs_search', return_value=batch):
        out = retrieval.search_all(['q'], max_sources=10)
    assert [r['url'] for r in out] == ['https://ok.com/']