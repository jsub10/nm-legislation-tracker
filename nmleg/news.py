"""News stories about tracked bills from the three outlets Land of Action always checks.

What each outlet allows decides how it is read:
  Source New Mexico     its public feed carries the full text, and can be searched for one bill
  Santa Fe New Mexican  its news sitemap lists new stories; stories about the Legislature are opened once
  Albuquerque Journal   its news sitemap only. It bars automated searches and text mining, so headlines are all we read

A story that names the bill's number is a match and goes in the bulletin. A headline that only shares the bill's
words is a possible match and goes to the editors. We keep links, headlines and bill numbers, never story text.
"""
import datetime as dt
import email.utils
import html
import html.parser
import re
import time
import urllib.parse
import xml.etree.ElementTree as ET

from . import fetch
from .times import MT

SFNM, SOURCE, ABQJ = "Santa Fe New Mexican", "Source New Mexico", "Albuquerque Journal"
OUTLETS = ((SFNM, "santafenewmexican.com"), (SOURCE, "sourcenm.com"), (ABQJ, "abqjournal.com"))
SFNM_SITEMAPS = "https://www.santafenewmexican.com/tncms/sitemap/"
SOURCE_FEED = "https://sourcenm.com/feed/"
ABQJ_NEWS = "https://www.abqjournal.com/news?lab_viewport=newssitemap"
ABQJ_INDEX = "https://www.abqjournal.com/sitemapindex.xml"
MAX_PAGES, MAX_DAYS, PAUSE = 40, 60, 1.0     # per run; seconds between pages
# The news sitemaps reach back about two days. After a longer gap we read the outlets' archive lists.
GAP = dt.timedelta(hours=36)

KINDS = {"Bill": "B", "Joint Resolution": "JR", "Joint Memorial": "JM", "Memorial": "M", "Resolution": "R", "Concurrent Resolution": "CR"}
LONG = re.compile(r"(?<!U\.S\. )(?<!US )\b(House|Senate) (Bill|Joint Resolution|Joint Memorial|Memorial|Resolution|Concurrent Resolution)(?: (\d+)|s (\d+(?:(?:, and |, | and | & |/)\d+)*))\b")
SHORT = re.compile(r"\b([HS])\.?(B|JR|JM|M)\.? ?(\d{1,3})\b")   # not HR: that is usually a bill in Congress
SMALL = set("a an and act bill bills better for fund in new of on state the to with work".split())


# ---- reading text ----

def mentions(text):
    """Bill numbers named in a text: 'Senate Bills 29 and 37', 'SB 29' -> {'SB29', 'SB37'}."""
    text = re.sub(r"\s+", " ", html.unescape(text or ""))
    out = {f"{c}{k}{int(n)}" for c, k, n in SHORT.findall(text)}
    for chamber, kind, one, many in LONG.findall(text):
        out |= {f"{chamber[0]}{KINDS[kind]}{int(n)}" for n in re.findall(r"\d+", one or many)}
    return out


def strip(markup):
    return re.sub(r"<[^>]+>", " ", markup or "")


def stem(word):
    return word[:-3] + "y" if word.endswith("ies") else word[:-1] if word.endswith("s") and not word.endswith("ss") else word


def words(text):
    return [stem(w) for w in re.findall(r"[a-z0-9]+", html.unescape(text or "").lower())]


def phrases(entry):
    """The editors' news words, or the short title without its filler words."""
    given = [words(p) for p in re.split(r"[\n|]", entry.get("news_words") or "")]
    given = [p for p in given if p]
    title = [w for w in words(entry["short_title"]) if w not in SMALL]
    return given or ([title] if len(title) > 1 else [])


def resembles(headline, entry):
    """Every word of one phrase is in the headline. A longer word may have a short ending: bond, bonding, but not math, Matheson."""
    have = words(headline)
    found = lambda w: any(h == w or len(w) > 3 and h.startswith(w) and len(h) - len(w) <= 3 for h in have)
    return any(all(map(found, p)) for p in phrases(entry))


def key(url):
    """A story's own id, the last part of its address. It survives a changed section or tracking tail."""
    return urllib.parse.urlsplit(url).path.rstrip("/").rsplit("/", 1)[-1]


def slug_title(url):
    """Archive lists carry no headlines; the address holds most of one."""
    parts = urllib.parse.urlsplit(url).path.strip("/").split("/")
    slug = next((p for p in reversed(parts) if "-" in p and not p.startswith("article_")), parts[-1])
    return slug.replace("-", " ").capitalize()


