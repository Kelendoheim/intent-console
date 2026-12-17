"""Unit tests for the extraction + retrieval fallback layer (network mocked).

Covers the dependency-free HTML->text fallback, the DuckDuckGo Lite result
parser, and fetch_and_extract's content-type / thin-content / truncation rules.
Nothing here reaches the network or trafilatura's real extractor.
"""
from unittest import mock

from intent_console import extraction, retrieval

# --- extraction._TextExtractor (pure HTML -> text) ---------------------------

def _extract(html: str) -> str:
    p = extraction._TextExtractor()
    p.feed(html)
    return p.text()


def test_text_extractor_keeps_visible_text():
    assert _extract('<p>hello world</p>') == 'hello world'


def test_text_extractor_skips_script_style_and_head():
    html = ('<html><head><title>T</title><style>b{color}</style></head>'
            '<body><script>var x=1;</script><p>visible</p></body></html>')
    out = _extract(html)
    assert 'visible' in out
    assert 'var x=1' not in out      # script body dropped
    assert 'b{color}' not in out     # style body dropped
    assert 'T' not in out            # <title> lives in <head>, also dropped


def test_text_extractor_block_tags_become_newlines():
    out = _extract('<div>one</div><div>two</div>')
    assert 'one\ntwo' in out


def test_text_extractor_collapses_runs_of_whitespace():
    out = _extract('<p>  a   b  </p>\n\n\n<p>c</p>')
    assert 'a b' in out              # runs of spaces/tabs collapsed
    assert '\n\n\n' not in out       # 3+ newlines collapsed to one blank line


# --- retrieval._DDGLiteParser (dependency-free DDG Lite fallback) ------------

def test_ddg_lite_parser_extracts_title_and_url():
    html = ('<div class="result"><a class="result__a" '
            'href="https://example.com/page">Example Title</a></div>')
    p = retrieval._DDGLiteParser()
    p.feed(html)
    assert len(p.results) == 1
    assert p.results[0]['title'] == 'Example Title'
    assert p.results[0]['url'] == 'https://example.com/page'


def test_ddg_lite_parser_ignores_non_result_links():
    html = ('<a class="nav" href="https://x.com">nav</a>'
            '<a class="result__a" href="https://y.com">Y</a>')
    p = retrieval._DDGLiteParser()
    p.feed(html)
    assert [r['url'] for r in p.results] == ['https://y.com']


def test_ddg_lite_parser_captures_sibling_snippet():
    # DDG Lite places the snippet in a sibling <a class="result__snippet"> that
    # comes AFTER the title anchor closes; the parser must still attach it to
    # the same result (regression: it used to be silently dropped).
    html = (
        '<div class="result">'
        '<h2 class="result__title">'
        '<a class="result__a" href="https://example.com/p">Example Title</a>'
        '</h2>'
        '<a class="result__snippet" href="https://example.com/p">The <b>snippet</b> text</a>'
        '</div>'
    )
    p = retrieval._DDGLiteParser()
    p.feed(html)
    assert len(p.results) == 1
    assert p.results[0]['title'] == 'Example Title'
    assert p.results[0]['snippet'] == 'The snippet text'


# --- retrieval._ddg_lite_search (requests mocked) ----------------------------

def test_ddg_lite_search_unwraps_redirects():
    html = (
        '<div class="result">'
        '<a class="result__a" href="//duckduckgo.com/l/?uddg='
        'https%3A%2F%2Fexample.com%2Freal&rut=abc">Real Title</a>'
        '</div>'
    )
    resp = _FakeResponse(html)
    with mock.patch.object(retrieval.requests, 'post', return_value=resp):
        out = retrieval._ddg_lite_search('q', max_results=5)
    assert len(out) == 1
    assert out[0]['url'] == 'https://example.com/real'
    assert out[0]['title'] == 'Real Title'


def test_ddg_lite_search_respects_max_results():
    html = ''.join(
        f'<div class="result"><a class="result__a" href="https://{c}.com/">T{c}</a></div>'
        for c in 'abcde'
    )
    resp = _FakeResponse(html)
    with mock.patch.object(retrieval.requests, 'post', return_value=resp):
        out = retrieval._ddg_lite_search('q', max_results=2)
    assert len(out) == 2


# --- extraction.fetch_and_extract (requests + trafilatura mocked) ------------

class _FakeResponse:
    def __init__(self, text, content_type='text/html', status=200):
        self.text = text
        self.headers = {'content-type': content_type}
        self.status_code = status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f'HTTP {self.status_code}')


_RES = {'url': 'https://example.com/page', 'title': 'T', 'snippet': 'sn'}


def test_fetch_uses_trafilatura_when_available():
    body = '<html><body><p>' + 'x' * 300 + '</p></body></html>'
    long_content = 'trafilatura extracted ' * 20   # >= 200 chars, survives the thin check
    with mock.patch.object(extraction.requests, 'get', return_value=_FakeResponse(body)), \
         mock.patch('trafilatura.extract', return_value=long_content):
        out = extraction.fetch_and_extract(_RES)
    assert out is not None
    assert out['content'].startswith('trafilatura extracted')
    assert out['domain'] == 'example.com'


def test_fetch_falls_back_to_text_extractor_when_trafilatura_returns_none():
    body = '<html><body><p>' + 'y' * 300 + '</p></body></html>'
    with mock.patch.object(extraction.requests, 'get', return_value=_FakeResponse(body)), \
         mock.patch('trafilatura.extract', return_value=None):
        out = extraction.fetch_and_extract(_RES)
    assert out is not None
    assert 'y' * 300 in out['content']   # fell back to the HTML parser


def test_fetch_drops_non_html_content_types():
    resp = _FakeResponse('%PDF-...', content_type='application/pdf')
    with mock.patch.object(extraction.requests, 'get', return_value=resp):
        assert extraction.fetch_and_extract(_RES) is None


def test_fetch_drops_too_thin_pages():
    # trafilatura returns almost nothing and there is no snippet to fall back on
    with mock.patch.object(extraction.requests, 'get',
                           return_value=_FakeResponse('<html><body><p>tiny</p></body></html>')), \
         mock.patch('trafilatura.extract', return_value='tiny'):
        res = {'url': 'https://example.com', 'title': 'T', 'snippet': ''}
        assert extraction.fetch_and_extract(res) is None


def test_fetch_thin_content_falls_back_to_snippet():
    # extracted text under 200 chars -> the search snippet is used instead
    with mock.patch.object(extraction.requests, 'get',
                           return_value=_FakeResponse('<html><body><p>tiny</p></body></html>')), \
         mock.patch('trafilatura.extract', return_value='tiny'):
        res = {'url': 'https://example.com', 'title': 'T',
               'snippet': 'fallback snippet ' * 10}
        out = extraction.fetch_and_extract(res)
    assert out is not None
    assert out['content'].startswith('fallback snippet')


def test_fetch_returns_none_on_request_error():
    with mock.patch.object(extraction.requests, 'get', side_effect=RuntimeError('boom')):
        assert extraction.fetch_and_extract(_RES) is None
