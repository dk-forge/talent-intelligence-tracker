---
title: Hub Article dateModified follows the newest data run
date: 2026-12-24
files: wordpress-plugin/talent-intelligence-tracker/includes/hub_modified.php, wordpress-plugin/talent-intelligence-tracker/talent-intelligence-tracker.php, tests/test_hub_modified.py, wordpress-plugin/talent-intelligence-tracker/data/update-log.json
tests: tests/test_hub_modified.py and tests/test_hub_sitemap_lastmod.py pass locally
rollback: Revert this commit; the hub then shows the WordPress edit date again
env: none
---

The hub Article schema and article:modified_time said 19 Nov while the Dataset and the sitemap said 24 Dec. All three now use the newest data run, never later than today. Refs dk-forge/todo#4216.