class Page(html.parser.HTMLParser):
    """Headline and article text of a story page, leaving out menus and links to other stories."""
    def __init__(self):
        super().__init__()
        self.title, self.body, self.depth, self.tag = "", [], 0, None

    def handle_starttag(self, tag, attrs):
        at = dict(attrs)
        if tag == "meta" and at.get("property") == "og:title":
            self.title = at.get("content") or ""
        if self.depth and tag == self.tag:
            self.depth += 1
        elif not self.depth and at.get("itemprop") == "articleBody":
            self.depth, self.tag = 1, tag

    def handle_endtag(self, tag):
        if self.depth and tag == self.tag:
            self.depth -= 1

    def handle_data(self, data):
        if self.depth:
            self.body.append(data)


def read_page(markup):
    """-> (headline, article text or None if the page has no recognizable article)."""
    p = Page()
    p.feed(markup)
    return p.title, " ".join(p.body) or None


# ---- reading lists of stories ----

def story(outlet, url, title, day, text="", archive=False, legislature=False):
    return {"outlet": outlet, "url": url, "title": html.unescape(title or "").strip(), "date": day, "archive": archive,
            "bills": sorted(mentions(f"{title} {text}")), "law": legislature, "opened": not (outlet == SFNM and legislature)}


def local_day(when):
    return when.astimezone(MT).date().isoformat()


def leaf(node, name):
    """Text of the first element with this local name, whatever its namespace."""
    return next(((n.text or "").strip() for n in node.iter() if n.tag.rsplit("}", 1)[-1] == name), "")


def root(xml, name):
    """The page's top element, or an error if it is some other kind of page."""
    top = ET.fromstring(xml)
    if top.tag.rsplit("}", 1)[-1] != name:
        raise ValueError(f"expected {name}, got {top.tag}")
    return top


def read_sitemap(xml, outlet, day=None):
    """A news sitemap (headlines, dates) or an archive list, which has neither. `day` is the date of a one-day list."""
    out = []
    for u in root(xml, "urlset"):
        url, title, when = leaf(u, "loc"), leaf(u, "title"), leaf(u, "publication_date")
        stamp = when or leaf(u, "lastmod")
        if not url or not (day or stamp):
            continue
        law = "/legislature/" in url or "legislature" in leaf(u, "keywords").lower()
        out.append(story(outlet, url, title or slug_title(url), day or local_day(dt.datetime.fromisoformat(stamp)),
                         archive=not title, legislature=law))
    return out


def read_feed(xml):
    """Source New Mexico's feed. Reprinted national stories are left out: their bills are not ours."""
    out = []
    for i in root(xml, "rss").iter("item"):
        url = leaf(i, "link")
        if url and "/repub/" not in url:
            out.append(story(SOURCE, url, leaf(i, "title"), local_day(email.utils.parsedate_to_datetime(leaf(i, "pubDate"))), strip(leaf(i, "encoded"))))
    return out


# ---- collecting ----

def attempt(outlet, url, parse, get):
    """-> (stories, status). A page we cannot parse is a failure, not an empty day."""
    text, status = get(url)
    if text is None:
        return [], status
    try:
        return parse(text), "read"
    except (ET.ParseError, ValueError, TypeError) as e:
        return [], f"failed: unexpected format ({e})"


def long_name(bill):
    chamber, kind, n = re.fullmatch(r"([HS])([A-Z]+)(\d+)", bill).groups()
    return f"{'House' if chamber == 'H' else 'Senate'} {next(k for k, v in KINDS.items() if v == kind)} {n}"


def collect(now, last_ok, added, since=None, get=fetch.text, pause=PAUSE):
    """Read all three outlets. last_ok: {outlet: last good read}; added: bills not searched for before.
    -> (stories, {outlet: status}, bills searched)."""
    def start(outlet):
        """First missed day, when the news sitemap no longer covers the time since the last good read."""
        last = last_ok.get(outlet)
        if since:
            return since
        return dt.datetime.fromisoformat(last).date() if last and now - dt.datetime.fromisoformat(last) > GAP else None

    found, status = [], {}
    new, status[SOURCE] = attempt(SOURCE, SOURCE_FEED, read_feed, get)
    found += new
    searched = []
    # The feed holds only recent stories, so a bill new to the list, or a long gap, needs one search.
    for b in added:
        if status[SOURCE] != "read":
            break
        time.sleep(pause)
        new, s = attempt(SOURCE, f"{SOURCE_FEED}?{urllib.parse.urlencode({'s': chr(34) + long_name(b) + chr(34)})}", read_feed, get)
        found += new
        if s == "read":
            searched.append(b)

    new, status[SFNM] = attempt(SFNM, SFNM_SITEMAPS + "news.xml", lambda x: read_sitemap(x, SFNM), get)
    found += new
    first = start(SFNM)
    if first and status[SFNM] == "read":
        for n in range(min((now.date() - first).days, MAX_DAYS) + 1):
            day = (first + dt.timedelta(n)).isoformat()
            time.sleep(pause)
            new, s = attempt(SFNM, f"{SFNM_SITEMAPS}editorial.xml?date={day}", lambda x: read_sitemap(x, SFNM, day), get)
            found += [x for x in new if x["law"]]
            if s.startswith("failed"):
                status[SFNM] = f"partly read: {day} {s}"
                break

    new, status[ABQJ] = attempt(ABQJ, ABQJ_NEWS, lambda x: read_sitemap(x, ABQJ), get)
    found += [s for s in new if not s["archive"]]
    if (start(ABQJ) or added) and status[ABQJ] == "read":
        index, _ = get(ABQJ_INDEX)
        latest = next((html.unescape(u) for u in re.findall(r"<loc>(.*?)</loc>", index or "") if "pageType=article" in u and "pagingEnd" not in u), None)
        if latest:
            found += attempt(ABQJ, latest, lambda x: read_sitemap(x, ABQJ), get)[0]
    # The first copy of a story wins: news lists carry real headlines and come before archives.
    return list({key(s["url"]): s for s in reversed(found)}.values())[::-1], status, searched


