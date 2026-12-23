---
id: st-2a35
title: Check registered hosted layers by ID so lost tags cannot hide them
type: bug
priority: P2
depends_on: []
touches: [src/arcgis_hub/publish.py, src/arcgis_hub/cli.py, tests/test_publish.py, tests/test_cli.py]
exclusive: false
created: 2026-12-23
updated: 2026-12-23
---

## Description

privacy_sweep and service_sizes in src/arcgis_hub/publish.py, and hub status in cli.py, find hosted layers by searching for the arcgis-hub tag. publish_feed sets and checks the tags only when it publishes new data: an unchanged feed returns before that step. If a layer loses its tags after a publish, a shared layer passes the privacy check and its storage is left out of the credit check until the next publish with new data, which for accu can be about a month. The registry already holds each hosted layer's item ID, and HubClient.item(item_id) reads an item without the search index, so both checks can also cover every registered layer by ID. Found in the review of fix/live-publish (commit 0fcb9f7).

## Acceptance Criteria

- [ ] The privacy check resets a registered hosted layer that is shared even when it carries no hub tags
- [ ] and still raises PrivacyError naming it
- [ ] Hosted storage used by the credit check and by hub status includes every registered hosted layer
- [ ] tagged or not
- [ ] and counts each item once
- [ ] A run whose feed is unchanged restores missing hub tags on that feed's registered layers
- [ ] Tagged hosted layers that are missing from the registry are still covered
- [ ] as now
- [ ] Offline tests cover each case with FakeClient
- [ ] and each fails on the code before the change

## Implementation Plan

## Implementation Notes

- 2026-12-23T23:14:07.787Z: The CLI split the acceptance criteria at commas when this story was filed. The five intended criteria are: (1) The privacy check resets a shared registered layer that carries no hub tags, and raises PrivacyError naming it. (2) Hosted storage in the credit check and in hub status covers every registered layer, tagged or not, and counts each item once. (3) A run whose feed is unchanged restores missing hub tags on that feed's registered layers. (4) Tagged hosted layers that are missing from the registry are still covered, as now. (5) Offline FakeClient tests cover each case, and each fails on the code before the change.

## Questions
