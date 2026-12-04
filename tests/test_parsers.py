import unittest

from anifilter_mediaforge.parsers import (
    merge_catalogues,
    parse_catalogue,
    parse_german_releases,
    parse_poster_url,
    parse_series_detail,
    slug_from_url,
)


def release_row(slug, stamp, flag="german", episode=1):
    return f"""<div class="col-md-12"><img class="flag" src="/public/img/{flag}.svg">
    <a href="/anime/stream/{slug}/staffel-1/episode-{episode}"><strong>{slug}</strong>
    <span class="elementFloatRight">{stamp}</span></a></div>"""


class ParserTests(unittest.TestCase):
    def test_catalogue_parses_genres_and_alphabet_entries(self):
        genre_html = """
        <div id="seriesContainer">
          <div class="genre"><h3>Harem</h3><ul>
            <li><a href="/anime/stream/show-a" data-alternative-title="Alias A">Show A</a></li>
          </ul></div>
          <div class="genre"><h3>Ger</h3><ul>
            <li><a href="/anime/stream/show-a">Show A</a></li>
          </ul></div>
        </div>"""
        alphabet_html = '<div id="seriesContainer"><li><a href="/anime/stream/show-b">Show B</a></li></div>'
        merged = merge_catalogues(parse_catalogue(genre_html), parse_catalogue(alphabet_html))
        self.assertEqual([row["slug"] for row in merged], ["show-a", "show-b"])
        show_a = next(row for row in merged if row["slug"] == "show-a")
        self.assertEqual(show_a["genres"], ["Harem", "Ger"])
        self.assertEqual(show_a["aliases"], ["Alias A"])

    def test_releases_keep_german_audio_and_newest_episode(self):
        filler = "".join(release_row(f"filler-{i}", "Mo, 24.08.2026", "japanese-english") for i in range(20))
        html = '<div class="pageTitle"><h2>22 neuesten Episoden</h2></div><div class="newEpisodeList"><div class="rows">' + filler
        html += release_row("german-show", "Di, 25.08.2026", episode=2)
        html += release_row("german-show", "Mi, 26.08.2026", episode=3) + "</div></div>"
        result = parse_german_releases(html)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["slug"], "german-show")
        self.assertEqual(result[0]["episode"], 3)
        self.assertEqual(result[0]["released_on"], "2026-08-26")

    def test_releases_reject_truncated_page(self):
        with self.assertRaisesRegex(ValueError, "too few"):
            parse_german_releases('<h2>150 neuesten Episoden</h2><div class="col-md-12"></div>')


    # --- AniWorld relaunch (late 2026) ---------------------------------------

    def test_slug_from_old_and_new_urls(self):
        self.assertEqual(slug_from_url("https://aniworld.to/anime/stream/show-a"), "show-a")
        self.assertEqual(slug_from_url("https://aniworld.to/anime/show-a"), "show-a")
        self.assertEqual(slug_from_url("/anime/show-a/staffel-2/episode-3"), "show-a")
        self.assertIsNone(slug_from_url("https://aniworld.to/anime/stream"))

    def test_catalogue_parses_new_layout(self):
        html = """
        <div class="dropdown"><a href="/anime/not-a-list-entry">Nav</a></div>
        <div class="background-1"><h3 class="h5">Harem</h3></div>
        <ul class="series-list small">
          <li class="series-item" data-search="show a alias a, alias b">
            <a href="/anime/show-a">Show A</a></li>
        </ul>
        <div class="background-1"><h3 class="h5">B</h3></div>
        <ul class="series-list small">
          <li class="series-item" data-search="show b"><a href="/anime/show-b">Show B</a></li>
        </ul>"""
        rows = parse_catalogue(html)
        self.assertEqual([row["slug"] for row in rows], ["show-a", "show-b"])
        self.assertEqual(rows[0]["genres"], ["Harem"])
        self.assertEqual(rows[0]["url"], "https://aniworld.to/anime/stream/show-a")
        self.assertIn("alias b", rows[0]["aliases"])
        self.assertEqual(rows[1]["genres"], [])

    def test_releases_parse_new_table_layout(self):
        def row(slug, kind, label, stamp, episode=1):
            return f"""<tr data-kind="{kind}"><td><span class="text-white">{stamp}</span></td>
            <td><a href="/anime/{slug}/staffel-1/episode-{episode}">{slug.title()}</a></td>
            <td><span class="track-lang-compact" role="group" aria-label="{label}">
            <span class="track-lang-compact__block"></span></span></td></tr>"""

        html = "<h1>Neue Episoden</h1><table>"
        html += "".join(row(f"sub-{i}", "sub", "Deutsch · Untertitel", "01.12.2026 10:00") for i in range(20))
        html += row("dub-show", "dub", "Deutsch · Synchron", "02.12.2026 09:00", 4)
        html += row("dub-show", "dub", "Deutsch · Synchron", "03.12.2026 09:00", 5)
        html += row("eng-show", "dub", "Englisch · Synchron", "03.12.2026 09:00")
        html += "</table>"
        result = parse_german_releases(html)
        self.assertEqual([item["slug"] for item in result], ["dub-show"])
        self.assertEqual(result[0]["episode"], 5)
        self.assertEqual(result[0]["released_on"], "2026-12-03")
        self.assertEqual(result[0]["title"], "Dub-Show")

    def test_releases_reject_truncated_new_layout(self):
        with self.assertRaisesRegex(ValueError, "too few"):
            parse_german_releases('<tr data-kind="dub"><td><a href="/anime/x/staffel-1/episode-1">X</a></td></tr>')

    def test_detail_parses_new_layout_including_poster(self):
        html = """
        <meta property="og:title" content="Show A Staffel 1 | AniWorld">
        <div class="series-hero mb-3">
          <div class="series-hero__poster"><picture>
            <source type="image/avif" data-srcset="/media/images/channel/mobile/show-a-x1?format=avif 375w">
            <img data-src="/media/images/channel/desktop/show-a-x1?format=jpg"
                 src="data:image/gif;base64,R0lGOD" alt="Show A" class="img-fluid">
          </picture></div>
          <div class="series-hero__head">
            <h1 class="series-hero__title fw-bold">
              Show A &amp; Friends
            </h1>
            <p class="series-hero__meta">
              <a href="/jahr/2019">2019</a> &ndash; <a href="/jahr/2024">2024</a>
              <span aria-hidden="true">&middot;</span> FSK 12
              <span class="series-hero__likes" title="91 % von 1.234 Bewertungen mögen die Serie"></span>
            </p>
            <div class="series-hero__tags">
              <div class="series-hero__langs" role="group">
                <a href="/genre/ger" class="lang-chip">DUB</a>
                <a href="/genre/gersub" class="lang-chip">SUB</a>
              </div>
              <div class="series-hero__genres" data-genre-list>
                <a href="/genre/action" class="series-genre-tag">Action</a>
                <a href="/genre/drama" class="series-genre-tag" hidden data-genre-extra>Drama</a>
                <button type="button" data-genre-more>+1</button>
              </div>
            </div>
          </div>
          <div class="series-hero__body">
            <p class="series-desc"><span data-desc-body>Eine <b>kurze</b> Beschreibung.</span></p>
            <div class="series-desc__extra"><ul>
              <li class="series-group"><strong class="me-1">Regisseur:</strong>
                <a href="/regisseur/a">Dir A</a>, <a href="/regisseur/b">Dir B</a></li>
              <li class="series-group"><strong class="me-1">Produzent:</strong>
                <a href="/produzent/p">Studio P</a></li>
              <li class="series-group"><strong class="me-1">Besetzung:</strong>
                <a href="/schauspieler/c">Actor C</a></li>
              <li class="series-group"><strong class="me-1">Land:</strong>
                <a href="/land/japan">Japan</a></li>
            </ul></div>
          </div>
        </div>"""
        detail = parse_series_detail(html)
        self.assertEqual(detail["title"], "Show A & Friends")
        self.assertEqual(
            detail["poster_url"], "https://aniworld.to/media/images/channel/tablet/show-a-x1?format=jpg"
        )
        self.assertEqual(detail["release_year"], "2019-2024")
        self.assertEqual(detail["age_rating"], 12)
        self.assertEqual(detail["rating"], "91 %")
        self.assertEqual(detail["genres"], ["Action", "Drama", "Ger", "GerSub"])
        self.assertEqual(detail["description"], "Eine kurze Beschreibung.")
        self.assertEqual(detail["directors"], ["Dir A", "Dir B"])
        self.assertEqual(detail["actors"], ["Actor C"])
        self.assertEqual(detail["producer"], "Studio P")
        self.assertEqual(detail["country"], "Japan")

    def test_poster_falls_back_to_old_cover_box(self):
        html = '<div class="seriesCoverBox"><img src="/public/img/cover/x_220x330.png" data-src="/public/img/cover/x_220x330.png"></div>'
        self.assertEqual(parse_poster_url(html), "https://aniworld.to/public/img/cover/x_220x330.png")
        self.assertEqual(parse_poster_url("<html></html>"), "")


if __name__ == "__main__":
    unittest.main()

