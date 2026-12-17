"""Step 3 — extract: fetch each search result and pull readable text from it.

Prefers ``trafilatura`` for main-content extraction, falling back to a
dependency-free HTML->text parser. Thin or non-HTML pages are dropped; the
resulting excerpt is budgeted to ``config.MAX_CONTENT_CHARS`` for the prompt.
"""
from __future__ import annotations

import re
import sys
from html.parser import HTMLParser
from urllib.parse import urlparse

import requests

from . import config


class _TextExtractor(HTMLParser):
    """Dependency-free HTML -> text fallback (trafilatura is preferred)."""

    SKIP = frozenset({'script', 'style', 'noscript', 'head', 'svg'})

    def __init__(self):
        super().__init__()
        self._skip_depth = 0
        self._out: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self._skip_depth += 1

    def handle_endtag(self, tag):
        if tag in self.SKIP and self._skip_depth > 0:
            self._skip_depth -= 1
        elif tag in ('p', 'div', 'br', 'li', 'h1', 'h2', 'h3', 'h4', 'tr'):
            self._out.append('\n')

    def handle_data(self, data):
        if self._skip_depth == 0:
            self._out.append(data)

    def text(self) -> str:
        raw = ''.join(self._out)
        return re.sub(r'\n\s*\n+', '\n\n', re.sub(r'[ \t]+', ' ', raw)).strip()


def fetch_and_extract(res: dict) -> dict | None:
    """Fetch a search result and extract readable text. None on failure."""
    url = res['url']
    try:
        r = requests.get(url, headers={'User-Agent': config.USER_AGENT},
                         timeout=config.FETCH_TIMEOUT, allow_redirects=True)
        r.raise_for_status()
        ctype = (r.headers.get('content-type') or '').lower()
        if 'html' not in ctype and 'text' not in ctype:
            return None
        content = None
        try:
            import trafilatura
            content = trafilatura.extract(r.text, include_comments=False, include_tables=False,
                                          include_links=False, include_images=False)
        except ImportError:
            pass
        if not content:
            parser = _TextExtractor()
            parser.feed(r.text)
            content = parser.text()
        content = re.sub(r'\n{3,}', '\n\n', (content or '').strip())
        if len(content) < 200:  # too thin to be useful
            content = (res.get('snippet') or '').strip() or content
        if not content or len(content) < 80:
            return None
        return {
            'title': res.get('title') or urlparse(url).netloc,
            'url': url,
            'domain': (urlparse(url).netloc or '').removeprefix('www.'),
            'snippet': res.get('snippet') or '',
            'content': content[:config.MAX_CONTENT_CHARS],
            'query': res.get('query', ''),
        }
    except Exception as exc:
        print(f'intent: fetch failed {url} ({exc})', file=sys.stderr)
        return None
