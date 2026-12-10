"""The shared place hierarchy: city -> metro -> state -> country -> world region."""
import hashlib
import json
from pathlib import Path
import subprocess

ASSETS = Path(__file__).parent.parent / 'wordpress-plugin' / 'talent-intelligence-tracker' / 'assets'
HARNESS = Path(__file__).parent / 'php' / 'locations.php'


def test_copy_matches_the_shared_source_pin():
    # Source of truth: dk-forge/asktherecruiter-sandbox shared/locations/locations.v1.json.
    # Update this pin and the copy together, never by hand-editing the JSON.
    digest = hashlib.sha256((ASSETS / 'locations.v1.json').read_bytes()).hexdigest()
    assert digest == (ASSETS / 'locations.v1.sha256').read_text().strip()


def city(data, name, country):
    return next(row[0] for row in data['cities'] if row[1] == name and row[2] == country)


def test_named_cities_resolve_through_the_php_helper():
    data = json.loads((ASSETS / 'locations.v1.json').read_text(encoding='utf-8'))
    wanted = {('Seattle', 'US'): ('US-WA', 'US', 'us'), ('Paris', 'FR'): ('FR-11', 'FR', 'europe'),
              ('Amsterdam', 'NL'): ('NL-07', 'NL', 'europe'), ('Rotterdam', 'NL'): ('NL-11', 'NL', 'europe'),
              ('Lyon', 'FR'): ('FR-84', 'FR', 'europe')}
    ids = [city(data, *key) for key in wanted]
    out = json.loads(subprocess.check_output(['php', str(HARNESS), *ids, 'US-TX'], text=True))
    for pid, (state, country, region) in zip(ids, wanted.values()):
        assert (out[pid]['state'], out[pid]['country'], out[pid]['region']) == (state, country, region)
    assert out[ids[0]]['metro'] == 'metro:greater-seattle'
    assert out['US-TX']['country'] == 'US' and out['US-TX']['region'] == 'us'
    assert out['chain'] == [ids[0], 'metro:greater-seattle', 'US-WA', 'US', 'us']


def test_unknown_ids_are_rejected_and_legacy_keys_still_work():
    out = json.loads(subprocess.check_output(['php', str(HARNESS), 'NL:Amsterdam', 'zz-nope'], text=True))
    assert out['NL:Amsterdam']['country'] == 'NL' and out['NL:Amsterdam']['city']
    assert out['zz-nope'] is None
