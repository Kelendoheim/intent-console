"""Orchestration tests: the CLI entry point and the pipeline loop (all stages mocked).

These lock in the wiring — argument handling, stage ordering, max_sources
threading, the degradation path, and the refinement loop — without touching the
network, the model, or the filesystem outside tmp_path.
"""
import json
import sys
from dataclasses import dataclass, field

from intent_console import cli, config, pipeline

# --- shared fixtures / helpers -----------------------------------------------

_PLAN = {'mode': 'informational', 'queries': ['q1'], 'done_when': 'dw'}
_RES = {'title': 't', 'url': 'https://x.com', 'snippet': ''}
_EXTRACTED = {'title': 't', 'url': 'https://x.com', 'domain': 'x.com',
              'snippet': '', 'content': 'c' * 300, 'query': 'q1'}
_SYNTH = {'status': 'answered', 'brief': 'the answer [1]', 'summary': 'mirror',
          'source_notes': {'1': 'why'}}


@dataclass
class _CallLog:
    """Records how the mocked pipeline stages were invoked."""
    plan_intents: list[str] = field(default_factory=list)
    searches: list[tuple[list[str], int]] = field(default_factory=list)
    synth: int = 0
    confirm: int = 0


def _mock_pipeline(monkeypatch, *, plan=_PLAN, found=None, extracted=_EXTRACTED,
                   synth=_SYNTH, confirm_actions=None, clarification='') -> _CallLog:
    """Patch every external effect of pipeline.run; returns a call log."""
    calls = _CallLog()
    monkeypatch.setattr(pipeline, 'read_api_key', lambda: 'k')
    monkeypatch.setattr(pipeline, 'resolve_model', lambda key: 'm')

    def fake_plan(key, model, intent, mode_override=None):
        calls.plan_intents.append(intent)
        return plan

    def fake_search(queries, max_sources):
        calls.searches.append((list(queries), max_sources))
        return [_RES] if found is None else found

    def fake_synth(key, model, intent, done_when, sources):
        calls.synth += 1
        if isinstance(synth, Exception):
            raise synth
        return synth

    remaining = list(confirm_actions) if confirm_actions else []

    def fake_confirm(path):
        calls.confirm += 1
        return remaining.pop(0) if remaining else 'confirmed'

    monkeypatch.setattr(pipeline, 'plan_intent', fake_plan)
    monkeypatch.setattr(pipeline, 'search_all', fake_search)
    monkeypatch.setattr(pipeline, 'fetch_and_extract', lambda res: extracted)
    monkeypatch.setattr(pipeline, 'synthesize', fake_synth)
    monkeypatch.setattr(pipeline, 'confirm_interactively', fake_confirm)
    monkeypatch.setattr(pipeline, 'get_clarification', lambda: clarification)
    return calls


# --- pipeline.run ------------------------------------------------------------

