from __future__ import annotations

import re
from datetime import date
from html import unescape
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

BASE_URL = "https://aniworld.to"
# AniWorld moved series pages from /anime/stream/<slug> to /anime/<slug> in late 2026.
# Both layouts are accepted; stored URLs keep the /anime/stream/<slug> form, which
# still redirects, so existing databases and MediaForge links stay valid.
_SERIES_RE = re.compile(r"^/anime/(?:stream/)?(?!stream(?:[/?#]|$))([^/?#]+)(?:[/?#]|$)", re.I)
_EPISODE_RE = re.compile(
    r"^/anime/(?:stream/)?(?!stream/)([^/?#]+)/staffel-(\d+)/episode-(\d+)(?:[/?#]|$)", re.I
)
_DATE_RE = re.compile(r"(?:[A-ZÄÖÜa-zäöü]{2,3},\s*)?(\d{1,2})\.(\d{1,2})\.(\d{4})")


def _clean(value: str | None) -> str:
    return re.sub(r"\s+", " ", unescape(value or "")).strip()


def slug_from_url(value: str) -> str | None:
    match = _SERIES_RE.match(urlparse(value).path)
    return match.group(1) if match else None


def series_url(slug: str, base_url: str = BASE_URL) -> str:
    return f"{base_url.rstrip('/')}/anime/stream/{slug}"


class _CatalogueParser(HTMLParser):
    def __init__(self, base_url: str):
        super().__init__(convert_charrefs=True)
        self.base_url = base_url
        self.entries: dict[str, dict] = {}
        self.depth = 0
        self.genre_depth: int | None = None
        self.current_genre = ""
        self.in_h3 = False
        self.h3_text: list[str] = []
        self.anchor: dict | None = None
        self.item_aliases: list[str] = []
        self.in_series_list = False

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        classes = set((values.get("class") or "").split())
        if tag == "div":
            self.depth += 1
            if self.genre_depth is None and "genre" in classes:
                self.genre_depth = self.depth
                self.current_genre = ""
        elif tag == "h3":
            # Old layout: <div class="genre"><h3>..</h3><ul>..</ul></div>.
            # New layout: <div><h3>..</h3></div><ul class="series-list">..</ul>.
            self.in_h3 = True
            self.h3_text = []
        elif tag == "ul" and "series-list" in classes:
            self.in_series_list = True
        elif tag == "li":
            self.item_aliases = [
                _clean(part) for part in (values.get("data-search") or "").split(",") if _clean(part)
            ]
        elif tag == "a":
            href = values.get("href") or ""
            match = _SERIES_RE.match(urlparse(href).path)
            if match and (self.genre_depth is not None or self.in_series_list or "/stream/" in href):
                self.anchor = {
                    "slug": match.group(1),
                    "href": href,
                    "text": [],
                    "aliases": [
                        _clean(part)
                        for part in (values.get("data-alternative-title") or "").split(",")
                        if _clean(part)
                    ] + self.item_aliases,
                }

    def handle_data(self, data):
        if self.in_h3:
            self.h3_text.append(data)
        if self.anchor is not None:
            self.anchor["text"].append(data)

    def handle_endtag(self, tag):
        if tag == "h3" and self.in_h3:
            heading = _clean("".join(self.h3_text))
            # Alphabet groups ("A", "#") are not genres.
            self.current_genre = heading if len(heading) > 1 else ""
            self.in_h3 = False
        elif tag == "ul" and self.in_series_list:
            self.in_series_list = False
        elif tag == "li":
            self.item_aliases = []
        elif tag == "a" and self.anchor is not None:
            title = _clean("".join(self.anchor["text"]))
            slug = self.anchor["slug"]
            if title:
                row = self.entries.setdefault(
                    slug,
                    {
                        "slug": slug,
                        "title": title,
                        "aliases": [],
                        "genres": [],
                        "url": series_url(slug, self.base_url),
                    },
                )
                if not row["title"]:
                    row["title"] = title
                aliases = [a for a in self.anchor["aliases"] if a.casefold() != title.casefold()]
                row["aliases"] = list(dict.fromkeys(row["aliases"] + aliases))
                if self.current_genre and self.current_genre not in row["genres"]:
                    row["genres"].append(self.current_genre)
            self.anchor = None
        elif tag == "div":
            if self.genre_depth == self.depth:
                self.genre_depth = None
                self.current_genre = ""
            self.depth = max(0, self.depth - 1)


