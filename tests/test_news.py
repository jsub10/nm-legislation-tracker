"""The news search, against pages shaped like the outlets' real ones. Headlines and bill numbers are from 2026."""
import datetime as dt

import pytest

from nmleg import __main__ as app, bulletin as B, masterlist, news as N, store
from nmleg.times import MT

NOW = dt.datetime(2026, 1, 30, 19, tzinfo=MT)
MAP = '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:news="http://www.google.com/schemas/sitemap-news/0.9">{}</urlset>'
FEED = '<rss xmlns:content="http://purl.org/rss/1.0/modules/content/"><channel>{}</channel></rss>'
ROUNDUP = "https://www.santafenewmexican.com/news/legislature/legislative-roundup-jan-30-2026/article_0a5b.html"


def item(url, title, when="2026-01-30T17:00:00-07:00", words=""):
    return f"<url><loc>{url}</loc><news:news><news:publication><news:name>x</news:name></news:publication><news:publication_date>{when}</news:publication_date><news:title>{title}</news:title><news:keywords>{words}</news:keywords></news:news></url>"


def post(url, title, text, when="Thu, 29 Jan 2026 23:49:18 +0000"):
    return f"<item><title>{title}</title><link>{url}</link><pubDate>{when}</pubDate><content:encoded><![CDATA[<p>{text}</p>]]></content:encoded></item>"


WEB = {
    N.SOURCE_FEED: FEED.format(
        post("https://sourcenm.com/2026/01/29/math/", "New Mexico Senate unanimously advances K-12 math and literacy bills", "<b>Senate Bills&nbsp;29 and 37</b> passed.")
        + post("https://sourcenm.com/2026/01/29/repub/x/", "Congress acts", "Senate Bill 29 would")),
    N.SFNM_SITEMAPS + "news.xml": MAP.format(item(ROUNDUP, "Legislative roundup, Jan. 30, 2026") + item("https://www.santafenewmexican.com/news/local_news/snow/article_1.html", "Snow")),
    ROUNDUP: '<html><meta property="og:title" content="Legislative roundup"><p>SB 8 in a menu</p><div itemprop="articleBody"><div><p>Senate Bill 66 got</p></div><p>more. Senate Bill 40.</p></div><p>SB 12 elsewhere</p></html>',
    N.ABQJ_NEWS: MAP.format(item("https://www.abqjournal.com/news/reading-and-math-bills-clear-senate/2971280", "Reading and math bills clear Senate", "2026-01-31T04:00:00+01:00")
                            + "<url><loc>https://www.abqjournal.com/news/old/1</loc></url>"),
    N.ABQJ_INDEX: "<loc>https://www.abqjournal.com/sitemap?start=1&amp;lab_opts=pagingEnd:2&amp;pageType=article</loc><loc>https://www.abqjournal.com/sitemap?start=3&amp;pageType=article</loc>",
    "https://www.abqjournal.com/sitemap?start=3&pageType=article": MAP.format("<url><loc>https://www.abqjournal.com/news/uranium-mine-cleanup-advances/77</loc><lastmod>2026-01-28T04:25+01:00</lastmod></url>"),
}


def web(broken=(), asked=None):
    def get(url):
        if asked is not None:
            asked.append(url)
        if any(b in url for b in broken):
            return None, "failed: HTTP 429"
        return (WEB[url], "read") if url in WEB else (FEED.format(""), "read") if url.startswith(N.SOURCE_FEED) else (None, "not posted")
    return get


@pytest.fixture
def run(tmp_path, monkeypatch):
    path = tmp_path / "list.csv"
    path.write_text(",".join(masterlist.COLUMNS) + '\nSB29,support,Better math teaching,,,,,,math\nSB66,support,Uranium mine cleanup,,,,,,\nSB12,oppose,Physician tax credit,,,,,,\n')
    db = store.connect(":memory:")

    def go(broken=(), now=NOW, asked=None, limit=N.MAX_PAGES):
        get = web(broken, asked)
        collect, pages = N.collect, N.open_pages
        with monkeypatch.context() as m:
            m.setattr(app.news, "collect", lambda *a: collect(*a, get=get, pause=0))
            m.setattr(app.news, "open_pages", lambda s, **k: pages(s, get=get, pause=0, limit=limit))
            app.check_news(db, now, path)
        entries, _ = masterlist.read(path)
        return db, entries, *N.match(entries, store.stories(db), now)
    return go


@pytest.mark.parametrize("text,bills", [
    ("Senate Bills 29 and 37", {"SB29", "SB37"}), ("House Bills 9, 10, and 72 passed", {"HB9", "HB10", "HB72"}), ("(SB29) and S.B. 30; HB 2", {"SB29", "SB30", "HB2"}),
    ("House Joint Resolution 4, or HJR 4", {"HJR4"}), ("Senate Memorial 7", {"SM7"}), ("Senate Bill 29, 34 members voted", {"SB29"}),
    ("U.S. Senate Bill 29", set()), ("H.R. 1 in Congress", set()), ("SB 290", {"SB290"}), ("the USB 3 port, SB 2026", set())])
def test_reading_bill_numbers(text, bills):
    assert N.mentions(text) == bills


