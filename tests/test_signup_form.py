import itertools
import json
from pathlib import Path
import re
import subprocess

import pytest

HARNESS = Path(__file__).parent / 'php' / 'signup_form.php'


def run(case, *args):
    return json.loads(subprocess.check_output(['php', str(HARNESS), case, *args], text=True))


@pytest.mark.parametrize('bits', list(itertools.product((False, True), repeat=3)))
def test_consent_combinations(bits):
    selected = [k for k, checked in zip(('talent', 'layoff', 'articles'), bits) if checked]
    result = run('submit', json.dumps(selected), 'configured')
    if not selected:
        assert result['status'] == 400
        assert result['rows'] == result['calls'] == []
        return
    assert result['status'] == 200
    assert result['rows'][0]['status'] == 'awaiting'
    assert list(json.loads(result['rows'][0]['consent'])) == selected
    assert [call[0] for call in result['calls'][:-1]] == [
        f'/api/lists/{list_id}' for key, list_id in [('talent', 16), ('layoff', 9), ('articles', 4)] if key in selected]
    assert result['calls'][-1][0] == '/api/public/subscription'
    assert set(result['calls'][-1][1]) == {'email', 'list_uuids'}
    assert result['calls'][-1][1]['list_uuids'] == [
        f'00000000-0000-4000-8000-{list_id:012d}'
        for key, list_id in [('talent', 16), ('layoff', 9), ('articles', 4)] if key in selected]


@pytest.mark.parametrize('mode,call_count', [('unconfigured', 0), ('single', 1), ('provider_error', 2)])
def test_holds_pending_when_double_opt_in_unavailable(mode, call_count):
    result = run('submit', '["talent"]', mode)
    assert result['status'] == 202
    assert result['rows'][0]['status'] == 'pending'
    assert len(result['calls']) == call_count


def test_feedback_and_retry_are_atomic():
    result = run('feedback', '["talent"]', 'configured')
    assert result['status'] == result['retry_status'] == 200
    assert len(result['rows']) == 1
    assert [(row['kind'], row['suggestion']) for row in result['feedback']] == [
        ('place', 'Lisbon'), ('industry', 'Agriculture'), ('role', 'Supervisor'), ('place', 'Madrid')]
    assert len(result['calls']) == 2


def test_feedback_write_failure_rolls_back_and_sends_nothing():
    result = run('feedback_failure', '["talent"]', 'configured')
    assert result['status'] == 503
    assert result['rows'] == result['calls'] == result['feedback'] == []


@pytest.mark.parametrize('case', ['unknown', 'invalid_place', 'missing_suggestion', 'form_version'])
def test_rejects_unrecognized_or_incomplete_input(case):
    result = run(case, '["talent"]', 'configured')
    assert result['status'] == 400
    assert result['rows'] == result['calls'] == []


def test_two_forms_render_with_distinct_labels_and_no_default_consent():
    html = subprocess.check_output(['php', str(HARNESS), 'render'], text=True)
    ids = re.findall(r' id="([^"]+)"', html)
    assert len(ids) == len(set(ids))
    assert html.count('type="checkbox"') == 6
    assert not re.search(r'<input[^>]*\bchecked\b', html)
    assert html.count('>Not listed<') == 8
    assert 'listmonk' not in html.lower()


def test_known_placements_use_the_s1_form():
    result = run('placements')
    assert result['header'] == '<header>Navigation</header>'  # no stray launcher button
    assert 'Email updates' not in result['header'] + result['tracker']
    assert 'Choose your emails' not in result['tracker']
    assert '>Email digest<' in result['tracker']
    assert 'id="alt-digest"' in result['tracker']
    assert '<select' not in result['tracker']
    assert 'data-placement="footer"' in result['footer']
    assert 'utm_campaign=newsletter' not in result['footer']
    assert result['tracker_footer'] == '<footer></footer>'
    assert result['footer_on_post'] == '<footer></footer>'  # the article already ends with its own form
    assert 'data-placement="article"' in result['article']
    assert 'data-placement="legacy-shortcode"' in result['legacy']
    assert result['with_shortcode'] == result['legacy']