def test_pipeline_happy_path_writes_brief(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(config, 'BRIEFS_DIR', tmp_path)
    calls = _mock_pipeline(monkeypatch)
    rc = pipeline.run('my intent', 8, as_json=False, confirm=False)
    assert rc == 0
    latest = json.loads((tmp_path / 'latest.json').read_text())
    assert latest['status'] == 'answered'
    assert latest['mode'] == 'informational'
    assert latest['intent'] == 'my intent'
    assert 'the answer [1]' in capsys.readouterr().out
    assert calls.confirm == 0   # confirm=False skips the interactive gate


def test_pipeline_threads_max_sources_to_search(monkeypatch, tmp_path):
    monkeypatch.setattr(config, 'BRIEFS_DIR', tmp_path)
    calls = _mock_pipeline(monkeypatch)
    pipeline.run('my intent', 3, as_json=False, confirm=False)
    assert calls.searches == [(_PLAN['queries'], 3)]


def test_pipeline_caps_extracted_sources_at_max(monkeypatch, tmp_path):
    monkeypatch.setattr(config, 'BRIEFS_DIR', tmp_path)
    _mock_pipeline(monkeypatch, found=[_RES] * 6)   # 6 candidates, cap of 2
    rc = pipeline.run('my intent', 2, as_json=False, confirm=False)
    assert rc == 0
    latest = json.loads((tmp_path / 'latest.json').read_text())
    assert len(latest['sources']) == 2


def test_pipeline_degrades_without_sources(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(config, 'BRIEFS_DIR', tmp_path)
    calls = _mock_pipeline(monkeypatch, found=[])   # nothing retrieved
    rc = pipeline.run('my intent', 8, as_json=False, confirm=False)
    assert rc == 0
    assert calls.synth == 0                          # no sources -> synthesis skipped
    latest = json.loads((tmp_path / 'latest.json').read_text())
    assert latest['status'] == 'degraded'
    assert 'DEGRADED BRIEF' in capsys.readouterr().out


def test_pipeline_retries_synthesis_then_degrades(monkeypatch, tmp_path):
    monkeypatch.setattr(config, 'BRIEFS_DIR', tmp_path)
    calls = _mock_pipeline(monkeypatch, synth=RuntimeError('model down'))
    rc = pipeline.run('my intent', 8, as_json=False, confirm=False)
    assert rc == 0
    assert calls.synth == 2                          # both attempts made, then degraded
    latest = json.loads((tmp_path / 'latest.json').read_text())
    assert latest['status'] == 'degraded'


def test_pipeline_refinement_loop_reruns_with_clarification(monkeypatch, tmp_path):
    monkeypatch.setattr(config, 'BRIEFS_DIR', tmp_path)
    calls = _mock_pipeline(monkeypatch, confirm_actions=['refined', 'confirmed'],
                           clarification='focus on batteries')
    rc = pipeline.run('my intent', 8, as_json=False, confirm=True)
    assert rc == 0
    assert calls.plan_intents[0] == 'my intent'
    assert 'clarification: focus on batteries' in calls.plan_intents[1]
    assert len(calls.plan_intents) == 2
    assert calls.confirm == 2


def test_pipeline_stops_refining_when_clarification_empty(monkeypatch, tmp_path):
    monkeypatch.setattr(config, 'BRIEFS_DIR', tmp_path)
    calls = _mock_pipeline(monkeypatch, confirm_actions=['refined'], clarification='')
    rc = pipeline.run('my intent', 8, as_json=False, confirm=True)
    assert rc == 0
    assert calls.plan_intents == ['my intent']       # no second round
    assert calls.confirm == 1


def test_pipeline_json_mode_prints_latest(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(config, 'BRIEFS_DIR', tmp_path)
    _mock_pipeline(monkeypatch)
    rc = pipeline.run('my intent', 8, as_json=True, confirm=False)
    assert rc == 0
    assert json.loads(capsys.readouterr().out)['status'] == 'answered'


# --- cli.main ----------------------------------------------------------------

def _fake_run_recorder(seen):
    def fake_run(intent, max_sources, as_json, confirm=True, mode_override=None):
        seen.update(intent=intent, max_sources=max_sources,
                    as_json=as_json, confirm=confirm, mode_override=mode_override)
        return 0
    return fake_run


def test_cli_passes_positional_intent_and_flags(monkeypatch):
    seen = {}
    monkeypatch.setattr(cli, 'run', _fake_run_recorder(seen))
    monkeypatch.setattr(sys, 'argv',
                        ['console.py', 'my intent', '--max-sources', '5', '--json'])
    assert cli.main() == 0
    assert seen == {'intent': 'my intent', 'max_sources': 5,
                    'as_json': True, 'confirm': True, 'mode_override': None}


def test_cli_no_confirm_disables_confirmation(monkeypatch):
    seen = {}
    monkeypatch.setattr(cli, 'run', _fake_run_recorder(seen))
    monkeypatch.setattr(sys, 'argv', ['console.py', 'x', '--no-confirm'])
    cli.main()
    assert seen['confirm'] is False


def test_cli_reads_intent_from_stdin(monkeypatch):
    seen = {}
    monkeypatch.setattr(cli, 'run', _fake_run_recorder(seen))
    monkeypatch.setattr(sys, 'argv', ['console.py'])
    monkeypatch.setattr('builtins.input', lambda prompt='': 'from stdin')
    cli.main()
    assert seen['intent'] == 'from stdin'


def test_cli_empty_intent_exits_1(monkeypatch, capsys):
    monkeypatch.setattr(sys, 'argv', ['console.py'])
    monkeypatch.setattr('builtins.input', lambda prompt='': '')
    assert cli.main() == 1
    assert 'empty intent' in capsys.readouterr().err


def test_cli_stdin_eof_exits_1(monkeypatch):
    monkeypatch.setattr(sys, 'argv', ['console.py'])

    def raise_eof(prompt=''):
        raise EOFError

    monkeypatch.setattr('builtins.input', raise_eof)
    assert cli.main() == 1