def parse_catalogue(html: str, base_url: str = BASE_URL) -> list[dict]:
    parser = _CatalogueParser(base_url)
    parser.feed(html or "")
    return sorted(parser.entries.values(), key=lambda row: row["title"].casefold())


def merge_catalogues(*catalogues: list[dict]) -> list[dict]:
    merged: dict[str, dict] = {}
    for catalogue in catalogues:
        for item in catalogue:
            existing = merged.get(item["slug"])
            if not existing:
                merged[item["slug"]] = {
                    **item,
                    "aliases": list(item.get("aliases") or []),
                    "genres": list(item.get("genres") or []),
                }
                continue
            existing["title"] = item.get("title") or existing["title"]
            existing["url"] = item.get("url") or existing["url"]
            existing["aliases"] = list(
                dict.fromkeys(existing["aliases"] + list(item.get("aliases") or []))
            )
            existing["genres"] = list(
                dict.fromkeys(existing["genres"] + list(item.get("genres") or []))
            )
    return sorted(merged.values(), key=lambda row: row["title"].casefold())


class _ReleaseParser(HTMLParser):
    """Recent-episodes rows.

    Old layout: ``<div class="col-md-12">`` with a ``german.svg`` flag image.
    New layout: ``<tr data-kind="dub|sub">`` with a "Deutsch · Synchron" label.
    """

    def __init__(self, base_url: str):
        super().__init__(convert_charrefs=True)
        self.base_url = base_url
        self.depth = 0
        self.row_depth: int | None = None
        self.rows: list[dict] = []
        self.row: dict | None = None
        self.row_tag = ""
        self.in_h2 = False
        self.h2: list[str] = []
        self.in_strong = False
        self.in_anchor = False

    def _open_row(self, tag):
        self.row_tag = tag
        self.row = {"href": "", "title": [], "anchor": [], "text": [], "german": False}

    def _close_row(self):
        if self.row is not None:
            self.rows.append(self.row)
        self.row = None
        self.row_depth = None
        self.row_tag = ""
        self.in_strong = False
        self.in_anchor = False

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        classes = set((values.get("class") or "").split())
        if tag == "div":
            self.depth += 1
            if self.row is None and "col-md-12" in classes:
                self.row_depth = self.depth
                self._open_row("div")
        elif tag == "tr" and values.get("data-kind") is not None:
            if self.row is not None:
                self._close_row()
            self._open_row("tr")
        elif tag == "h2":
            self.in_h2 = True
            self.h2 = []
        if self.row is None:
            return
        if tag == "a":
            href = values.get("href") or ""
            if _EPISODE_RE.match(urlparse(href).path):
                self.row["href"] = href
                self.in_anchor = True
        elif tag == "img" and "flag" in classes:
            source = values.get("data-src") or values.get("src") or ""
            if re.search(r"/german\.svg(?:[?#].*)?$", source, re.I):
                self.row["german"] = True
        elif "track-lang-compact" in classes:
            label = _clean(values.get("aria-label")).casefold()
            if label.startswith("deutsch") and "synchron" in label:
                self.row["german"] = True
        elif tag == "strong":
            self.in_strong = True

    def handle_data(self, data):
        if self.in_h2:
            self.h2.append(data)
        if self.row is None:
            return
        self.row["text"].append(data)
        if self.in_strong:
            self.row["title"].append(data)
        if self.in_anchor:
            self.row["anchor"].append(data)

    def handle_endtag(self, tag):
        if tag == "h2":
            self.in_h2 = False
        elif tag == "strong":
            self.in_strong = False
        elif tag == "a":
            self.in_anchor = False
        elif tag == "tr" and self.row_tag == "tr":
            self._close_row()
        elif tag == "div":
            if self.row_tag == "div" and self.row_depth == self.depth:
                self._close_row()
            self.depth = max(0, self.depth - 1)

    def close(self):
        super().close()
        if self.row is not None:
            self._close_row()


