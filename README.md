# AniFilter für MediaForge

Native MediaForge-Erweiterung für den vollständigen AniWorld-Katalog:

- mehrere Genres einschließen (`ALLE` oder `MINDESTENS EINS`);
- Genres mit dem zweiten Klick ausschließen;
- mehrere exakte FSK-Stufen oder eine maximale FSK;
- Genre-Suche, Titel-Suche, Sortierung und Pagination;
- teilbare URLs einschließlich geöffneter Detailansicht;
- „Neu auf Deutsch“ nach Woche, Monat, Jahr und älteren Releases aufgefüllt;
- native Staffel-/Episodenansicht, Download-Queue und Auto-Sync;
- fortsetzbarer Hintergrundscanner ohne TMDB und ohne Node.js;
- automatische Anpassung an MediaForge-Themes.

## Inhalt

- `anifilter_mediaforge/` – direkt installierbarer Modulordner
- `AniFilter-MediaForge-1.0.1.mfmod` – aktuelles gepacktes Modul
- `AniFilter-MediaForge-1.0.0.mfmod` – Sicherung der vorherigen Version
- `INSTALLATION.txt` – kurze Installationsanleitung
- `SHA256SUMS.txt` – Prüfsumme der `.mfmod`-Datei
- `index.json` / `index-all.json` – MediaForge-Repository für GitHub
- `tests/` – Parser-, Filter-, Release- und Neustarttests

## Direkt über ein GitHub-Repository installieren

1. Den gesamten Inhalt dieses Ordners in den Hauptbranch eines öffentlichen
   GitHub-Repositories hochladen.
2. In MediaForge unter `/extensions` die Option für unverifizierte und
   ungeprüfte Module aktivieren.
3. Unter „Weitere Repositories“ diese Basis-URL eintragen:

   `https://raw.githubusercontent.com/DEIN-NAME/DEIN-REPOSITORY/main`

MediaForge ergänzt `index-all.json` automatisch und lädt die `.mfmod`-Datei
über die relative Download-URL aus demselben Repository. Ein privates GitHub-
Repository funktioniert hier nicht, weil MediaForge keine GitHub-Anmeldedaten
an die Raw-Download-URL sendet.

## Datenschutz und Quellen

Das Modul liest öffentliche Katalog- und Metadaten von AniWorld. Es erweitert
MediaForges eingebauten AniWorld-Provider nicht und führt keine TMDB-Abfragen
durch. Queue, Auto-Sync, Benutzerrechte und Altersgrenzen bleiben MediaForge-
Funktionen.

## Release erstellen

1. `MODULE_VERSION` in `anifilter_mediaforge/__init__.py` erhöhen.
2. `python tools/build_mfmod.py --out AniFilter-MediaForge-<version>.mfmod` ausführen,
   `index.json` und `index-all.json` (Version, `download_url`, `sha256`, `size`) sowie
   `SHA256SUMS.txt`
   anpassen, alles auf `main` pushen.
3. Tag pushen, z. B. `git tag v1.0.5 && git push origin v1.0.5`.

GitHub Actions (`.github/workflows/release.yml`) führt dann die Tests aus, prüft,
dass Tag, Modulversion, `index-all.json`, `SHA256SUMS.txt` und das eingecheckte
`.mfmod` zusammenpassen und das Paket exakt dem Quellcode entspricht, und
veröffentlicht anschließend das GitHub Release mit dem `.mfmod`.

## Dev-Variante (Branch `dev`)

Das offizielle MediaForge-Repository listet AniFilter unter derselben Modul-ID
`anifilter_mediaforge`. MediaForge bevorzugt bei gleicher ID immer das offizielle
Repository, deshalb gibt es auf dem Branch `dev` eine Variante mit der ID
`anifilter_mediaforge_dev` („AniFilter (Dev)“). Sie ersetzt das offizielle Modul
(gleiche Seite `/anifilter`), beide gleichzeitig installiert wird nicht unterstützt.

- Repository-URL für MediaForge:
  `https://raw.githubusercontent.com/Marshmello0w/AniFilter-MediaForge/dev`
- Releases: Tag `v<version>-dev` auf dem Branch `dev` (GitHub Pre-Release).
