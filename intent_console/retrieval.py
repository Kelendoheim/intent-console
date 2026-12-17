"""Step 2 — retrieve: run the search queries, dedupe, and apply source-hygiene caps.

Uses the ``ddgs`` package, falling back to a dependency-free DuckDuckGo Lite
HTML parse. Results are normalized (UTM params stripped), deduped, and capped
per domain so no single site dominates the brief (charter: source hygiene).
"""
from __future__ import annotations

import sys
from html.parser import HTMLParser
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import requests

from . import config


def _ddgs_search(query: str, max_results: int) -> list[dict]:
    from ddgs import DDGS
    with DDGS() as d:
        return [
            {'title': r.get('title') or '', 'url': r.get('href') or '', 'snippet': r.get('body') or ''}
            for r in (d.text(query, max_results=max_results) or [])
            if r.get('href')
        ]


class _DDGLiteParser(HTMLParser):
    """Minimal parser for DuckDuckGo Lite HTML (dependency-free fallback).

    A result is appended when its title anchor closes; ``_cur`` deliberately keeps
    referencing that dict so DDG Lite's snippet — a sibling element that follows
    the title in the markup — still attaches to it.
    """

    def __init__(self):
        super().__init__()
        self.results: list[dict] = []
        self._in_link = False
        self._in_snippet = False
        self._cur: dict | None = None
        self._text: list[str] = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = a.get('class', '')
        if tag == 'a' and 'result__a' in cls:
            self._in_link = True
            self._cur = {'title': '', 'url': a.get('href') or '', 'snippet': ''}
            self._text = []
        elif tag == 'a' and 'result__snippet' in cls and self._cur is not None:
            self._in_snippet = True
            self._text = []
        elif tag == 'span' and 'result__snippet' in cls and self._cur is not None:
            self._in_snippet = True
            self._text = []

    def handle_endtag(self, tag):
        if tag == 'a' and self._in_link and self._cur is not None:
            self._cur['title'] = ' '.join(''.join(self._text).split())
            self.results.append(self._cur)
            # Deliberately keep _cur on this result: DDG Lite's snippet is a
            # sibling element that follows the title, so it must still attach.
            self._in_link = False
        elif tag in ('a', 'span') and self._in_snippet and self._cur is not None:
            self._cur['snippet'] = ' '.join(''.join(self._text).split())
            self._in_snippet = False
            self._text = []

    def handle_data(self, data):
        if self._in_link or self._in_snippet:
            self._text.append(data)


def _ddg_lite_search(query: str, max_results: int) -> list[dict]:
    r = requests.post('https://html.duckduckgo.com/html/',
                      data={'q': query}, headers={'User-Agent': config.USER_AGENT},
                      timeout=config.FETCH_TIMEOUT)
    r.raise_for_status()
    parser = _DDGLiteParser()
    parser.feed(r.text)
    out = []
    for res in parser.results[:max_results]:
        url = res['url']
        if 'duckduckgo.com/l/?uddg=' in url:  # unwrap redirect
            qs = parse_qsl(urlparse(url).query)
            url = dict(qs).get('uddg', url)
        out.append({'title': res['title'], 'url': url, 'snippet': res['snippet']})
    return out


def _normalize(url: str) -> str:
    """Canonical form for dedupe: lowercase host, no trailing slash, no UTM params."""
    p = urlparse(url)
    q = [(k, v) for k, v in parse_qsl(p.query) if not k.lower().startswith('utm_')]
    return urlunparse((p.scheme, p.netloc.lower(), p.path.rstrip('/'), '', urlencode(q), ''))


def search_all(queries: list[str], max_sources: int) -> list[dict]:
    """Run all queries, dedupe, apply the per-domain cap. Returns an ordered result list.

    Stops as soon as ``max_sources`` results have been collected.
    """
    seen_urls: set[str] = set()
    domain_counts: dict[str, int] = {}
    results: list[dict] = []

    for query in queries:
        batch: list[dict] = []
        try:
            batch = _ddgs_search(query, config.PER_QUERY_RESULTS)
        except Exception as exc:
            print(f'intent: ddgs failed for {query!r} ({exc}); trying DDG Lite', file=sys.stderr)
        if not batch:
            try:
                batch = _ddg_lite_search(query, config.PER_QUERY_RESULTS)
            except Exception as exc:
                print(f'intent: search failed for {query!r} ({exc})', file=sys.stderr)
        for res in batch:
            parsed_url = urlparse(res['url'])
            if parsed_url.scheme not in ('http', 'https'):
                continue  # malformed/redirect URLs (e.g. ddgs /go/v1/...) are unfetchable
            key = _normalize(res['url'])
            domain = (urlparse(res['url']).netloc or '').removeprefix('www.')
            if not key or key in seen_urls:
                continue
            if domain_counts.get(domain, 0) >= config.MAX_PER_DOMAIN:
                continue
            seen_urls.add(key)
            domain_counts[domain] = domain_counts.get(domain, 0) + 1
            res['query'] = query
            results.append(res)
            if len(results) >= max_sources:
                return results
    return results