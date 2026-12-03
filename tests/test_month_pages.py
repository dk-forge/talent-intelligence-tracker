"""Exercise WordPress month page callbacks against a synthetic signal table."""
import subprocess
from pathlib import Path

import pytest

HARNESSES = Path(__file__).with_name('php')


@pytest.mark.parametrize('case', ['routing', 'content', 'quality', 'sitemap'])
def test_month_page(case):
    result = subprocess.run(['php', str(HARNESSES / 'render_month_pages.php'), case],
                            capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr


def test_press_archive_links_the_month_without_an_extra_query():
    result = subprocess.run(['php', str(HARNESSES / 'render_press.php')],
                            capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr
