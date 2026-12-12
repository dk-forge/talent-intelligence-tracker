"""Read-only source-URL check for building a recall gold set (todo TIT#388).

A gold-set row is only admissible if its source URL opens and the page itself
shows the company, the date and (for funding) the amount. The cloud sessions
cannot reach most publishers, so this runs on a GitHub-hosted runner.

Input (JSON list, from the workflow input or a file):
    [{"id": "x1", "url": "https://...", "company": "Acme", "date": "2026-11-12",
      "amount": "12 million"}]   # amount optional; any text the page may show

For each row it prints one line: `VERDICT id status company=Y/N date=Y/N amount=Y/N/- url`.
OK = fetched and company+date(+amount) found; PARTIAL = fetched, something missing
(read the page by hand before keeping the row); DEAD = no usable page. It never
writes, posts or stores anything, and refuses non-https or non-public hosts.
"""
import concurrent.futures as cf
import datetime as dt
import ipaddress
import json
import re
import socket
import sys
import urllib.error
import urllib.request
from urllib.parse import urlsplit

UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/120 Safari/537.36")
MAX_BYTES = 800_000
MAX_ROWS = 400


def public_https(url):
    """True only for an https URL whose host resolves to public addresses."""
    u = urlsplit(url)
    if u.scheme != "https" or not u.hostname or u.username or u.password:
        return False
    try:
        infos = socket.getaddrinfo(u.hostname, u.port or 443, proto=socket.IPPROTO_TCP)
    except OSError:
        return False
    return bool(infos) and all(ipaddress.ip_address(i[4][0]).is_global for i in infos)


def _norm(text):
    text = re.sub(r"(?is)<(script|style).*?</\1>", " ", text)
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    text = (text.replace("&amp;", "&").replace("&nbsp;", " ").replace("&#8211;", "-")
            .replace("\u00a0", " ").replace("\u2019", "'").replace("\u2018", "'"))
    return re.sub(r"\s+", " ", text).casefold()


def date_forms(iso):
    """Complete date spellings, every one carrying the requested YEAR."""
    d = dt.date.fromisoformat(iso)
    mon, mon3 = d.strftime("%B").casefold(), d.strftime("%b").casefold()
    y = d.year
    ords = {1: "st", 2: "nd", 3: "rd", 21: "st", 22: "nd", 23: "rd", 31: "st"}.get(d.day, "th")
    return {f"{mon} {d.day}{ords}, {y}", f"{mon3}. {d.day}, {y}", f"{mon3}. {d.day} {y}",
            f"{d.day}{ords} {mon} {y}", f"{d.day}{ords} of {mon} {y}", f"{d.day} {mon3}. {y}", iso, f"{mon} {d.day}, {y}", f"{mon} {d.day} {y}", f"{mon3} {d.day}, {y}",
            f"{mon3} {d.day} {y}", f"{d.day} {mon} {y}", f"{d.day} {mon3} {y}",
            f"{d.day}. {mon} {y}", f"{d.day:02d} {mon} {y}", f"{d.day:02d} {mon3} {y}", f"{d.day}.{d.month:02d}.{y}", f"{d.day:02d}.{d.month:02d}.{y}",
            f"{d.day}.{d.month}.{y}", f"{d.month}/{d.day}/{y}", f"{d.day}/{d.month}/{y}",
            f"{d.day:02d}/{d.month:02d}/{y}", f"{d.month:02d}/{d.day:02d}/{y}"}


# Month names in the languages the gold sets are researched in. A page in
# Portuguese or Polish never says "november 3, 2026", so an English-only match
# marks a verified page PARTIAL. Every form still carries the requested YEAR.
_MONTHS = {
    11: ("novembro", "noviembre", "novembre", "listopada", "listopad", "marraskuuta",
         "marraskuu", "lapkričio", "novembris", "novembra", "νοεμβρίου", "ноември",
         "noiembrie", "listopadu"),
}


def local_date_forms(iso):
    d = dt.date.fromisoformat(iso)
    y = d.year
    out = set()
    for m in _MONTHS.get(d.month, ()):
        out |= {f"{d.day} {m} {y}", f"{d.day} de {m} de {y}", f"{d.day} de {m} {y}",
                f"{d.day}. {m} {y}", f"{d.day}. {m}, {y}", f"{m} {d.day}, {y}", f"{d.day}. {m} {y}.",
                f"{d.day:02d} {m} {y}"}
    return out


