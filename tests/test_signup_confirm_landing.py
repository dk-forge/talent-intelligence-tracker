"""A reader who signed up on the talent tracker lands back on it after confirming."""
import pathlib

PLUGIN = pathlib.Path(__file__).resolve().parents[1] / "wordpress-plugin" / "talent-intelligence-tracker" / "includes"


def test_confirm_sends_a_talent_signup_back_to_the_talent_tracker():
    source = (PLUGIN / "signup-branded.php").read_text()
    assert "add_filter('alt_digest_back_url', 'tit_signup_branded_back_url')" in source
    assert "home_url('/talent-intelligence-tracker/')" in source
    # only a reader with a talent sign-up row is redirected
    assert "$GLOBALS['tit_signup_confirmed_here'] = true" in source


def test_the_talent_form_says_the_subscription_is_confirmed_when_sent_back():
    source = (PLUGIN / "signup.php").read_text()
    assert "'confirmed' => 'Your subscription is confirmed.'" in source
    assert "$count === 1 ? tit_signup_confirm_notice()" in source


def test_the_tracker_launcher_shows_the_confirmation_notice():
    from pathlib import Path
    src = (Path(__file__).resolve().parents[1] / "wordpress-plugin/talent-intelligence-tracker/includes/signup.php").read_text()
    launcher = src.split("function tit_signup_launcher")[1].split("add_action('init'")[0]
    assert "tit_signup_confirm_notice()" in launcher
