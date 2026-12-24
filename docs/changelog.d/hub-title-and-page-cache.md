---
title: Hub names the product and can be cached
date: 2026-12-24
files: includes/page.php; includes/htaccess.php; tests/php/render_place_pages.php
tests: tests/php/render_place_pages.php; tests/test_cache_headers.py
rollback: Revert this PR; the htaccess block is rewritten on the next version bump.
env: none
---
The hub title, heading and description now carry the product name "Talent Intelligence Tracker" (search console showed the page at position 19 with a 0.8% click rate). The anonymous hub page also gets a 60 second public cache header, replacing the host's no-store, so Cloudflare and browsers can keep it. Plugin 1.122.57. Needs the plugin deploy after merge.
