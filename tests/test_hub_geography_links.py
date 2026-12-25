"""The hub browse list links every public landing kind (includes/places.php)."""
import unittest
from pathlib import Path

PLACES = (Path(__file__).resolve().parents[1] / "wordpress-plugin/talent-intelligence-tracker/includes/places.php").read_text()


class HubGeographyLinks(unittest.TestCase):
    def body(self):
        return PLACES.split("function tit_hub_geography_links_html", 1)[1].split("function tit_places_template", 1)[0]

    def test_it_lists_industries_and_topics_as_well_as_places(self):
        body = self.body()
        self.assertIn("array('city', 'region', 'country', 'industry', 'signal')", body)

    def test_it_uses_the_published_set_so_thin_pages_are_not_linked(self):
        self.assertIn("tit_place_published($kind)", self.body())


if __name__ == "__main__":
    unittest.main()
