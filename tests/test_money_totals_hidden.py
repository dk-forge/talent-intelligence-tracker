"""The dollar totals stay off the public page until the rows behind them are corrected (29 Dec 2026)."""
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1] / "wordpress-plugin" / "talent-intelligence-tracker"
PHP = (PLUGIN / "includes" / "shortcodes.php").read_text()
JS = (PLUGIN / "assets" / "dashboard.js").read_text()


def test_the_server_gates_every_dollar_total_behind_one_switch():
    assert "function tit_money_totals_public()" in PHP
    assert "tit_money_totals_public() && ($money['total'] ?? 0) > 0" in PHP
    assert "if (tit_money_totals_public()) : ?>" in PHP
    assert "kind'] ?? 'count') !== 'money'" in PHP


def test_the_script_follows_the_server_and_draws_no_money_row_or_figure_when_the_cards_are_gone():
    assert "function moneyShown()" in JS
    assert "r.kind === 'money' && !moneyShown()" in JS
    assert "mt > 0 && moneyShown()" in JS
