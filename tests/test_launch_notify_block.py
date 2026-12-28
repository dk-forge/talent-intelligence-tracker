"""The hub carries the shared "tell me when we open" block, built by the layoff tracker plugin."""
from pathlib import Path

SRC = (Path(__file__).resolve().parents[1] / "wordpress-plugin" / "talent-intelligence-tracker"
       / "includes" / "shortcodes.php").read_text()


def test_hub_asks_the_shared_block_only_when_it_exists():
    assert "function_exists('alt_launch_notify_block') ? alt_launch_notify_block('talent') : ''" in SRC


def test_block_sits_with_the_key_numbers_under_the_hero():
    assert "$key_numbers . $launch" in SRC
