import itertools
import json
from pathlib import Path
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
    assert result['rows'][0]['status'] == 'requested'
    assert list(json.loads(result['rows'][0]['consent'])) == selected
    assert [call[0] for call in result['calls'][:-1]] == [
        f'/api/lists/{list_id}' for key, list_id in [('talent', 16), ('layoff', 9), ('articles', 4)] if key in selected]
    assert result['calls'][-1][0] == '/api/public/subscription'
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
    import re
    ids = re.findall(r' id="([^"]+)"', html)
    assert len(ids) == len(set(ids))
    assert html.count('type="checkbox"') == 6
    assert not re.search(r'<input[^>]*\bchecked\b', html)
    assert html.count('>Not listed<') == 8
    assert 'listmonk' not in html.lower()


def test_known_placements_use_the_s1_form():
    result = run('placements')
    assert 'id="tit-signup-header"' in result['header']
    assert '?placement=header' in result['header']
    assert 'id="alt-digest"' in result['tracker']
    assert '<select' not in result['tracker']
    assert 'data-placement="footer"' in result['footer']
    assert 'utm_campaign=newsletter' not in result['footer']
    assert 'data-placement="article"' in result['article']
    assert 'data-placement="legacy-shortcode"' in result['legacy']
    assert result['with_shortcode'] == result['legacy']
