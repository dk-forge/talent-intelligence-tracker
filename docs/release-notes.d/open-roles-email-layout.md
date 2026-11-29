---
title: Open roles email section, clearer layout
date: 2026-11-29
files: wordpress-plugin/talent-intelligence-tracker/includes/open_roles.php, open_roles.py
tests: tests/test_open_roles.py (offline, PHP harness)
rollback: Revert this change.
env: none
---

The "Open roles now" email section shows its counts as bullet lists (country lines carry a flag next to the country name), and the daily lists up to 30 new roles under country headings, with US roles under state subheadings. The weekly roundup shows up to 40.