def _parse_date(value: str) -> str | None:
    match = _DATE_RE.search(value)
    if not match:
        return None
    day, month, year = map(int, match.groups())
    try:
        return date(year, month, day).isoformat()
    except ValueError:
        return None


def parse_german_releases(html: str, base_url: str = BASE_URL) -> list[dict]:
    parser = _ReleaseParser(base_url)
    parser.feed(html or "")
    parser.close()
    declared_match = re.search(r"(\d+)\s+neuesten Episoden", _clean("".join(parser.h2)), re.I)
    declared = int(declared_match.group(1)) if declared_match else 0
    rows = [row for row in parser.rows if row["href"]]
    if declared_match and (declared < 20 or len(rows) < int(declared * 0.8)):
        raise ValueError("recent episodes page returned too few entries")
    if not declared_match and len(rows) < 20:
        raise ValueError("recent episodes page returned too few entries")

    newest: dict[str, dict] = {}
    for row in rows:
        if not row["german"]:
            continue
        path = urlparse(row["href"]).path
        match = _EPISODE_RE.match(path)
        released_on = _parse_date(_clean("".join(row["text"])))
        title = _clean("".join(row["title"])) or _clean("".join(row["anchor"]))
        if not match or not released_on or not title:
            continue
        item = {
            "slug": match.group(1),
            "title": title,
            "season": int(match.group(2)),
            "episode": int(match.group(3)),
            "released_on": released_on,
            "episode_url": urljoin(base_url, row["href"]),
        }
        previous = newest.get(item["slug"])
        order = (item["released_on"], item["season"], item["episode"])
        old_order = (
            (previous["released_on"], previous["season"], previous["episode"])
            if previous
            else ("", -1, -1)
        )
        if order > old_order:
            newest[item["slug"]] = item
    return sorted(
        newest.values(),
        key=lambda item: (item["released_on"], item["season"], item["episode"]),
        reverse=True,
    )


# ---------------------------------------------------------------------------
# Series detail page
# ---------------------------------------------------------------------------

_TAG_RE = re.compile(r"<[^>]+>")
_LANGUAGE_GENRES = {"ger": "Ger", "gersub": "GerSub", "engsub": "EngSub"}


def _text(fragment: str | None) -> str:
    return _clean(_TAG_RE.sub(" ", fragment or ""))


def _block(html: str, marker: str, end_marker: str, limit: int = 20000) -> str:
    start = html.find(marker)
    if start == -1:
        return ""
    end = html.find(end_marker, start + len(marker))
    if end == -1 or end - start > limit:
        end = start + limit
    return html[start:end]


def _absolute(url: str, base_url: str) -> str:
    url = unescape(url or "").strip()
    if not url or url.startswith("data:"):
        return ""
    return urljoin(base_url.rstrip("/") + "/", url)


def _image_from_block(block: str) -> str:
    for tag in re.findall(r"<img\b[^>]*>", block, re.I | re.S):
        for attr in ("data-src", "src"):
            match = re.search(rf'\s{attr}="([^"]+)"', tag, re.I)
            if match and not match.group(1).strip().startswith("data:"):
                return match.group(1)
    return ""


def parse_poster_url(html: str, base_url: str = BASE_URL) -> str:
    html = html or ""
    raw = _image_from_block(_block(html, "series-hero__poster", "</picture>", 6000))
    if not raw:
        # Layout before the late-2026 relaunch.
        raw = _image_from_block(_block(html, 'class="seriesCoverBox"', "</div>", 4000))
    url = _absolute(raw, base_url)
    # The desktop variant is 1024 px wide; the 768 px tablet variant is plenty for
    # cards and the detail modal and is served from the same path scheme.
    return url.replace("/media/images/channel/desktop/", "/media/images/channel/tablet/", 1)


