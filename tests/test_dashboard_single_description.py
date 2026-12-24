"""Check the dashboard metadata through the registered WordPress hooks."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

PAGE = (Path(__file__).resolve().parents[1]
        / "wordpress-plugin" / "talent-intelligence-tracker" / "includes" / "page.php")
PHP = shutil.which("php")
pytestmark = pytest.mark.skipif(PHP is None, reason="php not on PATH")

HARNESS = r"""
define('ABSPATH', '/');
define('TIT_VERSION', 'test');
%(seo)s
$hub = %(hub)s;
$filters = array();
function add_action(...$a) {}
function add_filter($hook, $callback, ...$args) { $GLOBALS['filters'][$hook] = $callback; }
function is_page($slug) { return $GLOBALS['hub'] && $slug === 'talent-intelligence-tracker'; }
function get_queried_object_id() { return 7; }
function esc_attr($s) { return htmlspecialchars($s, ENT_QUOTES); }
function esc_html($s) { return esc_attr($s); }
require '%(page)s';

ob_start();
tit_dashboard_head();
$head = ob_get_clean();
$output = array('head' => $head);
foreach (array('pre_get_document_title', 'rank_math/frontend/title', 'wpseo_title',
               'rank_math/frontend/description', 'wpseo_metadesc',
               'rank_math/opengraph/facebook/description', 'wpseo_opengraph_desc') as $hook) {
    $output[$hook] = $filters[$hook]('Original copy');
}
$heading = $filters['render_block_core/post-title'];
$html = '<h1 class="wp-block-post-title">Original copy</h1>';
$output['heading'] = $heading($html, array(), (object) array('context' => array('postId' => 7)));
$output['other_heading'] = $heading($html, array(), (object) array('context' => array('postId' => 8)));
$h2 = '<h2 class="wp-block-post-title">Original copy</h2>';
$output['h2'] = $heading($h2, array(), (object) array('context' => array('postId' => 7)));
echo json_encode($output);
"""


def render(seo="", hub=True):
    code = HARNESS % {"seo": seo, "hub": str(hub).lower(), "page": PAGE}
    out = subprocess.run([PHP, "-r", code], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


@pytest.mark.parametrize("seo", ["", "RANK_MATH_VERSION", "WPSEO_VERSION"])
def test_hub_copy_and_single_description(seo):
    rendered = render(f"define('{seo}', '1.0');" if seo else "")
    title = rendered["pre_get_document_title"]
    description = rendered["rank_math/frontend/description"]
    assert len(title) < 60
    assert len(description) < 155
    assert "talent intelligence tracker" in title.lower()
    assert "talent market signals" in description.lower()
    assert "hiring signals by city" in description.lower()
    for copy in (title, description):
        assert not re.search(r"\d", copy)
    assert rendered["rank_math/frontend/title"] == rendered["wpseo_title"] == title
    assert rendered["wpseo_metadesc"] == description
    assert rendered["rank_math/opengraph/facebook/description"] == description
    assert rendered["wpseo_opengraph_desc"] == description
    assert rendered["heading"] == f'<h1 class="wp-block-post-title">{title}</h1>'
    assert "Original copy" in rendered["other_heading"]
    assert "Original copy" in rendered["h2"]
    head = rendered["head"]
    if seo:
        assert head == ""
    else:
        assert head.count('name="description"') == head.count("og:description") == 1
        assert head.count(description) == 2


def test_hub_hooks_leave_other_pages_alone():
    rendered = render(hub=False)
    assert rendered.pop("head") == ""
    assert "Original copy" in rendered.pop("heading")
    assert "Original copy" in rendered.pop("other_heading")
    assert "Original copy" in rendered.pop("h2")
    assert set(rendered.values()) == {"Original copy"}
