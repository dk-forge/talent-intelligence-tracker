#!/usr/bin/env python3
"""Read-only daily data feed for a tracker data post: counts and top items from the committed DB.

    python3 scripts/data_feed.py <out.json> [days=7]

Every number comes from the current rows of data/talent_intel.db. Figures with a money
meaning use money_basis = 'company_raise' only (pipeline/money_raised.py). No network.
"""
import json, sqlite3, sys, datetime as dt

out = sys.argv[1]
days = int(sys.argv[2]) if len(sys.argv) > 2 else 7
c = sqlite3.connect('file:data/talent_intel.db?mode=ro', uri=True)
c.row_factory = sqlite3.Row
since = (dt.date.today() - dt.timedelta(days=days)).isoformat()
W = "is_current=1 AND substr(coalesce(published_date,captured_at),1,10) >= ?"

def q(sql, *a): return [dict(r) for r in c.execute(sql, a)]

feed = {
    'generated': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'),
    'window_days': days, 'since': since,
    'total_current_signals': c.execute('SELECT count(*) FROM signals WHERE is_current=1').fetchone()[0],
    'in_window': c.execute(f'SELECT count(*) FROM signals WHERE {W}', (since,)).fetchone()[0],
    'by_pillar': q(f'SELECT pillar, count(*) n FROM signals WHERE {W} GROUP BY 1 ORDER BY n DESC', since),
    'by_country': q(f"SELECT country, count(*) n FROM signals WHERE {W} AND coalesce(country,'')<>'' GROUP BY 1 ORDER BY n DESC LIMIT 10", since),
    'by_industry': q(f"SELECT industry, count(*) n FROM signals WHERE {W} AND coalesce(industry,'')<>'' GROUP BY 1 ORDER BY n DESC LIMIT 10", since),
    'top_companies': q(f"SELECT company, count(*) n FROM signals WHERE {W} AND coalesce(company,'')<>'' GROUP BY company_key ORDER BY n DESC LIMIT 10", since),
    # One deal reported by several outlets is one raise: dedupe on company_key + amount.
    'company_raise_deals': c.execute(f"SELECT count(*) FROM (SELECT 1 FROM signals WHERE {W} AND money_basis='company_raise' AND funding_amount_usd IS NOT NULL GROUP BY company_key, funding_amount_usd)", (since,)).fetchone()[0],
    'company_raise_usd_sum_deduped': c.execute(f"SELECT sum(a) FROM (SELECT max(funding_amount_usd) a FROM signals WHERE {W} AND money_basis='company_raise' AND funding_amount_usd IS NOT NULL GROUP BY company_key, funding_amount_usd)", (since,)).fetchone()[0],
    'largest_raises': q(f"SELECT company, funding_amount_usd, count(*) outlets_reporting, funding_stage, headline, source_name, source_url, published_date FROM signals WHERE {W} AND money_basis='company_raise' AND funding_amount_usd IS NOT NULL GROUP BY company_key, funding_amount_usd ORDER BY funding_amount_usd DESC LIMIT 8", since),
    'caveat': 'Raises are deduped by company+amount but may still include fund closes (check headline). by_country covers only rows with a country; compare with in_window.',
    'with_country': c.execute(f'SELECT count(*) FROM signals WHERE {W} AND coalesce(country,\'\')<>\'\'', (since,)).fetchone()[0],
    'sample_headlines_with_sources': q(f"SELECT headline, company, pillar, country, published_date, source_name, source_url, confidence FROM signals WHERE {W} AND coalesce(source_url,'')<>'' ORDER BY published_date DESC LIMIT 15", since),
}
json.dump(feed, open(out, 'w'), indent=1, default=str)
print(json.dumps({k: feed[k] for k in ('in_window', 'with_country', 'company_raise_deals', 'company_raise_usd_sum_deduped')}))
