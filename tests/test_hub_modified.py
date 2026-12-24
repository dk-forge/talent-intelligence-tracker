"""Hub Article dateModified follows the newest data run (24 Dec 2026)."""
import re, shutil, subprocess
from pathlib import Path
import pytest

SRC = (Path(__file__).parent.parent / "wordpress-plugin" / "talent-intelligence-tracker"
       / "includes" / "hub_modified.php").read_text()
FN = re.search(r"\nfunction tit_hub_modified_iso\s*\(.*?\n\}", SRC, re.S).group(0)
needs_php = pytest.mark.skipif(not shutil.which("php"), reason="UNKNOWN, NOT RUN: php not installed")


def _run(newest):
    code = FN + "\necho tit_hub_modified_iso('%s', '2026-12-24');" % newest
    p = subprocess.run(["php", "-r", code], capture_output=True, text=True, timeout=30)
    assert p.returncode == 0, p.stderr
    return p.stdout


@needs_php
def test_newest_run_becomes_iso_timestamp():
    assert _run("2026-12-23 22:05:11") == "2026-12-23T00:00:00+00:00"


@needs_php
def test_future_capture_is_clamped_to_today():
    assert _run("2027-02-01") == "2026-12-24T00:00:00+00:00"


@needs_php
def test_garbage_gives_empty():
    assert _run("not a date") == ""


def test_wired_into_plugin_and_rank_math():
    main = (Path(__file__).parent.parent / "wordpress-plugin" / "talent-intelligence-tracker"
            / "talent-intelligence-tracker.php").read_text()
    assert "includes/hub_modified.php" in main
    assert "rank_math/json_ld" in SRC and "article_modified_time" in SRC
