---
title: Manual ops-mail selftest workflow
date: 2026-12-09
files: .github/workflows/opsmail-selftest.yml
tests: tests/test_workflows.py
rollback: Revert this change.
env: none
---

Adds a manual-only workflow that sends one test operational mail, so delivery through SES can be proven on demand. Refs dk-forge/todo#3960.
