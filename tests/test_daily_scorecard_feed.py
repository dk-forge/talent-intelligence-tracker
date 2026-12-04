"""Exercise the scorecard REST route with the plugin's SQLite-backed fixture."""

import json
import subprocess
from pathlib import Path


def test_scorecard_counts_rendered_pages_and_ranks_current_entries():
    harness = Path(__file__).parent / "php" / "render_role_pages.php"
    result = subprocess.run(["php", str(harness), "scorecard"], capture_output=True,
                            text=True, timeout=30)
    assert result.returncode == 0, result.stderr

    feed = json.loads(result.stdout)
    assert set(feed) == {"pages_per_type", "indexable_pages", "newest_data_date", "top_pages_by_entries"}
    assert feed["newest_data_date"] == "2026-07-21"
    assert feed["pages_per_type"] == {
        "company": 16, "country": 2, "city": 2, "signal": 1,
        "industry": 0, "region": 2, "role": 2, "role_city": 2,
    }
    assert feed["indexable_pages"] == 24

    top = feed["top_pages_by_entries"]
    root = "https://example.test/blog/talent-intelligence-tracker/"
    assert len(top) == 10
    assert top[0] == {"type": "signal", "url": root + "signal-type/growing-and-expanding/", "entries": 96}
    assert {"type": "role", "url": root + "role/engineering/", "entries": 36} in top
    assert {"type": "role_city", "url": root + "role/engineering/london/", "entries": 31} in top
    assert top == sorted(top, key=lambda page: (-page["entries"], page["url"]))
    assert all(set(page) == {"type", "url", "entries"} for page in top)