def open_pages(stories, get=fetch.text, pause=PAUSE, limit=MAX_PAGES):
    """Read each unread Santa Fe New Mexican story about the Legislature once. Newest first.
    -> (updated stories, problem or None). limit: None opens them all."""
    waiting, out = sorted((s for s in stories if not s["opened"]), key=lambda s: s["date"], reverse=True), []
    for s in waiting[:limit]:
        time.sleep(pause)
        markup, status = get(s["url"])
        if markup is None and status != "not posted":
            return out, status                      # refused or offline: stop asking, try again next run
        title, text = read_page(markup or "")
        out.append({**s, "title": html.unescape(title) if s["archive"] and title else s["title"], "opened": True,
                    "archive": s["archive"] and not title, "bills": sorted(set(s["bills"]) | mentions(text))})
    left = len(waiting) - len(out)
    return out, f"{left} still to open next time" if left else None


# ---- matching ----

def season(year):
    """January 1 through the last day the governor can act. Sessions open on the third Tuesday of January and run
    60 days in odd years and 30 in even ones; the governor then has 20 days."""
    opens = next(d for d in (dt.date(year, 1, n) for n in range(15, 22)) if d.weekday() == 1)
    return dt.date(year, 1, 1).isoformat(), (opens + dt.timedelta((60 if year % 2 else 30) + 20)).isoformat()


def match(entries, stories, now):
    """-> ({bill: stories naming it}, {bill: stories whose headline resembles it}). This year's stories only,
    because bill numbers start over every year. A resemblance counts only while the bills are being decided:
    a story about uranium in September is not about a bill that died in February."""
    (first, decided), last = season(now.year), now.date().isoformat()
    sure, maybe = {b: [] for b in entries}, {b: [] for b in entries}
    for s in sorted(stories, key=lambda s: s["date"], reverse=True):
        if not first <= s["date"] <= last:
            continue
        for b, e in entries.items():
            # An archive entry has no real headline or publication date, so an editor looks at it first.
            if b in s["bills"] and not s["archive"]:
                sure[b].append(s)
            elif b in s["bills"] or s["date"] <= decided and resembles(s["title"], e):
                maybe[b].append(s)
    return sure, maybe


def keep(entries, stories):
    """Only what the tracker needs: stories that name a bill, resemble a tracked one, or were already opened."""
    return [s for s in stories if s["bills"] or s["law"] and s["outlet"] == SFNM or any(resembles(s["title"], e) for e in entries.values())]


def with_news(entries, sure):
    """Add matched stories to each entry's links. The editors' own links come first, and 'skip' links stay out."""
    out = {}
    for b, e in entries.items():
        mine = {key(l["url"]) for l in e["links"]} | {key(u) for u in e.get("skip", ())}
        out[b] = {**e, "links": e["links"] + [{"title": s["title"], "url": s["url"], "date": s["date"]} for s in sure.get(b, []) if key(s["url"]) not in mine]}
    return out


def to_check(entries, maybe, limit=5):
    """Possible stories for the editors, newest first, ready to paste into the links column."""
    out = []
    for b, stories in maybe.items():
        mine = {key(l["url"]) for l in entries[b]["links"]} | {key(u) for u in entries[b].get("skip", ())}
        out += [f"{b}: possible story. {s['title']} ({s['date']}) {s['url']}" for s in [s for s in stories if key(s["url"]) not in mine][:limit]]
    return out + (["To use a possible story, paste it into the links column from the headline on. To dismiss it, add: skip https://..."] if out else [])
