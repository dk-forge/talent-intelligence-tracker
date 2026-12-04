"""The indexing floor uses the sourced content a reader can actually see."""

import json
from pathlib import Path
import subprocess

import pytest


QUALITY = (Path(__file__).resolve().parents[1] / "wordpress-plugin"
           / "talent-intelligence-tracker" / "includes" / "generated_quality.php")
ENTRIES = [
    {"source_url": "https://example.test/1", "headline": "Alpha opened a new engineering office"},
    {"source_url": "https://example.test/2", "headline": "Beta hired its first local researchers"},
    {"source_url": "https://example.test/3", "headline": "Gamma expanded manufacturing in Bristol"},
]


@pytest.mark.parametrize(("entries", "figures", "expected"), [
    (ENTRIES, [3, 2], True),
    ([dict(row, source_url=ENTRIES[0]["source_url"]) for row in ENTRIES], [3, 2], False),
    ([dict(row, headline="Hiring update") for row in ENTRIES], [3, 2], False),
    (ENTRIES, [3, "3", 0], False),
    ([*ENTRIES[:2], dict(ENTRIES[2], source_url="")], [3, 2], False),
])
def test_generated_page_indexing_floor(entries, figures, expected):
    result = subprocess.run(
        ["php", "-r", """
        define('ABSPATH', __DIR__);
        require $argv[1];
        [$entries, $figures] = json_decode(stream_get_contents(STDIN), true);
        echo json_encode(tit_generated_page_indexable($entries, ['headline'], $figures));
        """, str(QUALITY)],
        input=json.dumps([entries, figures]), text=True, capture_output=True, check=True,
    )
    assert json.loads(result.stdout) is expected
