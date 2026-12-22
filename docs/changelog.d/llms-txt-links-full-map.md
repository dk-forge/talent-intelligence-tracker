---
title: llms.txt points AI crawlers to the full map
date: 2026-12-22
files: includes/llms.php; tests/test_llms_txt.py
tests: tests/test_llms_txt.py
rollback: Revert this PR.
env: none
---
The tracker's llms.txt stays figure-free, but now links the llms-full.txt version (dated key numbers and the public API root), so a crawler that reads only llms.txt can reach the current figures. Plugin 1.122.50. Needs the plugin deploy after merge.
