"""Nightly dispatch of Codex queue briefs (dk-forge/todo, Codex standing routing).

Run by .github/workflows/codex-dispatch.yml. DORMANT by default: it does
nothing unless the repo variable CODEX_DISPATCH_ENABLED is "true", and it needs
a Codex environment for this repo (without one the Codex connector answers
"create an environment for this repo" and no task starts).

What it does: picks at most CODEX_DISPATCH_PER_RUN (default 1) brief from
docs/codex/queue/ and comments "@codex <brief link>" on the issue named by
CODEX_DISPATCH_ISSUE, with a hidden per-brief marker so a brief is requested
once. It skips a brief that has a "Hold:" line, one whose todo already has an
open pull request here, and everything when the open-PR cap is reached
(4 for the trackers). No AI, no secrets:
GITHUB_TOKEN only. Stdlib only. Codex never merges; Claude reviews each PR.
"""
import datetime
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

API = "https://api.github.com"
BOT = "github-actions[bot]"
QUEUE = Path("docs/codex/queue")
_MARKER = "<!-- codex-dispatch brief={name} -->"
SKIP_FILES = {"README.md", "RULES.md"}
HOLD_LABELS = {"hold", "do-not-merge"}
OPEN_PR_CAP = 4


def pr_cap(today=None):
    return OPEN_PR_CAP  # trackers: small, review-able batches


def _unused_pr_cap(today=None):
    today = today or datetime.date.today()
    return 15 if today < datetime.date(2026, 12, 1) else 10


def marker(name):
    return _MARKER.format(name=name)


def todo_ref(text):
    """The dk-forge/todo issue number a brief names, or None."""
    m = re.search(r"Todo:\s*dk-forge/todo#(\d+)", text)
    return m.group(1) if m else None


def is_held(text):
    return re.search(r"^Hold:", text, re.M) is not None


def briefs(queue=QUEUE):
    out = []
    for p in sorted(queue.glob("[0-9][0-9]-*.md")):
        if p.name in SKIP_FILES:
            continue
        out.append((p.name, p.read_text()))
    return out


def counted_prs(prs):
    """Open PRs that count against the cap: not labelled hold / do-not-merge."""
    return [p for p in prs if not ({l["name"].lower() for l in p.get("labels", [])} & HOLD_LABELS)]


def pr_mentions(prs, num):
    pat = re.compile(rf"todo#{num}\b|dk-forge/todo#{num}\b")
    return any(pat.search((p.get("body") or "") + " " + (p.get("title") or "")) for p in prs)


def already_posted(comments, name):
    m = marker(name)
    return any(m in (c.get("body") or "") and (c.get("user") or {}).get("login") == BOT
               for c in comments)


def build_body(name, repo, branch="main"):
    return (
        f"@codex Do the brief `docs/codex/queue/{name}` "
        f"(https://github.com/{repo}/blob/{branch}/docs/codex/queue/{name}). "
        "Follow CLAUDE.md and docs/codex/queue/RULES.md. One brief, one PR, test first. "
        "Do not merge. If the brief is unclear or unsafe, stop and say why in the PR body.\n\n"
        f"{marker(name)}"
    )


def choose(all_briefs, open_prs, comments, per_run, cap):
    """The brief names to request this run (pure, so it is testable)."""
    counted = counted_prs(open_prs)
    if len(counted) >= cap:
        return [], f"PR cap reached ({len(counted)}/{cap})"
    room = min(per_run, cap - len(counted))
    picks = []
    for name, text in all_briefs:
        if len(picks) >= room:
            break
        if is_held(text) or already_posted(comments, name):
            continue
        num = todo_ref(text)
        if num and pr_mentions(open_prs, num):
            continue
        picks.append(name)
    return picks, "ok" if picks else "no brief is ready"


def _headers(token):
    return {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
            "User-Agent": "codex-dispatch"}


def _get_all(url, token):
    out, page = [], 1
    while True:
        sep = "&" if "?" in url else "?"
        req = urllib.request.Request(f"{url}{sep}per_page=100&page={page}", headers=_headers(token))
        with urllib.request.urlopen(req, timeout=30) as r:
            batch = json.load(r)
        out += batch
        if len(batch) < 100:
            return out
        page += 1


def _post(url, token, body):
    req = urllib.request.Request(url, data=json.dumps({"body": body}).encode(), method="POST",
                                 headers=_headers(token))
    with urllib.request.urlopen(req, timeout=30):
        pass


def run(env=None, get_all=_get_all, post=_post, queue=QUEUE):
    env = env if env is not None else os.environ
    if env.get("CODEX_DISPATCH_ENABLED", "").lower() != "true":
        print("Dormant: CODEX_DISPATCH_ENABLED is not 'true'. Needs a Codex environment first.")
        return "dormant"
    repo, token = env["GITHUB_REPOSITORY"], env["GH_TOKEN"]
    issue = env.get("CODEX_DISPATCH_ISSUE", "").strip()
    dry = env.get("DRY_RUN", "true").lower() != "false"
    per_run = int(env.get("CODEX_DISPATCH_PER_RUN") or 1)
    if not issue and not dry:
        print("CODEX_DISPATCH_ISSUE is not set; nothing to comment on.")
        return "no-issue"
    prs = get_all(f"{API}/repos/{repo}/pulls?state=open", token)
    comments = get_all(f"{API}/repos/{repo}/issues/{issue}/comments", token) if issue else []
    picks, why = choose(briefs(queue), prs, comments, per_run, pr_cap())
    print(f"Decision: {why}; picks={picks}; dry_run={dry}")
    if dry or not picks:
        return "dry" if picks else "none"
    for name in picks:
        post(f"{API}/repos/{repo}/issues/{issue}/comments", token, build_body(name, repo))
        print(f"Requested Codex for {name}")
    return "posted"


if __name__ == "__main__":
    run()
    sys.exit(0)
