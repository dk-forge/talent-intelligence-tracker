---
title: Tracker page links the industry and update-topic pages
date: 2026-12-25
files: wordpress-plugin/talent-intelligence-tracker/includes/places.php, wordpress-plugin/talent-intelligence-tracker/talent-intelligence-tracker.php, wordpress-plugin/talent-intelligence-tracker/data/update-log.json, tests/test_hub_geography_links.py
tests: tests/test_hub_geography_links.py passes locally
rollback: Revert this commit; the browse list then shows cities, regions and countries only
env: none
---

The tracker page's browse list linked 75 countries, 78 cities and 6 regions but none of the 18 industry pages or 4 update-topic pages, which were only reachable through the places directory. It now lists them too. Refs dk-forge/todo#4216.
