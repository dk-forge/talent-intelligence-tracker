#!/usr/bin/env python3
"""Keep the live plugin equal to main without a person (Dk, 20 Dec 2026).

The merge train merges green, independently reviewed PRs, but a merge made with
the Actions token starts no deploy, and deploy-plugin.yml is dispatch-only. This
runs on a schedule: if main's plugin version differs from the version the live
tracker page serves, main's latest tests run is green, and this commit has not
already been deployed twice, it dispatches deploy-plugin.yml. The NEXT run reads
the live page again, which is the check after: a green upload proves nothing
until the page serves the version. Two deploys of the same commit that still do
not match open a `needs-human` issue instead of looping. Rollback is a revert
commit; the same loop then redeploys the previous version.

`decide()` is pure and tested. Stdlib only.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
import urllib.request

PLUGIN_FILE = "wordpress-plugin/talent-intelligence-tracker/talent-intelligence-tracker.php"
LIVE_URL = "https://asktherecruiter.com/blog/talent-intelligence-tracker/"
MAX_DEPLOYS_PER_SHA = 2
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36"
_MAIN = re.compile(r"define\('TIT_VERSION',\s*'(\d+\.\d+\.\d+)'\)")
_LIVE = re.compile(r"/plugins/talent-intelligence-tracker/[^\"' ]{0,120}?ver=(\d+\.\d+\.\d+)")


def main_version(php: str) -> str | None:
    m = _MAIN.search(php or "")
    return m.group(1) if m else None


def live_versions(html: str) -> set[str]:
    return set(_LIVE.findall(html or ""))


def decide(main_ver, live: set[str], tests_ok: bool | None, deploys_for_sha: int,
           deploy_running: bool) -> tuple[str, str]:
    """-> (action, reason); action is one of ok / deploy / wait / alert."""
    if not main_ver:
        return "alert", "could not read TIT_VERSION from main"
    if not live:
        return "wait", "the live page showed no plugin version (host or cache unreadable); not deploying blind"
    if live == {main_ver}:
        return "ok", f"live serves {main_ver}, same as main"
    if deploy_running:
        return "wait", "a deploy is already running"
    if tests_ok is not True:
        return "wait", "main's tests are not green on this commit yet"
    if deploys_for_sha >= MAX_DEPLOYS_PER_SHA:
        return "alert", (f"live serves {sorted(live)} but main is {main_ver} after "
                         f"{deploys_for_sha} deploys of this commit")
    return "deploy", f"main is {main_ver}, live serves {sorted(live)}"


def main_moved(checked_sha: str, current_sha: str) -> bool:
    """dispatch can only name a branch, so the tests we read must still describe main's tip."""
    return checked_sha != current_sha


def _gh(*args: str) -> str:
    return subprocess.run(["gh", "api", *args], capture_output=True, text=True, check=True).stdout


def main() -> int:
    repo = os.environ["GITHUB_REPOSITORY"]
    sha = json.loads(_gh(f"repos/{repo}/commits/main"))["sha"]
    php = _gh("-H", "Accept: application/vnd.github.raw", f"repos/{repo}/contents/{PLUGIN_FILE}?ref={sha}")
    req = urllib.request.Request(f"{LIVE_URL}?cb={os.getpid()}", headers={"User-Agent": UA})
    try:
        html = urllib.request.urlopen(req, timeout=60).read().decode("utf-8", "replace")
    except Exception as exc:  # noqa: BLE001 - an unreadable page is a wait, never a deploy
        print(f"live page unreadable: {type(exc).__name__}")
        html = ""
    runs = json.loads(_gh(f"repos/{repo}/actions/workflows/deploy-plugin.yml/runs?per_page=30"))["workflow_runs"]
    running = any(r["status"] != "completed" for r in runs)
    # Every finished attempt on this commit counts, failures included: a down FTP
    # host must reach the alert, not a redeploy every 30 minutes forever.
    deploys = sum(1 for r in runs if r["head_sha"] == sha and r["status"] == "completed"
                  and r["conclusion"] in ("success", "failure", "timed_out"))
    suites = json.loads(_gh(f"repos/{repo}/actions/workflows/tests.yml/runs?branch=main&head_sha={sha}&per_page=5"))
    # Never fall back to an older success while the latest rerun is pending.
    latest = next(iter(suites["workflow_runs"]), {})
    tests_ok = latest.get("status") == "completed" and latest.get("conclusion") == "success"
    action, reason = decide(main_version(php), live_versions(html), tests_ok, deploys, running)
    if action == "ok":
        # Give the public cache time to converge within the five-minute job.
        # A persistent mismatch must reach ci-alert.yml, never another upload.
        bare = urllib.request.Request(LIVE_URL, headers={"User-Agent": UA})
        for attempt in range(3):
            if attempt:
                time.sleep(30)
            try:
                with urllib.request.urlopen(bare, timeout=20) as response:
                    reader = live_versions(response.read().decode("utf-8", "replace"))
            except OSError as exc:
                print(f"deploy-reconcile: wait: reader page unavailable ({type(exc).__name__})")
                continue
            if reader == live_versions(html):
                break
            print(f"deploy-reconcile: wait: origin matches main but readers see {sorted(reader)}")
        else:
            print("::error::Public tracker did not confirm the origin plugin version after three reads")
            return 1
    print(f"deploy-reconcile: {action}: {reason}")
    if action == "deploy" and main_moved(sha, json.loads(_gh(f"repos/{repo}/commits/main"))["sha"]):
        print("deploy-reconcile: wait: main moved while checking; the next run re-checks the new commit")
    elif action == "deploy":
        _gh("-X", "POST", f"repos/{repo}/actions/workflows/deploy-plugin.yml/dispatches",
            "-f", "ref=main", "-f", f"inputs[expected_sha]={sha}", "-f", "inputs[dry_run]=false")
        print("dispatched deploy-plugin.yml (dry_run=false)")
    elif action == "alert":
        title = "Plugin deploy did not reach the live page"
        body = reason + f"\n\nCommit {sha}. Auto-deploy stopped after {MAX_DEPLOYS_PER_SHA} tries; roll back by reverting the commit."
        found = subprocess.run(["gh", "issue", "list", "-R", repo, "--state", "open", "--label", "needs-human",
                                "--search", f'"{title}" in:title', "--json", "number", "--jq", ".[0].number"],
                               capture_output=True, text=True).stdout.strip()
        if found:
            subprocess.run(["gh", "issue", "comment", found, "-R", repo, "--body", body], check=False)
        else:
            subprocess.run(["gh", "issue", "create", "-R", repo, "--title", title, "--label", "needs-human",
                            "--body", body], check=False)
        print(f"alerted: {reason}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
