# arcgis-hub

Publishes outputs from the owner's geospatial projects into one private
ArcGIS Online organisation, and exports a bushfire-exposure map book from
ArcGIS Pro. Version 1 feeds are accu-tracker (monthly) and
bushfire-exposure (daily). The project is career evidence for the Esri
platform and runs on ArcGIS for Personal Use, a non-commercial licence.
Design: `docs/plans/2026-12-09-arcgis-hub-design.md`.

## Status

Version 1 code complete: accu and bushfire feeds, publisher, `hub` CLI, map book script,
systemd units. Both feeds read and write their real exports, checked 2026-12-23. Nothing has
run against ArcGIS Online yet. Not deployed. Next: docs/runbook.md sections 1 to 4.

## Verification

Run in this order, one command per line, so a failure names its step:

    conda activate arcgis-hub
    ruff check src tests pro
    ruff format --check src tests pro
    mypy src pro
    pytest -q

Live tests are opt-in: `pytest -m live` (needs credentials, see docs/runbook.md) and
`pytest -m live_contract`.
`pytest -m live_contract` also writes each real layer to a file geodatabase, so run it after
any change to a feed or to `fgdb.py`. Off luminosity, its accu half reads the export from
`ACCU_EXPORT_DIR` and is skipped if no export is there.

After changing `environment.yml`, recreate the environment and rewrite the lock:

    conda env export --no-builds | grep -v -E '^prefix:|^ +- (arcgis-hub|geoframe)==' | sed '${/^  - pip:$/d;}' > environment.lock.yml

## Layout

    config/hub.toml          settings (no secrets)
    src/arcgis_hub/          feeds/, fgdb, agol (only arcgis importer), publish, registry,
                             budget, runs, content, mapbook, cli
    pro/make_map_book.py     run in ArcGIS Pro's Python on susanna
    system/                  systemd units and install.sh for luminosity
    .env.tpl                 1Password references
    content/                 backed-up web content definitions
    docs/runbook.md          human steps

Data root: `~/data/arcgis-hub` (lux), `/mnt/data/arcgis-hub` (luminosity), with
`registry.json`, `runs/`, `cache/` and `interim/fgdb/`.

## Hard rules

- Every ArcGIS Online item stays private. No client, business or other
  commercial use of the hub, its layers or its map books.
- Read only what a source project publishes for outside readers:
  accu-tracker's export folder and manifest, bushfire-exposure's site
  files. Never read a project's database or internal files.
- On a contract mismatch (format version, fields, CRS, row-count bounds),
  fail the run and alert. Never guess or publish part of a feed.
- ArcGIS credentials live in 1Password and are injected at run time. They
  never appear in the repo, an env file or a log.
- On susanna, run nothing while `schtasks /query` shows a task running.
  Never interrupt an in-flight job.
- Every dataset gets a row in `data/SOURCES.md`, and its licence and
  attribution travel into the item metadata.
- The repo is public: tracked files hold no absolute home path, IP
  address, email address or ssh username (STANDARDS section 5).

## Locked decisions

- 0001: private ArcGIS for Personal Use org, career use only; Python publisher on luminosity;
  Pro on susanna for the map book only; v1 feeds accu-tracker and bushfire-exposure.
