# arcgis-hub

Publishes outputs from the owner's geospatial projects into one private
ArcGIS Online organisation, and exports a bushfire-exposure map book from
ArcGIS Pro. Version 1 feeds are accu-tracker (monthly) and
bushfire-exposure (daily). The project is career evidence for the Esri
platform and runs on ArcGIS for Personal Use, a non-commercial licence.
Design: `docs/plans/2026-12-09-arcgis-hub-design.md`.

## Status

Design approved 2026-12-09. Nothing is built yet. Next: the implementation
plan, starting from the geospatial-framework project template.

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
