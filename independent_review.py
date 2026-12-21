#!/usr/bin/env python3
"""Provider-neutral independent-review gate (Dk, 20 Dec 2026).

A pull request may merge only when a reviewer that is genuinely independent of
its author approved the exact head commit. Codex, ChatGPT and Claude are all
acceptable reviewers; none is mandatory. Authors never review their own work.

Reviewer marker, posted as a PR comment by a repository owner, member or
collaborator account. When association is hidden, verify the same user ID
and login has write or admin access via GitHub's repository permission API:

    <!-- independent-review:v1 sha=<40 hex> verdict=approved reviewer=<provider>[:<session>] author=<provider>[:<session>] -->

`verdict` is `approved` or `changes-requested`. The legacy
`<!-- claude-review:v1 sha=<40 hex> verdict=approved -->` stamp still counts, as
reviewer=claude. The author is taken from the PR itself (an
`<!-- author-agent: provider[:session] -->` line in the body, else the branch
prefix `codex/`, `chatgpt/`, `claude/`, else a claude.ai session URL in the
body); the `author=` field in the stamp is used only when the PR does not say.

Limit, stated plainly: every agent comments through the same GitHub account, so
`reviewer=` and `author=` are self-declared. The gate stops mistakes and
same-provider self-review that a reviewer would not knowingly sign; it cannot
stop a session that lies in its marker. The PR body and branch prefix fix the
author, so a stamp cannot rewrite who wrote the code.

Independent means: a different provider, or the same provider with two known and
different session ids. A stamp for any other commit is ignored, so a new push
voids the review. Output is one of success / pending / failure with a reason.
Stdlib only; the workflow runs it against the default branch, never PR code.
"""
from __future__ import annotations

from functools import lru_cache
import json
import os
import re
import subprocess
import sys

TRUSTED = {"OWNER", "MEMBER", "COLLABORATOR"}
_NEW = re.compile(
    r"<!--\s*independent-review:v1\s+sha=([0-9a-f]{40})\s+verdict=(approved|changes-requested)"
    r"\s+reviewer=([\w.-]+)(?::([\w.-]+))?(?:\s+author=([\w.-]+)(?::([\w.-]+))?)?\s*-->")
_OLD = re.compile(r"<!--\s*claude-review:v1\s+sha=([0-9a-f]{40})\s+verdict=(approved)\s*-->")
_AUTHOR_LINE = re.compile(r"<!--\s*author-agent:\s*([\w.-]+)(?::([\w.-]+))?\s*-->")
_SESSION = re.compile(r"claude\.ai/code/(session_[A-Za-z0-9]+)")
_PREFIX = {"codex/": "codex", "chatgpt/": "chatgpt", "claude/": "claude"}


def author_of(pr: dict) -> tuple[str | None, str | None]:
    body = pr.get("body") or ""
    m = _AUTHOR_LINE.search(body)
    if m:
        return m.group(1).lower(), m.group(2)
    ref = (pr.get("head") or {}).get("ref", "")
    for prefix, provider in _PREFIX.items():
        if ref.startswith(prefix):
            s = _SESSION.search(body)
            return provider, (s.group(1) if s and provider == "claude" else None)
    s = _SESSION.search(body)
    if s:
        return "claude", s.group(1)
    return None, None


_LEADING = re.compile(r"\A(?:\s*<!--.*?-->)+", re.S)


def markers(comments: list[dict], head: str, *, verify=None):
    """(verdict, reviewer, rsession, (claimed_provider, claimed_session)) for stamps on `head`, oldest first.

    Only the run of HTML comments at the very start of a comment counts, so prose
    that merely quotes a marker (in a review, a quote or a code block) is inert."""
    found = []
    for c in comments:  # stamps are collected in textual order inside a comment, so the last one wins
        lead = _LEADING.match(c.get("body") or "")
        body = lead.group() if lead else ""
        here = []
        for m in _NEW.finditer(body):
            if m.group(1) == head:
                here.append((m.start(), (m.group(2), m.group(3).lower(), m.group(4),
                                         ((m.group(5) or "").lower() or None, m.group(6)))))
        for m in _OLD.finditer(body):
            if m.group(1) == head:
                here.append((m.start(), ("approved", "claude", None, (None, None))))
        if here and c.get("author_association") not in TRUSTED:
            if not verify or not verify(c.get("user") or {}):
                continue
        found.extend(stamp for _, stamp in sorted(here, key=lambda t: t[0]))
    return found


