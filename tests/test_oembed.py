"""oEmbed URL matching (§7.7 item 4) — pure functions, offline, no network."""
from intent_console.oembed import embed_for

_YT = {'provider': 'youtube', 'embed_url': 'https://www.youtube.com/embed/dQw4w9WgXcQ'}


def test_youtube_watch():
    assert embed_for('https://www.youtube.com/watch?v=dQw4w9WgXcQ') == _YT


def test_youtube_watch_with_extra_params():
    r = embed_for('https://youtube.com/watch?t=42&v=abc123XYZ_-w&list=PL123')
    assert r is not None
    assert r['provider'] == 'youtube'
    assert r['embed_url'].endswith('/embed/abc123XYZ_-w')


def test_youtu_be():
    assert embed_for('https://youtu.be/dQw4w9WgXcQ') == _YT


def test_youtube_shorts_live_and_embed_shapes():
    for url in ('https://www.youtube.com/shorts/dQw4w9WgXcQ',
                'https://www.youtube.com/live/dQw4w9WgXcQ',
                'https://www.youtube.com/embed/dQw4w9WgXcQ'):
        assert embed_for(url) == _YT, url


def test_mobile_and_music_hosts():
    assert embed_for('https://m.youtube.com/watch?v=dQw4w9WgXcQ') == _YT
    assert embed_for('https://music.youtube.com/watch?v=dQw4w9WgXcQ') == _YT


def test_vimeo_numeric():
    assert embed_for('https://vimeo.com/123456789') == {
        'provider': 'vimeo', 'embed_url': 'https://player.vimeo.com/video/123456789'}


def test_vimeo_non_numeric_path_is_none():
    assert embed_for('https://vimeo.com/channels/staffpicks') is None


def test_unknown_provider_is_none():
    assert embed_for('https://example.com/video/abc12345') is None
    assert embed_for('https://twitter.com/i/status/123') is None


def test_malformed_and_empty_are_none():
    assert embed_for('') is None
    assert embed_for(None) is None
    assert embed_for('not a url') is None
    assert embed_for('ftp://youtube.com/watch?v=dQw4w9WgXcQ') is None


def test_invalid_id_is_none():
    assert embed_for('https://www.youtube.com/watch?v=short') is None   # too short
    assert embed_for('https://youtu.be/') is None
    assert embed_for('https://www.youtube.com/watch') is None           # no v param
