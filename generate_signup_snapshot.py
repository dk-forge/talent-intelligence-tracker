#!/usr/bin/env python3
"""Build the S1 picker snapshot from committed evidence, without network or writes to SQLite."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from datetime import date, timedelta
import json
from pathlib import Path
import sqlite3

from pipeline import vocab

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / 'wordpress-plugin/talent-intelligence-tracker/data/signup-options.json'


def build(db, boards, day, roles):
    countries = {country for (country,) in db.execute(
        'SELECT DISTINCT country FROM signals WHERE is_current = 1') if country in vocab.COUNTRY_NAMES}
    active = Counter()
    employers = defaultdict(set)
    for board in boards.values():
        last = board.get('last', {})
        employer = board.get('company_key')
        if board.get('status') != 'ok' or last.get('date') != str(day) or not employer:
            continue
        for key, count in last.get('places', {}).items():
            kind, _, value = key.partition(':')
            city = vocab.normalize_city(value) if kind == 'city' else None
            country = city[2] if city else value if kind == 'country' else None
            if country not in countries or count <= 0:
                continue
            keys = [country]
            if city:
                keys.append(f'{country}:{city[0]}')
            for place in keys:
                active[place] += count
                employers[place].add(employer)

    new_roles = defaultdict(set)
    for role in roles:
        city = vocab.normalize_city(role.get('city', ''))
        if (city and city[2] == role.get('country') and role.get('url')
                and str(day - timedelta(days=6)) <= role.get('posted', '') <= str(day)):
            new_roles[f'{city[2]}:{city[0]}'].add(role['url'])

    places = {}
    for country in sorted(countries, key=vocab.COUNTRY_NAMES.get):
        if active[country] < 500 or len(employers[country]) < 15:
            continue
        cities = sorted(key for key in new_roles if key.startswith(f'{country}:')
                        and active[key] >= 500 and len(employers[key]) >= 15
                        and len(new_roles[key]) >= 40)
        for key in cities or [country]:
            places[key] = {'country': country, 'label': vocab.COUNTRY_NAMES[country],
                           'city': key.partition(':')[2]}
    return {
        'as_of': str(day),
        'dated_roles_available': bool(roles),
        'places': places,
        'industry': {key: key.replace('_', ' ').capitalize() for key in vocab.INDUSTRIES},
        'role': {key: vocab.FUNCTION_LABELS[key] for key in vocab.FUNCTIONS},
    }


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--db', type=Path, default=ROOT / 'data/talent_intel.db')
    parser.add_argument('--boards', type=Path, default=ROOT / 'data/ats_board_state.json')
    parser.add_argument('--roles', type=Path, help='Optional same-day open_roles_today.json')
    parser.add_argument('--output', type=Path, default=OUTPUT)
    args = parser.parse_args()
    state = json.loads(args.boards.read_text())
    day = date.fromisoformat(max(state['open_roles_trend']))
    roles = []
    if args.roles:
        capture = json.loads(args.roles.read_text())
        if capture['checked_on'] != str(day):
            parser.error('the roles capture and board snapshot must be from the same day')
        roles = capture['roles']
    with sqlite3.connect(f'{args.db.resolve().as_uri()}?mode=ro', uri=True) as db:
        snapshot = build(db, state['boards'], day, roles)
    args.output.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2) + '\n')
    print(f"{day}: {len(snapshot['places'])} places, {len(snapshot['industry'])} industries, "
          f"{len(snapshot['role'])} role families")


if __name__ == '__main__':
    main()
