# arcgis-hub runbook

Human steps, in order. Nothing here runs in the test gates.

## 1. ArcGIS Online

1. Buy ArcGIS for Personal Use (Esri Australia) when the code is ready for its first live
   test: the licence year starts at the order date.
2. Activate the org. Keep multi-factor sign-in off for this account (decision 0001).
3. In 1Password, vault `luminosity`, create item `arcgis-hub` with fields `username`,
   `password` and `DISCORD_WEBHOOK_URL` (copy the login from the `Dev` vault).
4. From lux: `ARCGIS_HUB_LIVE=1 op run --env-file .env.tpl -- conda run -n arcgis-hub pytest -m live -v`.
   This answers the design's open questions 1 and 3 (sign-in, overwrite from a file geodatabase).
   It also confirms that hosted layers carry the hub's tags, which the privacy and credit
   checks depend on.

## 2. luminosity

Follow the ops profile: write an ops-log entry and take backups before touching units.

```bash
uname -m                      # must be x86_64 (arcgis-geometry wheels)
git clone https://github.com/jazzdos/arcgis-hub.git ~/projects/arcgis-hub
cd ~/projects/arcgis-hub
micromamba env create -f environment.yml
micromamba run -n arcgis-hub pip install -e . --no-deps --no-build-isolation
micromamba run -n arcgis-hub pytest -q
```

Create two Uptime Kuma push monitors (`arcgis-hub-bushfire`, heartbeat 25 hours;
`arcgis-hub-accu`, heartbeat 32 days) and store each push URL, mode 600, in
`~/.config/credstore/arcgis-hub-bushfire-kuma-push-url` and
`~/.config/credstore/arcgis-hub-accu-kuma-push-url`.

```bash
system/install.sh --dry-run
system/install.sh
systemctl --user start arcgis-hub-accu.service
journalctl --user -u arcgis-hub-accu.service -n 50
ARCGIS_HUB_DATA=/mnt/data/arcgis-hub op run --env-file .env.tpl -- micromamba run -n arcgis-hub hub status
```

bushfire-exposure has published `data/postal_areas.geojson` since 2026-12-17. Each bushfire
run asks for every date in the 365-day window that it has not cached, so a run takes about a
minute longer while the site holds little history. If both services start together, the second
waits up to 15 minutes for the first. If the first is still running then, the second fails and
alerts. Update the standards repo's `inventory/luminosity.md` in the same change.

## 3. susanna (ArcGIS Pro)

1. `ssh susanna "schtasks /query /fo list"`: continue only if no task is Running.
2. Read RAM, Windows build and free disk read-only; record them in the standards repo's
   `inventory/susanna.md`. Install ArcGIS Pro only after Jarrod approves, in an idle window.
3. Open Pro, sign in to the org with "Sign me in automatically" ticked.
4. Clone the repo to `%USERPROFILE%\Projects\arcgis-hub`.
5. Author `pro\arcgis-hub.aprx`: a map with the hosted `fire_postal_areas` layer and
   `fire_buffers_latest`; a layout named `Map book` with a map frame, a title bound to
   `poa_code_2021`, dynamic text for `exposed_days`, `max_buildings_exposed`,
   `latest_1km`, `latest_5km`, `latest_10km`, `window_start` and `window_end`, and the
   attribution text; enable a spatial map series on `fire_postal_areas`, name field
   `poa_code_2021`, sorted by `max_buildings_exposed` descending.
6. Run, while no task is Running:
   `"%PROGRAMFILES%\ArcGIS\Pro\bin\Python\scripts\propy.bat" pro\make_map_book.py --out-dir "%USERPROFILE%\data\arcgis-hub\reports"`
7. Copy the PDF to lux `~/data/arcgis-hub/reports/`. Export page 1 as PNG to
   `docs/img/map-book-sample.png` for the README.

## 4. Web content

In the ArcGIS Online browser editor, make two web maps (ACCU, bushfire), a Dashboard for
bushfire (latest exposure, top postal areas, daily trend from `fire_exposure_daily`) and an
Experience Builder app with a page per project. Tag every item `arcgis-hub`. If Personal
Use lacks Dashboards or Experience Builder, use Instant Apps on the web maps.

Then from lux: `op run --env-file .env.tpl -- conda run -n arcgis-hub hub backup-content`,
run the identity scan from STANDARDS section 5 on `content/`, and commit.

## 5. README evidence

Screenshots go in `docs/img/`; link a short screen recording from the README.
