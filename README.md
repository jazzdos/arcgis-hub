# arcgis-hub

One private ArcGIS Online organisation that brings together outputs from several Western
Australian geospatial projects:

- accu-tracker: ACCU project areas and WA environmental offsets with NDVI trend classes,
  refreshed monthly.
- bushfire-exposure: buildings exposed to active fire by postal area, refreshed daily.

A Python publisher on a home server reads each project's published export, checks it
against a contract, and creates or overwrites hosted layers so item IDs and web maps stay
fixed. A credit guard, a privacy sweep and a run record protect the org. ArcGIS Pro exports
a map book of postal areas with fire exposure.

Setup: `conda env create -f environment.yml`, then
`pip install -e . --no-deps --no-build-isolation` inside it. Commands: `hub publish accu`,
`hub publish bushfire`, `hub status`, `hub check`, `hub backup-content`.

- Design: `docs/plans/2026-12-09-arcgis-hub-design.md`
- Runbook: `docs/runbook.md`
- Decisions: `docs/decisions/`
- Source manifest: `data/SOURCES.md`

Data: accu-tracker layers are CC BY 4.0 (offsets CC BY-NC 4.0); bushfire-exposure layers
are ODbL 1.0. Every hosted item is private; the licence is non-commercial (decision 0001).
