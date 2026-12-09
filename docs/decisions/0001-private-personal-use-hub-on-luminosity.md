# 0001 A private Personal Use hub, published from luminosity

Status: accepted, 2026-12-09.

## Context

Jarrod wants Esri-platform evidence that ties the geospatial projects together. WA job ads
name Esri in 37 of 52 (geospatial-framework research note 2026-10-30). The brainstorm of
2026-12-09 compared scheduled ArcGIS Online Notebooks, an all-ArcPy build on susanna and a
Python publisher on luminosity.

## Decision

- Licence: ArcGIS for Personal Use, for career evidence only (non-commercial).
- Every ArcGIS Online item is private. The code repo is public; the README shows the work.
- A Python publisher on luminosity reads each project's published export and creates or
  overwrites hosted layers. ArcGIS Pro on susanna only exports the map book, by hand.
- Version 1 feeds: accu-tracker and bushfire-exposure.

## Consequences

- The job signs in with a username and password (Personal Use has no API keys), so
  multi-factor sign-in stays off on that account.
- Business or client use needs a commercial Esri licence and a new decision.
- Map books are produced on demand, not on a schedule.
