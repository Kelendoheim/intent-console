"""Unit tests for the model client (HTTP + key file mocked).

Covers key resolution (env -> file), model discovery with fallback, and the
chat completion call. parse_json_object is covered in test_units.py.
"""
from unittest import mock

import pytest

from intent_console import config, model

# --- model.read_api_key ------------------------------------------------------

def test_read_api_key_prefers_env(monkeypatch):
    monkeypatch.setenv('INTENT_API_KEY', ' env-key \n')
    assert model.read_api_key() == 'env-key'


def test_read_api_key_falls_back_to_file(monkeypatch, tmp_path):
    monkeypatch.delenv('INTENT_API_KEY', raising=False)
    key_file = tmp_path / 'api_key'
    key_file.write_text('file-key\n')
    monkeypatch.setattr(config, 'API_KEY_FILE', key_file)
    assert model.read_api_key() == 'file-key'


# --- model.resolve_model -----------------------------------------------------

def test_resolve_model_uses_endpoint_name():
    resp = mock.Mock(status_code=200)
    resp.json.return_value = {'models': [{'name': 'loaded-model'}]}
    with mock.patch.object(model.requests, 'get', return_value=resp):
        assert model.resolve_model('k') == 'loaded-model'


def test_resolve_model_falls_back_on_error():
    with mock.patch.object(model.requests, 'get', side_effect=RuntimeError('down')):
        assert model.resolve_model('k') == config.FALLBACK_MODEL


def test_resolve_model_falls_back_on_empty_list():
    resp = mock.Mock(status_code=200)
    resp.json.return_value = {'models': []}
    with mock.patch.object(model.requests, 'get', return_value=resp):
        assert model.resolve_model('k') == config.FALLBACK_MODEL


# --- model.chat --------------------------------------------------------------

def test_chat_returns_message_content():
    resp = mock.Mock()
    resp.json.return_value = {'choices': [{'message': {'content': 'the answer'}}]}
    with mock.patch.object(model.requests, 'post', return_value=resp) as mock_post:
        out = model.chat('k', 'm', 'sys', 'usr')
        body = mock_post.call_args.kwargs['json']
    assert out == 'the answer'
    assert body['messages'][0]['role'] == 'system'
    assert body['messages'][1]['role'] == 'user'
    assert body['stream'] is False


def test_chat_raises_on_http_error():
    resp = mock.Mock()
    resp.raise_for_status.side_effect = RuntimeError('HTTP 500')
    with mock.patch.object(model.requests, 'post', return_value=resp):
        with pytest.raises(RuntimeError):
            model.chat('k', 'm', 'sys', 'usr')


def test_chat_handles_missing_choices():
    resp = mock.Mock()
    resp.json.return_value = {}   # no 'choices' key
    with mock.patch.object(model.requests, 'post', return_value=resp):
        assert model.chat('k', 'm', 'sys', 'usr') == ''
