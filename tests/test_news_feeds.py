import datetime as dt

from nuntius.sources import news_feeds as nf

RSS2 = b"""<?xml version="1.0"?><rss version="2.0"><channel><title>X</title>
<item><title>Old story</title><link>https://ex.com/old</link><pubDate>Mon, 14 Dec 2026 10:00:00 GMT</pubDate></item>
<item><title>New &amp; fresh</title><link>https://ex.com/new</link><pubDate>Mon, 21 Dec 2026 03:00:00 -0300</pubDate>
<description>&lt;p&gt;Short   summary&lt;/p&gt;</description></item>
</channel></rss>"""

RDF = b"""<?xml version="1.0"?><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"
 xmlns="http://purl.org/rss/1.0/" xmlns:dc="http://purl.org/dc/elements/1.1/">
<item><title>DW story</title><link>https://dw.com/a</link><dc:date>2026-12-21T05:00:00Z</dc:date></item></rdf:RDF>"""

ATOM = b"""<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom">
<entry><title>Atom story</title><link href="https://ex.com/atom"/><updated>2026-12-21T04:00:00Z</updated></entry></feed>"""


def test_rss2_parse_and_window():
    items = nf.parse_feed(RSS2)
    assert [i["title"] for i in items] == ["Old story", "New & fresh"]
    assert items[1]["summary"] == "Short summary"
    since = dt.datetime(2026, 12, 20, 6, tzinfo=dt.timezone.utc)
    assert [i["url"] for i in nf.recent(items, since, 10)] == ["https://ex.com/new"]


def test_rdf_and_atom():
    assert nf.parse_feed(RDF)[0] == {"title": "DW story", "url": "https://dw.com/a",
                                     "published": "2026-12-21T05:00:00+00:00", "summary": ""}
    assert nf.parse_feed(ATOM)[0]["url"] == "https://ex.com/atom"


def test_article_text_keeps_body_paragraphs():
    page = """<html><head><title>T</title><meta property="og:site_name" content="Paper"></head><body>
    <nav><p>Home and all the other menu links that are long enough to count</p></nav>
    <article><p>The first real paragraph of the story, long enough to keep.</p><p>Share</p>
    <p>A second paragraph with more facts from the reporter on the scene.</p></article>
    <script>var p = "<p>nope</p>";</script></body></html>"""
    a = nf.article_text(page)
    assert a["site"] == "Paper"
    assert a["paragraphs"] == ["The first real paragraph of the story, long enough to keep.",
                               "A second paragraph with more facts from the reporter on the scene."]


def test_feed_errors_do_not_stop_the_run(monkeypatch):
    class Boom:
        headers = {}
        def get(self, *a, **k):
            raise OSError("blocked")
    monkeypatch.setattr(nf.requests, "Session", Boom)
    out = nf.read_feeds([{"name": "A", "url": "https://a/rss"}], dt.datetime.now(dt.timezone.utc))
    assert out[0]["items"] == [] and "blocked" in out[0]["error"]


def test_feed_hours_overrides_window(monkeypatch):
    class R:
        content = ATOM
        def raise_for_status(self):
            pass
    class S:
        headers = {}
        def get(self, *a, **k):
            return R()
    monkeypatch.setattr(nf.requests, "Session", S)
    now = dt.datetime(2026, 12, 25, 12, tzinfo=dt.timezone.utc)
    since = now - dt.timedelta(hours=30)
    out = nf.read_feeds([{"name": "Daily", "url": "u"}, {"name": "Weekly", "url": "u", "hours": 168}], since, now=now)
    assert out[0]["items"] == [] and out[1]["items"][0]["title"] == "Atom story"