def test_place_picker_loads_the_shared_location_file_instead_of_printing_options():
    tracker = run('fragment')['html']
    legacy = run('placements')['legacy']
    for form in (tracker, legacy):
        assert 'data-locations="/wordpress-plugin/talent-intelligence-tracker/assets/locations.v1.json?v=fixture"' in form
        assert not re.search(r'<option value="[A-Z]{2}"', form)
        assert form.count('<option value="other">Not listed</option>') == 4
        assert '<option value="agriculture">Agriculture</option>' in form
        assert '<option value="administrative">Administrative</option>' in form


@pytest.mark.parametrize('case', ['sync', 'sync_retry'])
def test_sync_waits_for_confirmation_and_patches_only_tit_attributes(case):
    result = run(case, '["talent"]', 'configured')
    assert result['before_confirmation'] == 'awaiting'
    assert result['rows'][0]['status'] == 'synced'
    segments = {'place': 'DE', 'city': '', 'metro': '', 'state': '', 'country': 'DE', 'region': 'europe',
                'other_places': ['JP'], 'industry': 'finance', 'role': ''}
    assert result['attribs'] == {'unrelated': 'keep', 'tit_signup': segments}
    patches = [call for call in result['sync_calls'] if call[0] == 'PATCH']
    assert patches == [['PATCH', '/api/subscribers/42', {'attribs': {'tit_signup': segments}}]] * (
        2 if case == 'sync_retry' else 1)
    if case == 'sync_retry':
        assert result['after_error'] == 'awaiting'


@pytest.mark.parametrize('case', ['already_confirmed', 'old_membership', 'wrong_list'])
def test_sync_requires_a_fresh_confirmed_membership_on_the_same_list(case):
    result = run(case, '["talent"]', 'configured')
    assert result['rows'][0]['status'] == ('requested' if case == 'already_confirmed' else 'awaiting')
    assert result['attribs'] == {'unrelated': 'keep'}
    assert not any(call[0] == 'PATCH' for call in result['sync_calls'])


@pytest.mark.parametrize('field', ['place', 'industry', 'role'])
@pytest.mark.parametrize('lists', ['["articles"]', '["talent"]', '["layoff"]', '["articles","talent"]'])
def test_signup_saves_with_only_an_email_and_a_choice_of_emails(field, lists):
    result = run(field, lists, 'configured')
    assert result['status'] == 200
    assert len(result['rows']) == 1
    assert field not in json.loads(result['rows'][0]['preferences'])


def test_the_email_box_comes_before_the_optional_profile_fields_and_none_is_required():
    html = subprocess.check_output(['php', str(HARNESS), 'render'], text=True)
    first = html.split('</section>')[0]
    assert first.index('type="email"') < first.index('City or region')
    assert not re.search(r'<select[^>]*\brequired\b', first)


def test_other_places_are_limited_by_request_size_instead_of_chip_count():
    result = run('many_places', '["talent"]', 'configured')
    assert result['status'] == 200
    assert len(json.loads(result['rows'][0]['preferences'])['other']) == 101
    oversized = run('oversized', '["talent"]', 'configured')
    assert oversized['status'] == 400
    assert oversized['rows'] == oversized['calls'] == []


def test_consent_rows_show_a_bold_label_then_a_muted_description_and_plain_privacy_copy():
    html = run('fragment')['html']
    assert '<strong>Hiring news</strong> <span class="tit-signup-detail">companies that are growing, raising money or opening offices</span>' in html
    assert '<strong>Layoffs</strong> <span class="tit-signup-detail">documented job cuts by company and place</span>' in html
    assert '<strong>Career articles</strong>' in html
    assert "We'll send you one email to confirm. Each email comes once a week, and you can unsubscribe anytime. We save your choices and the date you signed up." in html
    assert 'WordPress' not in html


def test_branded_confirmation_sends_no_listmonk_opt_in_and_syncs_after_confirm():
    result = run('branded', '["talent","articles"]', 'configured')
    assert result['status'] == 200
    assert result['calls'] == []
    assert result['alt_prefs']['consent_talent'] == 1 and result['alt_prefs']['consent_layoff'] == 0
    assert result['alt_prefs']['consent_articles'] == 1
    assert result['rows'][0]['status'] == 'synced'
    assert result['attribs']['tit_signup']['country'] == 'DE'
    assert result['attribs']['unrelated'] == 'keep'


