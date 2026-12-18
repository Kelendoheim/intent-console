"""oEmbed-aware embedding (charter §7.7 item 4): known media providers become
native embeds in the web UI; everything else stays a handoff link.

Pure URL pattern-matching — this module makes no network calls, so the console
stays private by architecture (charter §9). The web UI renders the returned
embed URL in a cross-origin, sandboxed iframe (oEmbed security guidance), and
re-checks the URL against an allowlist before attaching it.
"""
from __future__ import annotations

import re
from urllib.parse import parse_qs, urlparse

_ID = re.compile(r'^[A-Za-z0-9_-]{6,20}$')


def _youtube_id(host: str, path: str, query: str) -> str | None:
    """Extract a video id from the known YouTube URL shapes, or None."""
    if host == 'youtu.be':
        vid = path.lstrip('/').split('/')[0]
    elif host == 'youtube.com' and path == '/watch':
        vid = (parse_qs(query).get('v') or [''])[0]
    elif host == 'youtube.com' and path.startswith(('/shorts/', '/embed/', '/live/')):
        vid = path.rstrip('/').split('/')[-1]
    else:
        return None
    return vid if _ID.match(vid) else None


def embed_for(url: str | None) -> dict | None:
    """Return {'provider', 'embed_url'} for a known oEmbed provider, else None.

    Covers YouTube (watch / shorts / live / youtu.be / embed) and Vimeo.
    Unknown providers, malformed URLs, and non-media paths return None — the
    UI then keeps them as ordinary handoff links (§7.7 item 4).
    """
    if not url or not isinstance(url, str):
        return None
    try:
        parsed = urlparse(url)
    except ValueError:
        return None
    if parsed.scheme not in ('http', 'https'):
        return None
    host = (parsed.netloc or '').lower()
    for prefix in ('www.', 'm.', 'music.'):
        host = host.removeprefix(prefix)
    if host == 'vimeo.com':
        vid = parsed.path.strip('/').split('/')[0]
        if vid.isdigit():
            return {'provider': 'vimeo',
                    'embed_url': f'https://player.vimeo.com/video/{vid}'}
        return None
    vid = _youtube_id(host, parsed.path, parsed.query)
    if vid:
        return {'provider': 'youtube',
                'embed_url': f'https://www.youtube.com/embed/{vid}'}
    return None