def independent(author: tuple[str | None, str | None], reviewer: str, rsession: str | None) -> bool:
    provider, session = author
    if provider is None:
        return False
    if reviewer != provider:
        return True
    return bool(session and rsession and session != rsession)


def evaluate(pr: dict, comments: list[dict], *, verify=None) -> tuple[str, str]:
    head = (pr.get("head") or {}).get("sha", "")
    if pr.get("draft"):
        return "pending", "draft pull request: independent review starts when it is ready"
    stamps = markers(comments, head, verify=verify)
    if not stamps:
        return "pending", f"no independent review of {head[:8]} yet"
    verdict, reviewer, rsession, claimed = stamps[-1]
    if verdict == "changes-requested":
        return "failure", f"{reviewer} requested changes on {head[:8]}"
    author = author_of(pr)
    claimed_provider, claimed_session = claimed
    if author[0] is None and claimed_provider:
        author = (claimed_provider, claimed_session)
    elif author[0] == claimed_provider and author[1] is None and claimed_session:
        # The PR names the provider (branch prefix) but no session: take the stamp's word for it,
        # otherwise a second session of the same provider could never be independent.
        author = (author[0], claimed_session)
    if author[0] is None:
        return "pending", "cannot tell who authored this PR: add <!-- author-agent: provider --> to its body"
    if not independent(author, reviewer, rsession):
        return "failure", f"{reviewer} is not independent of the author ({author[0]}); a different provider or session must review"
    return "success", f"{reviewer} approved {head[:8]}; author {author[0]}"


def _api(*args: str) -> str:
    return subprocess.run(["gh", "api", *args], capture_output=True, text=True, check=True).stdout


def hosted_verdict(repo: str, number: str, pr: dict) -> tuple[str, str]:
    @lru_cache(maxsize=64)
    def permission(login: str) -> dict:
        return json.loads(_api(f"repos/{repo}/collaborators/{login}/permission"))

    # Only query GitHub for leading stamps on this head. Never use a login
    # from the comment text or assume a missing association proves membership.
    def verified_writer(user: dict) -> bool:
        login = user.get("login") or ""
        uid = user.get("id")
        if (user.get("type") != "User" or type(uid) is not int or uid <= 0
                or not re.fullmatch(r"[A-Za-z0-9-]{1,39}", login)):
            return False
        print("independent-review: checking repository permission for current-head marker")
        data = permission(login)
        account = data.get("user") or {}
        return (data.get("permission") in ("admin", "write")
                and account.get("id") == uid and account.get("login") == login)

    try:
        lines = _api("--paginate", f"repos/{repo}/issues/{number}/comments?per_page=100",
                     "--jq", ".[] | {author_association, body, user} | @json")
        comments = [json.loads(line) for line in lines.splitlines() if line.strip()]
        return evaluate(pr, comments, verify=verified_writer)
    except (subprocess.CalledProcessError, json.JSONDecodeError):
        # A later veto may be hidden. Do not fall back to an older approval.
        return "pending", "could not verify reviewer permission with GitHub"


def main() -> int:
    repo, number = os.environ["GITHUB_REPOSITORY"], os.environ["PR_NUMBER"]
    pr = json.loads(_api(f"repos/{repo}/pulls/{number}"))
    state, reason = hosted_verdict(repo, number, pr)
    print(f"independent-review: {state}: {reason}")
    _api("-X", "POST", f"repos/{repo}/statuses/{pr['head']['sha']}", "-f", f"state={state}",
         "-f", "context=independent-review", "-f", f"description={reason[:140]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
