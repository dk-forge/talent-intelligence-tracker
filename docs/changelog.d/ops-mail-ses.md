---
title: Operational mail sent through Amazon SES
date: 2026-12-09
files: opsmail.py, tests/test_ops_sender.py, .github/workflows
tests: tests/test_ops_sender.py (SES path, Resend not called)
rollback: Revert this change; Resend is still used when the SES secrets are absent.
env: SES_SMTP_USER, SES_SMTP_PASSWORD (repository secrets)
---

CI and health alerts leave through Amazon SES when the two SES secrets are set; Resend stays as the backup. Every send carries X-ATR-Purpose and X-ATR-Audience. Refs dk-forge/todo#3960.
