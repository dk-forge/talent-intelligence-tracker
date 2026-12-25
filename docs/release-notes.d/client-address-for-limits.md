---
title: Export and feed limits use the real visitor address
date: 2026-12-25
files: wordpress-plugin/talent-intelligence-tracker/includes/export.php, wordpress-plugin/talent-intelligence-tracker/includes/feed.php, wordpress-plugin/talent-intelligence-tracker/talent-intelligence-tracker.php
tests: tests/test_public_rate_limits.py
rollback: Revert this change and redeploy the plugin; the limits go back to counting the connecting server.
env: none
---
The CSV export and feed limits now use tit_public_client_ip(), which trusts forwarding headers only from Cloudflare or a private hop, and fall back to the connecting address.