def test_a_full_check(run):
    db, entries, sure, maybe = run()
    titles = lambda group: [s["title"] for s in group]
    assert titles(sure["SB29"]) == ["New Mexico Senate unanimously advances K-12 math and literacy bills"]
    assert titles(sure["SB66"]) == ["Legislative roundup, Jan. 30, 2026"] and sure["SB66"][0]["date"] == "2026-01-30"
    assert sure["SB12"] == maybe["SB12"] == []                     # menus and national reprints do not count
    assert titles(maybe["SB29"]) == ["Reading and math bills clear Senate"] and maybe["SB29"][0]["date"] == "2026-01-30"
    assert titles(maybe["SB66"]) == ["Uranium mine cleanup advances"]   # archive list: no headline, so editors look first
    assert not any(s["outlet"] == N.SOURCE and "repub" in s["url"] for s in store.stories(db))


def test_each_story_is_opened_and_each_bill_searched_once(run):
    run()
    asked = []
    run(asked=asked, now=NOW + dt.timedelta(hours=11))
    assert ROUNDUP not in asked and asked == [N.SOURCE_FEED, N.SFNM_SITEMAPS + "news.xml", N.ABQJ_NEWS]


def test_a_gap_is_filled_from_the_archives(run):
    run()
    asked = []
    run(asked=asked, now=NOW + dt.timedelta(days=4))
    assert [u for u in asked if "date=" in u][0].endswith("date=2026-01-30") and N.ABQJ_INDEX in asked


def test_a_refused_page_is_reported_and_tried_again(run):
    db, _, sure, _ = run(broken=["article_0a5b"])
    assert sure["SB66"] == [] and "not opened" in store.load(db, "news_status", {})[N.SFNM]
    assert run()[2]["SB66"]


def test_an_outlet_that_fails_never_reads_as_no_news(run):
    db, entries, *_ = run(broken=["sourcenm"])
    assert store.load(db, "news_status", {})[N.SOURCE].startswith("failed")
    lines = B.coverage(entries["SB12"], NOW, [N.SOURCE])
    assert "could not be fully checked" in lines[1] and "nothing found" in lines[0]
    assert not store.load(db, "news_searched", [])                 # so the search happens next time


def test_a_changed_format_is_a_failure():
    assert N.attempt("x", "u", N.read_feed, lambda u: ("<html><p>Just a moment", "read"))[1].startswith("failed")
    assert N.attempt("x", "u", N.read_feed, lambda u: ("<html></html>", "read"))[1].startswith("failed")


def test_other_years_do_not_match(run):
    _, entries, *_ = run()
    old = N.story(N.SOURCE, "https://sourcenm.com/2023/04/05/a/", "Governor signs", "2023-04-05", "Senate Bill 29")
    assert N.match(entries, [old], NOW)[0]["SB29"] == []


def test_editors_stay_in_charge(run):
    _, entries, sure, maybe = run()
    url = sure["SB29"][0]["url"]
    e = entries["SB29"]
    assert [l["url"] for l in N.with_news(entries, sure)["SB29"]["links"]] == [url]
    assert N.with_news({"SB29": {**e, "skip": [url]}}, sure)["SB29"]["links"] == []
    mine = {"title": "Ours", "url": "https://sourcenm.com/briefs/math/", "date": "2026-01-29"}
    assert N.with_news({"SB29": {**e, "links": [mine]}}, sure)["SB29"]["links"] == [mine]
    text = "\n".join(N.to_check(entries, maybe))
    assert "Reading and math bills clear Senate (2026-01-30) https://" in text
    assert masterlist.web_links(text.splitlines()[0].split("possible story. ")[1])[0]["date"] == "2026-01-30"


@pytest.mark.parametrize("words,headline,hit", [
    ("road bond", "Committee advances $1.5B road bonding package", True), ("rural library", "Funding for rural and tribal libraries", True),
    ("ice", "Lawmakers object to price rules", False), ("road bond\nhighway", "Highways need work", True), ("road bond", "Road crews out", False),
    ("math", "Matheson: Central New Mexico's surge", False)])
def test_headline_words(words, headline, hit):
    assert N.resembles(headline, {"news_words": words, "short_title": ""}) == hit


def test_unopened_stories_are_never_hidden(run):
    db, *_ = run(limit=0)
    assert "1 still to open" in store.load(db, "news_status", {})[N.SFNM]
    db, _, sure, _ = run()
    assert sure["SB66"] and store.load(db, "news_status", {})[N.SFNM] == "read"


def test_the_season():
    assert N.season(2026) == ("2026-01-01", "2026-03-11") and N.season(2027) == ("2027-01-01", "2027-04-09")


def test_lookalikes_count_only_while_bills_are_being_decided(run):
    _, entries, *_ = run()
    after = [N.story(N.ABQJ, f"https://www.abqjournal.com/x/{d}", "Uranium mine cleanup news", d) for d in ("2026-02-10", "2026-09-05")]
    named = N.story(N.SOURCE, "https://sourcenm.com/2026/06/09/r/", "Later", "2026-06-09", "Senate Bill 66")
    sure, maybe = N.match(entries, after + [named], dt.datetime(2026, 12, 22, 18, tzinfo=MT))
    assert [s["date"] for s in maybe["SB66"]] == ["2026-02-10"] and sure["SB66"] == [named]
