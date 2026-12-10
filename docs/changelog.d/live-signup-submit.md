---
title: Live sign-up submit check workflow
date: 2026-12-10
files: scripts/live_signup_submit.mjs, .github/workflows/live-signup-submit.yml
tests: dispatch run on the self-hosted runner
rollback: Delete the workflow and script; nothing else depends on them.
env: optional LISTMONK_URL, LISTMONK_API_USER, LISTMONK_API_TOKEN (repository secrets)
---
Dispatch-only. Submits the public sign-up form once with a dak+ test address or opens confirmation links, then looks the address up in Listmonk when the secrets exist.
