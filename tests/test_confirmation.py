"""Unit tests for the CLI confirmation prompts (stdin + file mocked).

Covers confirm_interactively's TTY gate, the Y/n/q handling, the per-run
confirmation write-back, and get_clarification.
"""
import json
import sys
from unittest import mock

from intent_console import confirmation


def _make_latest(tmp_path):
    data = {'confirmation': {'mode': 'informational', 'summary': 's',
                             'confirmed': None, 'responded_at': None}}
    p = tmp_path / 'latest.json'
    p.write_text(json.dumps(data))
    return p


def test_confirm_skipped_when_not_a_tty(tmp_path):
    p = _make_latest(tmp_path)
    with mock.patch.object(sys.stdin, 'isatty', return_value=False):
        assert confirmation.confirm_interactively(p) == 'skipped'


def test_confirm_yes_records_true(tmp_path):
    p = _make_latest(tmp_path)
    with mock.patch.object(sys.stdin, 'isatty', return_value=True), \
         mock.patch('builtins.input', lambda prompt='': 'Y'):
        action = confirmation.confirm_interactively(p)
    assert action == 'confirmed'
    data = json.loads(p.read_text())
    assert data['confirmation']['confirmed'] is True
    assert data['confirmation']['responded_at']


def test_confirm_no_records_false_and_refines(tmp_path):
    p = _make_latest(tmp_path)
    with mock.patch.object(sys.stdin, 'isatty', return_value=True), \
         mock.patch('builtins.input', lambda prompt='': 'n'):
        action = confirmation.confirm_interactively(p)
    assert action == 'refined'
    assert json.loads(p.read_text())['confirmation']['confirmed'] is False


def test_confirm_q_skips(tmp_path):
    p = _make_latest(tmp_path)
    with mock.patch.object(sys.stdin, 'isatty', return_value=True), \
         mock.patch('builtins.input', lambda prompt='': 'q'):
        action = confirmation.confirm_interactively(p)
    assert action == 'skipped'
    assert json.loads(p.read_text())['confirmation']['confirmed'] is None


def test_confirm_eof_skips(tmp_path):
    p = _make_latest(tmp_path)

    def raise_eof(prompt=''):
        raise EOFError

    with mock.patch.object(sys.stdin, 'isatty', return_value=True), \
         mock.patch('builtins.input', raise_eof):
        assert confirmation.confirm_interactively(p) == 'skipped'


def test_confirm_missing_file_skips(tmp_path):
    p = tmp_path / 'does-not-exist.json'
    with mock.patch.object(sys.stdin, 'isatty', return_value=True):
        assert confirmation.confirm_interactively(p) == 'skipped'


def test_get_clarification_returns_stripped_input():
    with mock.patch.object(sys.stdin, 'isatty', return_value=True), \
         mock.patch('builtins.input', lambda prompt='': '  more detail  '):
        assert confirmation.get_clarification() == 'more detail'


def test_get_clarification_empty_when_not_a_tty():
    with mock.patch.object(sys.stdin, 'isatty', return_value=False):
        assert confirmation.get_clarification() == ''
