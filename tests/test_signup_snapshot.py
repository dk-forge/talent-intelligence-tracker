from datetime import date
import sqlite3

from generate_signup_snapshot import build


def test_city_gate_and_country_fallback():
    day = date(2026, 12, 4)
    with sqlite3.connect(':memory:') as db:
        db.execute('CREATE TABLE signals (country, is_current)')
        db.executemany('INSERT INTO signals VALUES (?, ?)', [('US', 1), ('GB', 1), ('CA', 0)])
        dates = {'San Francisco': '2026-11-28', 'London': '2026-11-27', 'Toronto': '2026-12-01'}
        boards = {
            f'board{i}': {'status': 'ok', 'company_key': f'employer{i}', 'last': {
                'date': str(day), 'places': {'city:San Francisco': 34, 'city:London': 34,
                                            'city:Toronto': 34}}}
            for i in range(15)
        }
        roles = [{'city': city, 'country': country, 'posted': dates[city], 'url': f'https://example.test/{city}/{i}'}
                 for city, country in [('San Francisco', 'US'), ('London', 'GB'), ('Toronto', 'CA')]
                 for i in range(40)]
        snapshot = build(db, boards, day, roles)
        assert set(snapshot['places']) == {'US:San Francisco', 'GB'}
        assert len(snapshot['industry']) == 18
        assert len(snapshot['role']) == 17
        assert set(build(db, boards, day, [])['places']) == {'US', 'GB'}