def test_saved_signup_without_confirmation_mail_stays_pending_and_alerts_once():
    result = run('branded_stuck', '["talent"]', 'configured')
    assert result['status'] == 202
    assert result['rows'][0]['status'] == 'pending'
    assert len(result['mails']) == 1
    assert 'no confirmation sent' in result['mails'][0][1]


def test_stuck_pending_signups_are_retried_by_the_watch_and_reported():
    """A pending row is never retried by the form (same request id answers 202), so the watch retries it."""
    src = (Path(__file__).resolve().parents[1] / "wordpress-plugin" / "talent-intelligence-tracker" / "includes" / "signup-branded.php").read_text(encoding="utf-8")
    retry = src.index("never retried by the form")
    alert = src.index("saved but no confirmation sent")
    assert retry < src.index("SELECT COUNT(*) FROM $table WHERE status = 'pending'") < alert
    assert "tit_signup_branded_confirm($r['email'], $consent)" in src
    assert "array('status' => 'branded')" in src[retry:alert]
    assert "retried" in src[alert:]


def test_a_successful_retry_mails_the_owner_as_proof():
    src = (Path(__file__).resolve().parents[1] / "wordpress-plugin" / "talent-intelligence-tracker" / "includes" / "signup-branded.php").read_text(encoding="utf-8")
    assert "now have their confirmation mail" in src
    assert src.index("now have their confirmation mail") < src.index("saved but no confirmation sent")
    assert "$retry['sent'] > 0" in src


def test_signup_status_counts_pending_by_age_and_leaks_no_address():
    result = run('status')
    assert result['status'] == 200
    data = result['data']
    assert data['by_status']['pending'] == {'under_15m': 1, 'to_24h': 1, 'to_7d': 1, 'over_7d': 2}
    assert data['by_status']['branded'] == {'over_7d': 1}
    assert data['by_status']['synced'] == {'under_15m': 1}
    assert data['pending_over_7d'] == 2
    assert data['pending_stuck'] == 4
    assert 'example.test' not in result['json'] and 'secret' not in result['json']


def test_signup_status_route_is_keyed_not_public():
    source = (Path(__file__).parent.parent / 'wordpress-plugin' / 'talent-intelligence-tracker'
              / 'includes' / 'signup-status.php').read_text()
    assert "'permission_callback' => function_exists('tit_api_permission') ? 'tit_api_permission' : '__return_false'" in source
    assert '__return_true' not in source


def test_signup_status_is_unknown_not_zero_when_the_query_fails():
    result = run('status', 'broken')
    assert result['status'] == 503
    assert result['data'] == {'code': 'unreadable'}


def test_the_form_says_what_it_offers_in_plain_words():
    html = run('fragment')['html']
    for text in ("See who&#039;s hiring and who&#039;s cutting jobs near you", 'Free emails. Pick the ones you want.',
                 'Email address', 'Which emails would you like?', 'Make it about you', 'Job title',
                 '+ Add another place', '>Sign me up<'):
        assert text in html or text.replace('&#039;', "'") in html, text
    assert 'Send me the confirmation' not in html and 'Get hiring signals' not in html


def test_a_new_submission_records_the_current_version_and_its_wording():
    row = run('submit', '["talent","layoff","articles"]', 'configured')['rows'][0]
    assert row['form_version'] == 's1-v2'
    consent = json.loads(row['consent'])
    assert consent['talent'].startswith('Hiring news: ') and consent['layoff'].startswith('Layoffs: ')
    assert consent['articles'].startswith('Career articles: ')


def test_a_page_cached_before_the_change_keeps_the_wording_its_visitor_saw():
    result = run('legacy_version', '["talent","layoff","articles"]', 'configured')
    assert result['status'] == 200
    row = result['rows'][0]
    assert row['form_version'] == 's1-v1'
    assert json.loads(row['consent']) == {
        'talent': 'Weekly hiring signals: funding, new offices and roles near you',
        'layoff': 'Layoff tracker, weekly: verified layoffs near you',
        'articles': 'Blog, weekly: news and hiring articles'}
