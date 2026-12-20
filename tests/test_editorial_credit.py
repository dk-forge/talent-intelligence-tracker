"""Execute the dashboard's Rank Math hook against the two live author shapes."""
import json
from pathlib import Path
import re
import shutil
import subprocess
import unittest

PLUGIN = Path(__file__).resolve().parents[1] / "wordpress-plugin/talent-intelligence-tracker"
TEAM = "Ask The Recruiter Editorial Team"


class EditorialCredit(unittest.TestCase):
    def test_visible_credit(self):
        self.assertIn(TEAM, (PLUGIN / "includes/shortcodes.php").read_text())

    @unittest.skipUnless(shutil.which("php"), "PHP CLI required")
    def test_dashboard_article_only(self):
        source = (PLUGIN / "includes/page.php").read_text()
        hook = re.search(r"function tit_dashboard_author\(.*?\n}\nadd_filter\('rank_math/json_ld', 'tit_dashboard_author', 30\);", source, re.S)
        self.assertIsNotNone(hook)
        script = """
        function add_filter($key, $fn, $priority) {}
        function is_page($slug) { return $GLOBALS['hub'] && $slug === 'talent-intelligence-tracker'; }
        function home_url($path) { return 'https://asktherecruiter.com/blog' . $path; }
        """ + hook.group() + """
        $data = json_decode(stream_get_contents(STDIN), true);
        $hub = false;
        $other = tit_dashboard_author($data);
        $hub = true;
        echo json_encode([$other, tit_dashboard_author($data)]);
        """
        url = "https://asktherecruiter.com/blog/talent-intelligence-tracker/"
        article = {"@type": "Article", "mainEntityOfPage": {"@id": url + "#webpage"},
                   "publisher": {"@id": "#person"}, "dateModified": "2026-12-20"}
        for author in ({"@id": "#person"}, {"name": "admin", "@id": "/author/admin/"}):
            graph = {"page": dict(article, author=author), "dataset": {"@type": "Dataset"},
                     "source": dict(article, mainEntityOfPage={"@id": "https://example.org/#webpage"}),
                     "news": dict(article, **{"@type": "NewsArticle"}), "other": "metadata"}
            result = subprocess.check_output(["php", "-r", script], input=json.dumps(graph), text=True)
            other, hub = json.loads(result)
            self.assertEqual(other, graph)
            graph["page"]["author"] = {"@type": "Organization", "name": TEAM}
            self.assertEqual(hub, graph)