def _group_links(block: str, label: str) -> list[str]:
    match = re.search(
        rf"<strong[^>]*>\s*{label}\s*:?\s*</strong>(.*?)(?:</li>|<strong)", block, re.I | re.S
    )
    if not match:
        return []
    names = [_text(name) for name in re.findall(r"<a\b[^>]*>(.*?)</a>", match.group(1), re.S)]
    return list(dict.fromkeys(name for name in names if name))


def parse_series_detail(html: str, base_url: str = BASE_URL) -> dict:
    html = html or ""
    hero = _block(html, 'class="series-hero', 'class="series-hero__body', 60000)

    title = ""
    match = re.search(r"<h1\b[^>]*series-hero__title[^>]*>(.*?)</h1>", hero or html, re.I | re.S)
    if not match:
        match = re.search(r"<h1\b[^>]*itemprop=\"name\"[^>]*>(.*?)</h1>", html, re.I | re.S)
    if match:
        title = _text(match.group(1))
    if not title:
        og = re.search(r'<meta property="og:title" content="([^"]*)"', html, re.I)
        if og:
            title = re.sub(r"\s*(?:Staffel\s+\d+\s*)?\|\s*AniWorld.*$", "", _clean(og.group(1)), flags=re.I)

    meta_match = re.search(r'<p class="series-hero__meta">(.*?)</p>', hero, re.I | re.S)
    meta = meta_match.group(1) if meta_match else ""
    years = re.findall(r'href="(?:https?://[^"/]+)?/(?:animes/)?jahr/(\d{4})"', meta or hero)
    release_year = ""
    if years:
        release_year = years[0] if len(years) == 1 or years[-1] == years[0] else f"{years[0]}-{years[-1]}"

    age_rating = None
    fsk = re.search(r"FSK\s*(\d{1,2})\b", _text(meta)) or re.search(r'data-fsk="(\d{1,2})"', html)
    if fsk:
        age_rating = int(fsk.group(1))

    rating = ""
    likes = re.search(r'series-hero__likes[^>]*title="([^"]*)"', hero, re.I)
    if likes:
        percent = re.search(r"(\d{1,3})\s*%", unescape(likes.group(1)))
        if percent:
            rating = f"{percent.group(1)} %"

    genres: list[str] = []
    genre_block = _block(hero, 'class="series-hero__genres"', "</div>", 20000)
    for name in re.findall(r'<a\b[^>]*href="/genre/[^"]*"[^>]*>(.*?)</a>', genre_block, re.I | re.S):
        if _text(name):
            genres.append(_text(name))
    lang_block = _block(hero, 'class="series-hero__langs"', "</div>", 10000)
    for slug in re.findall(r'href="/genre/([a-z0-9-]+)"', lang_block, re.I):
        genres.append(_LANGUAGE_GENRES.get(slug.lower(), slug))

    description = ""
    desc = re.search(r"<span\b[^>]*data-desc-body[^>]*>(.*?)</span>", html, re.I | re.S)
    if desc:
        description = _text(desc.group(1))
    if not description:
        og = re.search(r'<meta property="og:description" content="([^"]*)"', html, re.I)
        if og:
            description = re.sub(r"^Schaue .*? online im Stream\.\s*", "", _clean(og.group(1)))

    extra = _block(html, "series-desc__extra", "</ul>", 40000)
    producer = _group_links(extra, "Produzent(?:en)?")
    country = _group_links(extra, "L(?:and|änder)")

    return {
        "title": title,
        "description": description,
        "poster_url": parse_poster_url(html, base_url),
        "release_year": release_year,
        "age_rating": age_rating,
        "rating": rating,
        "directors": _group_links(extra, "Regisseur(?:e)?"),
        "actors": _group_links(extra, "(?:Besetzung|Schauspieler)"),
        "producer": ", ".join(producer),
        "country": ", ".join(country),
        "genres": list(dict.fromkeys(genres)),
    }