_HINT = re.compile(r"(?:20\d\d-\d\d-\d\d|\d{1,2}[./]\d{1,2}[./]20\d\d|\d{1,2}\.? [a-zçãéíóúñłäöåü]{3,12}\.? 20\d\d|[a-z]{3,9}\.? \d{1,2},? 20\d\d)")


def date_hints(text, n=3):
    """The first few date-looking strings on a page, so a human can judge a PARTIAL by eye."""
    seen = []
    for m in _HINT.finditer(_norm(text)):
        if m.group(0) not in seen:
            seen.append(m.group(0))
        if len(seen) >= n:
            break
    return seen


def _has(text, form):
    """Boundary-aware containment: `november 1, 2026` must not match `november 11, 2026`."""
    # An ISO date may be followed by a time (`2026-11-12t10:30:00z` once casefolded); nothing else word-like.
    return re.search(r"(?<![\w])" + re.escape(form) + r"(?:(?=t\d)|(?![\w]))", text) is not None


def company_forms(name):
    n = name.casefold().strip()
    core = re.sub(r"[,.]?\s+(inc|llc|ltd|plc|gmbh|ag|sa|nv|bv|ab|as|a/s|oy|corp|co|limited)\.?$", "", n)
    return {n, core, core.replace("-", " ")}


def check_page(row, text):
    """Pure check of one row against already-fetched page text."""
    t = _norm(text)
    company = any(f and f in t for f in company_forms(row["company"]))
    date = any(_has(t, f) for f in date_forms(row["date"]) | local_date_forms(row["date"]))
    amount = None
    if row.get("amount"):
        amount = row["amount"].casefold() in t
    return company, date, amount


class _PublicHttpsOnly(urllib.request.HTTPRedirectHandler):
    """Every redirect hop must itself be a public https URL (no hop into a private host)."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not public_https(newurl):
            raise OSError(f"redirect refused: {newurl[:80]}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_OPENER = urllib.request.build_opener(_PublicHttpsOnly)


_HEADERS = (
    {"User-Agent": UA, "Accept-Language": "en,*;q=0.5"},
    # A second, browser-complete header set: some publishers 403 a bare request.
    {"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9", "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
     "Referer": "https://www.google.com/", "Upgrade-Insecure-Requests": "1"},
)


def fetch(url):
    last = None
    for headers in _HEADERS:
        req = urllib.request.Request(url, headers=headers)
        try:
            with _OPENER.open(req, timeout=25) as r:
                return r.status, r.read(MAX_BYTES).decode("utf-8", "replace")
        except urllib.error.HTTPError as exc:
            last = exc
            if exc.code not in (401, 403, 429):
                raise
    raise last


def run_row(row):
    rid, url = row.get("id", "?"), row.get("url", "")
    if not public_https(url):
        return f"DEAD {rid} refused-not-public-https {url}"
    try:
        status, text = fetch(url)
    except Exception as exc:  # any failure = unreachable; the reason is the point
        return f"DEAD {rid} {type(exc).__name__}:{str(exc)[:60]} {url}"
    c, d, a = check_page(row, text)
    flag = lambda v: "-" if v is None else ("Y" if v else "N")
    ok = c and d and a is not False
    line = f"{'OK' if ok else 'PARTIAL'} {rid} {status} company={flag(c)} date={flag(d)} amount={flag(a)} {url}"
    if not d:
        line += f" | date-hints: {date_hints(text)}"
    return line


def main(argv):
    raw = argv[1] if len(argv) > 1 else sys.stdin.read()
    try:
        rows = json.loads(raw)
        assert isinstance(rows, list) and len(rows) <= MAX_ROWS
        for r in rows:
            assert r["url"] and r["company"] and dt.date.fromisoformat(r["date"])
    except (ValueError, KeyError, TypeError, AssertionError) as exc:
        print(f"bad input: {type(exc).__name__}: {exc}")
        return 2
    with cf.ThreadPoolExecutor(max_workers=8) as pool:
        lines = list(pool.map(run_row, rows))
    for line in lines:
        print(line)
    tally = {k: sum(1 for x in lines if x.startswith(k)) for k in ("OK", "PARTIAL", "DEAD")}
    print(f"TOTAL {len(lines)} {tally}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
