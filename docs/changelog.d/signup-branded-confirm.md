---
title: Sign-up confirmation moved to the branded SES double opt-in
date: 2026-12-10
files: wordpress-plugin/talent-intelligence-tracker/includes/signup-branded.php, includes/signup.php
tests: tests/test_signup_form.py, tests/test_digest_signup_embed.py
rollback: Revert this change; the form falls back to Listmonk public opt-in.
env: none (uses the ALT digest sender and Listmonk API user already configured)
---
The TIT and blog sign-up forms showed "Confirmation email is temporarily unavailable" because the Listmonk public opt-in checks failed. Confirmation now goes through the ALT digest path (branded mail from asktherecruiter.com via SES), then the confirmed address is mirrored to Listmonk and TIT's attributes are patched on. A stuck sign-up (saved, no mail after 15 minutes) emails the site admin.
