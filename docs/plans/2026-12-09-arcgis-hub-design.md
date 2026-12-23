# arcgis-hub design

Status: approved by Jarrod 2026-12-09 (sections 1 to 5, approach A).

## Purpose

Tie the owner's geospatial projects together in one private ArcGIS Online
organisation, and produce Esri-platform evidence for GIS roles: hosted
layers managed with the ArcGIS API for Python, web maps and apps, and an
ArcPy map book from ArcGIS Pro. The WA job-ads note in geospatial-framework
(`docs/research/2026-10-30-wa-gis-job-skills.md`) counts Esri in 37 of 52
ads; the framework competency C-18 has evidence only for a Maps SDK page.

## Decisions taken in the brainstorm (Jarrod, 2026-12-09)

| Question | Decision |
| --- | --- |
| Career or business use | Career evidence only. ArcGIS for Personal Use (Esri Australia, A$165 a year, non-commercial). |
| Where ArcGIS Pro runs | susanna, only while no scheduled task is running. |
| Sharing | Every ArcGIS Online item private. |
| Version 1 feeds | accu-tracker and bushfire-exposure. swan-wetland-change, wa-mine-rehab-monitor and land-clearing-detection later. |
| How others see the work | Public code repo; README with screenshots, a short screen recording and a sample map book page built from bushfire data (ODbL). |
| Map book | bushfire-exposure: one page per postal area with any exposure in the published window. ACCU atlas later. |
| Approach | A: a Python publisher on luminosity. Rejected: B, scheduled ArcGIS Online Notebooks (credits, cannot reach accu-tracker's export, Personal Use inclusion unconfirmed); C, everything in ArcPy on susanna (Named User sign-in breaks scheduled runs, GPU host). |

## Source feeds (scouted 2026-12-09)

| Project | Contract the hub reads | Host | Refresh | Notes |
| --- | --- | --- | --- | --- |
| accu-tracker | `reports/export/manifest.json` (format_version 1, written last) and the sha8-named files it lists | luminosity, `/mnt/data/accu-tracker/reports/export/` | monthly, timer on the 2nd 04:30 UTC | `project-areas` 408 polygons 6.7 MB, `offsets` 557 polygons 0.73 MB, `trend.parquet` 1,900 rows; EPSG:4326; offsets lag one month |
| bushfire-exposure | public site files: `status.json`, `data/buffers_latest.geojson`, `data/history/YYYY-MM-DD.csv`, and the new `data/postal_areas.geojson` (see below) | CloudFront (URL in config) | daily, refresh 02:17 UTC then site publish | 385 postal areas in `ref.postal_area`, simplified 100 m, EPSG:4326; radii 1, 5, 10 km; about 47,000 rows in the 365-day window; ADR 0004 aggregates only, ODbL |

Correction found while planning (2026-12-09): the bushfire site publishes
outlines only for the postal areas exposed on the latest date
(`exposure_latest.geojson`), and the history files are CSVs without
geometry. Jarrod chose to have bushfire-exposure publish all 385 outlines
as `data/postal_areas.geojson` (a story on its own board). Until it ships,
the hub's bushfire feed fails its contract check with a message naming the
missing file.

## 1. Architecture

- Repo `~/Documents/arcgis-hub`, codename `arcgis-hub`, research-code
  profile, built from the geospatial-framework template. Public GitHub repo
  `jazzdos/arcgis-hub` once the identity and secret scans pass. Story board
  with merge self and test plus lint gates.
- Conda env `arcgis-hub`, Python 3.12. The `arcgis` package (2.4.4 at
  design time, Python 3.11 to 3.14) comes from PyPI inside the env, which
  framework ADR 0001 allows for packages absent from conda-forge. Wheels
  exist for macOS arm64 and Linux x86_64.
- luminosity runs the publisher on systemd user timers; state in
  `/mnt/data/arcgis-hub`, logs in `~/logs/arcgis-hub`.
- susanna holds the ArcGIS Pro project and the ArcPy map book script, run
  by hand.
- lux is for development and tests.
- ArcGIS Online: one private org, one folder per source project, every
  item tagged `arcgis-hub` and `source:<project>`.
- The hub reads only what a project already publishes for outside readers.
  A changed export format fails the adapter with an alert.

## 2. Components

1. Feed adapters, `feeds/accu.py` and `feeds/bushfire.py`. Each reads its
   project's export, validates the contract and returns named layers:
   - accu-tracker: `accu_project_areas` (408 polygons: trend class, slope,
     p-value, fitted years), `accu_offsets` (557 polygons: trend and
     surroundings class), `accu_trend` (table, 1,900 project-year rows,
     related by `project_id`).
   - bushfire-exposure: `fire_postal_areas` (385 simplified outlines from
     `data/postal_areas.geojson`, with summary fields computed by the hub:
     `exposed_days`, `max_buildings_exposed`, `latest_1km`, `latest_5km`,
     `latest_10km`, `window_start`, `window_end`), `fire_exposure_daily`
     (table for the published window: date, postal area, radius, buildings
     exposed, hotspots, dwellings exposed), `fire_buffers_latest` (3
     features, one per radius). The summary fields replace the join view of
     the first draft: no view API is needed, and the map series filters on
     `exposed_days > 0`.
2. Publisher. Writes each layer to a zipped file geodatabase (no
   10-character field-name limit), publishes once, then overwrites on later
   runs so item IDs and web maps stay fixed. A JSON registry on luminosity
   maps logical layer to item ID and can be rebuilt from tags. Every item
   carries a summary, the licence and attribution text from the source
   project, the source as-of date and the manifest hash. After each run it
   checks every item is private.
3. Credit guard. Estimates hosted size before upload, reads real sizes
   after, and refuses to publish when the projected yearly burn exceeds a
   configured ceiling (150 of 200 credits).
4. CLI `hub`: `publish <feed> [--dry-run]`, `status` (items, sizes, last
   update, credit projection), `check` (items private, row counts match the
   source), `backup-content` (web map, Dashboard and Experience Builder
   definitions into `content/`).
5. Web content, authored in the ArcGIS Online browser editor and backed up
   by `backup-content`: two web maps, a bushfire Dashboard (latest
   exposure, top postal areas, daily trend) and one Experience Builder app
   with a page per project. Fallback if Personal Use lacks Dashboards or
   Experience Builder: Instant Apps on the web maps.
6. Map book on susanna: `pro/arcgis-hub.aprx` with a map series indexed on
   postal areas with exposure in the window (authored once in Pro by hand;
   ArcPy cannot create a map series), and `pro/make_map_book.py`, which
   refreshes data and exports the PDF with `mapSeries.export`. PDFs are
   copied to `~/data/arcgis-hub/reports/` on lux.

## 3. Data flow and schedules

- bushfire-exposure, daily timer at 04:30 UTC. Reads `status.json`; an
  as-of date equal to the last publish exits as `unchanged`. A local cache
  of history files on luminosity gains new dates and re-downloads the last
  5 (bushfire revises them). `fire_exposure_daily` is rebuilt for the
  published window and overwritten; `fire_buffers_latest` and
  `fire_postal_areas` are overwritten on every change, because the summary
  fields on the postal areas move with each day. A run whose content digest
  (latest date, window rows, outlines, buffers) matches the last publish is
  `unchanged`.
- accu-tracker, monthly timer on the 3rd at 06:00 UTC. Reads
  `manifest.json` from the local export folder; an unchanged manifest hash
  exits as `unchanged`. Otherwise the three accu layers are loaded from the
  manifest's files and overwritten. The item descriptions state the
  one-month lag of the offsets layer.
- Map book, on demand on susanna after a publish worth capturing.
- ArcGIS Online holds the latest state and the bushfire window only. Full
  history stays in the source projects.
- Estimated hosted storage: about 8 MB for accu-tracker and 10 MB for
  bushfire-exposure, about 52 credits a year at 2.4 credits per 10 MB per
  month. The credit guard measures the real figure after the first publish.
- Each run writes a record to `/mnt/data/arcgis-hub/runs/`: feed, source
  version (manifest hash or as-of date), items touched, sizes before and
  after, duration, result (`published`, `unchanged`, `failed`). `hub status`
  reads these.

## 4. Errors and operations

- Contract drift fails closed. All layers of a feed are validated before
  any upload: manifest `format_version`, layer names, field names and
  types, CRS stated as EPSG:4326, and row counts inside configured bounds
  (for example postal areas 380 to 390, accu project areas 300 to 600). A
  failure exits non-zero, which fires the Discord `OnFailure` alert, and the
  run record names the check.
- Upstream staleness: a bushfire `status.json` older than 3 days is a
  failure; shorter delays are logged as `upstream stale` without an alert,
  because bushfire-exposure has its own alerts.
- A failed overwrite is retried once after 60 seconds. After each publish
  `hub check` compares hosted row counts with the source and fails on a
  mismatch.
- Privacy: an item found shared beyond private is reset to private and the
  run fails with an alert.
- Credits: a projected yearly burn above 150 credits refuses the publish
  with an alert.
- Authentication: Personal Use orgs cannot create API keys or OAuth app
  credentials, so the job signs in with the built-in username and
  password. These sit in the `luminosity` 1Password vault (Jarrod copies
  the item from `Dev`, which the service account cannot read) and are
  injected with `op run` and `LoadCredential=`, as in bushfire-exposure. A
  sign-in failure has its own alert text. Multi-factor sign-in must stay
  off for this account, which is a recorded risk.
- luminosity: a lock allows one publish at a time; an Uptime Kuma push
  heartbeat per timer (25 hours daily, 32 days monthly); units installed by
  an `install.sh` with `--dry-run`, following the accu-tracker skeleton and
  the ops profile (ops-log entry and backup first, Kuma monitors in the
  same change).
- susanna: before each session `schtasks /query` must show nothing
  running. Before any Pro install, RAM, Windows build and free disk are
  read read-only and recorded in the standards repo's
  `inventory/susanna.md`; the install itself waits for Jarrod's approval
  and an idle window. `make_map_book.py` first confirms the Pro sign-in is
  valid (reported to lapse after about 14 days unused) and stops with a
  clear message if not.

## 5. Testing

- The default suite is offline: no network, no ArcGIS Online.
- Feed adapters run against small fixtures that match the real formats: a
  tiny accu export (manifest plus three files) and a tiny bushfire site
  (`status.json`, a few history CSVs, small GeoJSON). Tests cover each
  contract failure (missing field, wrong format version, wrong CRS,
  out-of-bounds counts), `unchanged` detection and the last-5-dates refresh.
- All `arcgis` calls go through one thin `agol.py` client. Publisher tests
  use an in-memory fake of it: publish then overwrite keeps the item ID,
  the registry rebuilds from tags, the privacy guard resets and fails, the
  credit guard refuses, and the retry happens once.
- A round-trip test writes and reads a zipped file geodatabase and confirms
  field names longer than 10 characters survive.
- Live tests, run by hand and never in gates: `live` publishes to a scratch
  folder in the org, runs `check` and deletes; `live_contract` reads the
  real accu export and bushfire site to catch fixture drift.
- Map book: arcpy calls sit in one module. With arcpy faked on lux, tests
  cover postal-area selection, file naming and the sign-in check. The real
  PDF export is checked by hand once on susanna; a sample page goes in the
  README.
- `install.sh --dry-run` renders the units, and a test confirms each has
  `OnFailure`, `LoadCredential` and `Persistent=true`.
- Gates: `test` (`conda run -n arcgis-hub pytest -q`) and `lint` (ruff
  check, ruff format check, mypy). GitHub Actions runs the same offline
  suite with no secrets.

## Corrections from the first check against real data (2026-12-23)

- Real layers mix Polygon and MultiPolygon, so every feature layer is written as
  MultiPolygon.
- `window_start` is the first date with published history (2026-11-17 on the day of the
  check), not the nominal 365-day start. The window held 2,826 rows, not about 47,000.
- Missing history dates are requested on every run, so a backfill is picked up.
- A publish waits up to 15 minutes for the lock and then fails with an alert, instead of
  exiting 0.
- Tags are set and checked on each hosted layer, because the privacy and credit checks find
  layers by tag.

## Out of scope for version 1

- swan-wetland-change (needs a read-only AWS key on luminosity and a
  change to its infra), wa-mine-rehab-monitor (snapshot, claim-boundary
  notice), land-clearing-detection (provisional, no export step),
  geospatial-portfolio and mine-footprint-seg (no outputs yet).
- An ACCU project atlas map book.
- FME: the free home-use licence is discontinued; revisit if a licence is
  obtained.
- Any public sharing, enterprise geodatabase, scheduled ArcPy, ArcGIS
  Online Notebooks.

## To verify early (unconfirmed at design time)

1. Username and password sign-in from the Python API works on a Personal
   Use org.
2. Personal Use includes Dashboards and Experience Builder.
3. Python `overwrite()` works for a layer published from a zipped file
   geodatabase (the 2.4.4 source special-cases file geodatabases).
4. (Dropped: the join view is replaced by summary fields.)
5. luminosity is x86_64 (the `arcgis` dependencies ship Linux x86_64 wheels
   only).
6. susanna's RAM, Windows build and free disk suit ArcGIS Pro.
7. Real hosted sizes and credit burn after the first publish.

## Human steps (Jarrod)

- Buy and activate ArcGIS for Personal Use when the publisher is ready for
  its first live test (the licence year starts at the order date).
- Copy the ArcGIS credentials into the `luminosity` 1Password vault.
- Approve the ArcGIS Pro install on susanna and an idle window for it.
- Author the map series in Pro, and the Dashboard and Experience Builder
  app in the browser.
- Create the public GitHub repo and approve pushes and merges.
- Register the codename in the standards repo (`STANDARDS.md` section 4 and
  `inventory/projects.md`).

## Sources

- API key authentication not available on Personal Use:
  https://developers.arcgis.com/documentation/security-and-authentication/api-key-authentication
- Overwriting hosted feature layers:
  https://developers.arcgis.com/python/latest/samples/overwriting-feature-layers/
  and https://doc.esri.com/en/arcgis-online/latest/manage-data/overwrite-hosted-feature-layer.html
- Credits: https://doc.esri.com/en/arcgis-online/latest/administer/credits.html
- ArcGIS for Personal Use (Esri Australia): https://esriaustralia.com.au/arcgis-personal-use
- `arcgis` on PyPI: https://pypi.org/project/arcgis/
- arcpy.mp and map series export:
  https://pro.arcgis.com/en/pro-app/3.5/arcpy/mapping/mapseries-class.htm
- Named User licensing: https://doc.esri.com/en/arcgis-pro/latest/get-started/start-arcgis-pro-with-a-named-user-license.html
- ArcGIS Pro on a Mac and system requirements:
  https://pro.arcgis.com/en/pro-app/latest/get-started/run-pro-on-a-mac.htm
- FME home-use licence discontinued:
  https://community.safe.com/general-10/hi-everybody-do-you-know-if-home-licence-of-fme-still-available-26056
