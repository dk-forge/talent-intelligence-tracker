"""Two sign-up forms on one page must not share one landmark name (WCAG 1.3.1)."""
import pathlib
import re

SRC = pathlib.Path(__file__).resolve().parents[1] / "wordpress-plugin/talent-intelligence-tracker/includes/signup.php"


def test_later_forms_get_their_own_aria_label():
    src = SRC.read_text()
    assert "$count === 1" in src
    assert re.search(r"aria-label=.*form %d", src)
    assert "aria-labelledby=\"' . esc_attr($id) . '-heading\"" in src
