"""The columns added while the 2026 backfill was mid-flight.

A column added after the backfill lands is NULL on every one of those rows
forever: nothing re-reads an article we have already paid to classify. So these
went in under time pressure, and these tests are what stands in for the slow
review that pressure did not allow.

Written on unittest rather than pytest on purpose: pytest is not installed on
the machine that runs these, so a pytest-only test file is a test file that
never runs.
"""

import sqlite3
import sys
import tempfile
import types
import unittest
from pathlib import Path

# publish.py imports requests at module scope but only calls it inside a
# function, and requests may not be installed on the machine that runs these
# tests. A stub keeps the payload allowlist testable here: skipping it instead
# would mean the one test that catches "new column, forgot to send it" never
# runs. Prefer the REAL library when it IS installed: a bare ModuleType here
# shadows it for every module imported later in this process, and collectors
# subclass requests.RequestException at import time, so this file alone failed
# 17 tests while the full suite (which imports real requests first) passed.
try:
    import requests  # noqa: F401
except ImportError:
    _requests_stub = types.ModuleType("requests")
    _requests_stub.RequestException = Exception
    sys.modules.setdefault("requests", _requests_stub)

from pipeline import publish, schema, validate, vocab  # noqa: E402


class FundingUsdParser(unittest.TestCase):
    """funding_amount holds display strings, so nothing could sum, sort or
    chart funding at all. These are the exact values sitting in the live table
    on the day the column was added."""

    def test_live_values(self):
        cases = {
            "$3.6M": 3_600_000,
            "$10M": 10_000_000,
            "$1.45 Million": 1_450_000,
            "$130 Million": 130_000_000,
            "$1,000.0 million": 1_000_000_000,
            "$9.9 billion": 9_900_000_000,
            "$200,000": 200_000,
            "$6.0 million": 6_000_000,
            "$50.0 million": 50_000_000,
            "$71M": 71_000_000,
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(vocab.parse_funding_usd(text), expected)

    def test_suffix_spellings(self):
        for text in ("$2.5bn", "$2.5 billion", "USD 2.5B", "US$2.5bn"):
            with self.subTest(text=text):
                self.assertEqual(vocab.parse_funding_usd(text), 2_500_000_000)
        self.assertEqual(vocab.parse_funding_usd("$500K"), 500_000)
        self.assertEqual(vocab.parse_funding_usd("$500 thousand"), 500_000)

    def test_non_usd_is_null_not_converted(self):
        """We would have to pick an exchange rate, and a made-up rate on a
        historical round is a made-up number."""
        for text in ("€5M", "EUR 5 million", "£12.5M", "GBP 12.5 million",
                     "¥800 million", "C$4M", "A$30 million", "₹50 crore",
                     "CHF 10M", "SEK 200 million"):
            with self.subTest(text=text):
                self.assertIsNone(vocab.parse_funding_usd(text))

    def test_us_dollar_prefixes_are_still_usd(self):
        """'US$' contains 'S$', which is the Singapore dollar. Stripping the
        US marker first is what stops a US figure reading as Singaporean."""
        self.assertEqual(vocab.parse_funding_usd("US$10M"), 10_000_000)
        self.assertEqual(vocab.parse_funding_usd("USD 10 million"), 10_000_000)

    def test_junk_is_null(self):
        for text in ("", None, "undisclosed", "not disclosed", "several million",
                     "n/a", "-", "an eight-figure sum"):
            with self.subTest(text=text):
                self.assertIsNone(vocab.parse_funding_usd(text))

    def test_a_range_follows_the_stated_policy(self):
        """This used to assert 5,000,000 and call it "the same rule the sibling
        uses for headcounts". The rule was real; it just was not what the parser
        did. It held for '$5M to $10M', where the first end carries its own
        scale word, and not for '$20-25 million', where the scale word sits at
        the far end and the first end therefore read as twenty dollars. One
        stored a low end nothing marked as a low end, the other hit the
        plausibility floor, and nobody chose either.

        A range is now one named outcome across every typography
        (vocab.FUNDING_RANGE_POLICY, default 'refuse' — a summed column should
        not carry an unmarked low end). tests/test_funding_amount_parsing.py
        holds every shape; this keeps the sibling-facing case honest.
        """
        expected = 5_000_000 if vocab.FUNDING_RANGE_POLICY == "low_end" else None
        self.assertEqual(vocab.parse_funding_usd("$5M to $10M"), expected)

    def test_implausible_values_are_rejected(self):
        self.assertIsNone(vocab.parse_funding_usd("$0"))
        self.assertIsNone(vocab.parse_funding_usd("$500 trillion"))


class Vocabularies(unittest.TestCase):
    def test_funding_stage(self):
        cases = {
            "seed": "seed", "Seed round": "seed", "seed funding": "seed",
            "pre-seed": "pre_seed", "Pre Seed": "pre_seed", "angel": "pre_seed",
            "Series A": "series_a", "series a": "series_a", "A round": "series_a",
            "Series B": "series_b", "Series C": "series_c",
            "Series D": "series_d_plus", "Series E": "series_d_plus",
            "series f": "series_d_plus", "late stage": "series_d_plus",
            "growth equity": "growth", "private equity": "growth",
            "venture debt": "debt", "debt financing": "debt",
            "government grant": "grant", "grant": "grant",
            "IPO": "ipo", "initial public offering": "ipo",
            "strategic investment": "other", "other": "other",
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(vocab.normalize_funding_stage(text), expected)

    def test_funding_stage_rejects_what_it_does_not_know(self):
        for text in ("", None, "a big round", "crowdfunding-ish", "series"):
            with self.subTest(text=text):
                self.assertIsNone(vocab.normalize_funding_stage(text or ""))

    def test_every_stage_normalises_to_itself(self):
        for value in vocab.FUNDING_STAGES:
            self.assertEqual(vocab.normalize_funding_stage(value), value)

    def test_work_mode(self):
        cases = {
            "remote": "remote", "fully remote": "remote", "work from home": "remote",
            "hybrid": "hybrid", "hybrid working": "hybrid",
            "onsite": "onsite", "on-site": "onsite", "in office": "onsite",
            "rto_mandate": "rto_mandate", "RTO": "rto_mandate",
            "return to office": "rto_mandate", "return-to-office": "rto_mandate",
            "flexible": "flexible", "flexible working": "flexible",
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(vocab.normalize_work_mode(text), expected)
        self.assertIsNone(vocab.normalize_work_mode("four day week"))
        self.assertIsNone(vocab.normalize_work_mode(""))

    def test_every_work_mode_normalises_to_itself(self):
        for value in vocab.WORK_MODES:
            self.assertEqual(vocab.normalize_work_mode(value), value)

    def test_employer_type(self):
        cases = {
            "public": "public", "publicly traded": "public", "listed": "public",
            "private": "private", "privately held": "private",
            "startup": "startup", "start-up": "startup", "venture backed": "startup",
            "government": "government", "public sector": "government",
            "nonprofit": "nonprofit", "non-profit": "nonprofit", "charity": "nonprofit",
            "education": "education", "university": "education",
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(vocab.normalize_employer_type(text), expected)
        self.assertIsNone(vocab.normalize_employer_type("cooperative"))
        self.assertIsNone(vocab.normalize_employer_type(""))

    def test_every_employer_type_normalises_to_itself(self):
        for value in vocab.EMPLOYER_TYPES:
            self.assertEqual(vocab.normalize_employer_type(value), value)

    def test_headcount_scope(self):
        cases = {
            "new_roles": "new_roles", "new roles": "new_roles",
            "new jobs": "new_roles", "jobs created": "new_roles",
            "total_workforce": "total_workforce", "total workforce": "total_workforce",
            "company wide": "total_workforce", "global workforce": "total_workforce",
            "single_site": "single_site", "single site": "single_site",
            "plant": "single_site",
            "affected": "affected", "roles affected": "affected",
            "jobs cut": "affected", "redundancies": "affected",
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(vocab.normalize_headcount_scope(text), expected)
        self.assertIsNone(vocab.normalize_headcount_scope("some people"))
        self.assertIsNone(vocab.normalize_headcount_scope(""))

    def test_every_headcount_scope_normalises_to_itself(self):
        for value in vocab.HEADCOUNT_SCOPES:
            self.assertEqual(vocab.normalize_headcount_scope(value), value)

    def test_every_vocabulary_has_a_label(self):
        """A value with no label reaches the page as a raw storage token, and
        'series_d_plus' is not English."""
        pairs = (
            (vocab.FUNDING_STAGES, vocab.FUNDING_STAGE_LABELS),
            (vocab.WORK_MODES, vocab.WORK_MODE_LABELS),
            (vocab.EMPLOYER_TYPES, vocab.EMPLOYER_TYPE_LABELS),
            (vocab.HEADCOUNT_SCOPES, vocab.HEADCOUNT_SCOPE_LABELS),
        )
        for values, labels in pairs:
            self.assertEqual(set(values), set(labels))
            for label in labels.values():
                self.assertNotIn("_", label)


NEW_COLUMNS = (
    "funding_amount_usd", "funding_stage", "effective_date", "ticker", "cik",
    "work_mode", "employer_type", "headcount_scope",
)


class Migration(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def _old_database(self, name="old.db"):
        """A database created before any of these columns existed."""
        db = self.tmp / name
        old = schema.TABLES
        for column in NEW_COLUMNS:
            old = "\n".join(
                line for line in old.splitlines()
                if not line.strip().startswith(column + " ")
            )
        raw = sqlite3.connect(db)
        raw.executescript(old)
        return db, raw

    def test_migration_adds_every_new_column(self):
        db, raw = self._old_database()
        raw.close()
        check = sqlite3.connect(db)
        before = {r[1] for r in check.execute("PRAGMA table_info(signals)")}
        check.close()
        self.assertFalse(set(NEW_COLUMNS) & before)

        conn = schema.connect(db)
        after = {r[1] for r in conn.execute("PRAGMA table_info(signals)")}
        self.assertLessEqual(set(NEW_COLUMNS), after)
        conn.close()

    def test_old_rows_survive_and_stay_null(self):
        """Never backfilled with guesses. An old row says 'we do not know',
        which is queryable; a guessed value is not."""
        db, raw = self._old_database("rows.db")
        raw.execute(
            "INSERT INTO signals (signal_id, headline, summary, talent_readthrough,"
            " company, company_key, pillar, signal_direction, confidence, source_url,"
            " source_name, captured_at, as_of, content_hash, collector)"
            " VALUES ('x','h','s','t','Acme','acme','company_development','hiring',"
            " 'reported','https://e.com/a','E','2026-01-01','2026-01-01','hash','c')"
        )
        raw.commit()
        raw.close()

        conn = schema.connect(db)
        row = conn.execute(
            f"SELECT company, {', '.join(NEW_COLUMNS)} FROM signals"
        ).fetchone()
        self.assertEqual(row["company"], "Acme")
        for column in NEW_COLUMNS:
            self.assertIsNone(row[column], column)
        conn.close()

    def test_migration_is_idempotent(self):
        db = self.tmp / "twice.db"
        schema.connect(db).close()
        conn = schema.connect(db)  # would raise "duplicate column" if unguarded
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM signals").fetchone()[0], 0)
        conn.close()


class FundingUsdBackfill(unittest.TestCase):
    """The one new column that IS backfilled, because it invents nothing: it
    re-parses a string we already collected."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.db = Path(self._tmp.name) / "backfill.db"

    def _insert(self, conn, signal_id, funding):
        conn.execute(
            "INSERT INTO signals (signal_id, headline, summary, talent_readthrough,"
            " company, company_key, pillar, signal_direction, confidence, source_url,"
            " source_name, captured_at, as_of, content_hash, collector, funding_amount)"
            " VALUES (?,'h','s','t','Acme','acme','company_development','neutral',"
            " 'reported','https://e.com/a','E','2026-01-01','2026-01-01',?,'c',?)",
            (signal_id, signal_id, funding),
        )

    def test_backfills_from_the_stored_string(self):
        conn = schema.connect(self.db)
        self._insert(conn, "a", "$3.6M")
        self._insert(conn, "b", "$1.45 Million")
        self._insert(conn, "c", "€5M")
        self._insert(conn, "d", None)
        conn.commit()

        filled = schema.backfill_funding_usd(conn)
        self.assertEqual(filled, 2)

        got = dict(conn.execute(
            "SELECT signal_id, funding_amount_usd FROM signals"
        ).fetchall())
        self.assertEqual(got["a"], 3_600_000)
        self.assertEqual(got["b"], 1_450_000)
        self.assertIsNone(got["c"])  # non-USD: never converted at a guessed rate
        self.assertIsNone(got["d"])
        conn.close()

    def test_backfill_is_idempotent_and_never_overwrites(self):
        conn = schema.connect(self.db)
        self._insert(conn, "a", "$3.6M")
        conn.commit()
        schema.backfill_funding_usd(conn)

        # A hand-corrected value must survive a second pass.
        conn.execute("UPDATE signals SET funding_amount_usd = 1 WHERE signal_id = 'a'")
        self.assertEqual(schema.backfill_funding_usd(conn), 0)
        self.assertEqual(
            conn.execute("SELECT funding_amount_usd FROM signals").fetchone()[0], 1
        )
        conn.close()

    def test_connect_runs_the_backfill(self):
        """Wired into connect() because a migration script someone has to
        remember is a migration that stops running."""
        conn = schema.connect(self.db)
        self._insert(conn, "a", "$130 Million")
        conn.commit()
        conn.close()

        conn = schema.connect(self.db)
        self.assertEqual(
            conn.execute("SELECT funding_amount_usd FROM signals").fetchone()[0],
            130_000_000,
        )
        conn.close()


def _raw(**overrides):
    base = {
        "raw_text": "Apple (NASDAQ: AAPL) said Tim Cook will step down as chief "
                    "executive in September. The company employs 164000 people "
                    "worldwide and is ending its remote work policy.",
        "headline": "Apple names a successor to Tim Cook",
        "source_url": "https://www.reuters.com/technology/2026/07/20/apple-cook/",
        "source_name": "Reuters",
        "published_date": "2026-07-20",
    }
    base.update(overrides)
    return base


def _classified(**overrides):
    base = {
        "company": "Apple",
        "pillar": "leadership_change",
        "signal_direction": "neutral",
        "confidence": "reported",
        "headline": "Apple names a successor to Tim Cook",
        "summary": "Tim Cook will step down as chief executive in September.",
        "talent_readthrough": "Apple's next chief executive takes over in September.",
    }
    base.update(overrides)
    return base


class SignalFields(unittest.TestCase):
    def build(self, **overrides):
        raw_overrides = overrides.pop("_raw", {})
        return validate.build_signal(
            _classified(**overrides), _raw(**raw_overrides), "test"
        )

    def test_san_francisco_in_cordoba_is_not_california(self):
        publisher = "https://noticiasd.com/argentina/cordoba/san-francisco/store-opening"
        for city, country, url in (
            ("San Francisco", "US", publisher),
            ("San Francisco", "Argentina", "https://example.org/store"),
            ("San Francisco, Cordoba", None, "https://example.org/store"),
        ):
            with self.subTest(city=city, country=country):
                signal = self.build(city=city, country=country, state="CA",
                                    headquarters_city="San Francisco", _raw={"source_url": url})
                self.assertEqual((signal.city, signal.country, signal.region, signal.state),
                                 ("San Francisco, Córdoba", "AR", "Latin America", None))
                self.assertEqual(signal.hq_country, "US")

    def test_san_francisco_default_and_unrelated_routes_stay_in_california(self):
        for url in ("https://example.org/argentina/cordoba/san-francisco/store",
                    "https://noticiasd.com/argentina/cordoba/san-francisco-other/store",
                    "https://noticiasd.com/news/story?next=/argentina/cordoba/san-francisco/"):
            with self.subTest(url=url):
                signal = self.build(city="San Francisco", _raw={"source_url": url})
                self.assertEqual((signal.city, signal.country, signal.state), ("San Francisco", "US", "CA"))

    def test_lending_figures_are_not_employer_funding(self):
        for company, amount, source in (
            ("Moniepoint", "$700m", "Moniepoint disburses $700m to MSMEs, targets six regional offices"),
            ("Moniepoint", "$700m", "Moniepoint disbursed over $700m in MSME loans in 2025."),
            ("Baobab Microfinance Bank", "US$100 Million",
             "Baobab Reinforces Commitment to Nigeria as Loan Portfolio Surpasses US$100 Million"),
            ("Baobab", "$100m", "Baobab exceeded $100m in its gross loan portfolio in Nigeria."),
        ):
            with self.subTest(source=source):
                signal = self.build(company=company, headline=source, summary=source,
                                    funding_amount=amount, _raw={"raw_text": source})
                self.assertEqual(signal.headline, source)
                self.assertIsNone(signal.funding_amount)
                self.assertIsNone(signal.funding_amount_usd)
                self.assertIsNone(signal.money_basis)

    def test_lending_balance_needs_raise_evidence_for_the_same_company(self):
        source = "The loan book reached $100m. Atlas raised $100m. Apple did not raise $100m."
        signal = self.build(funding_amount="$100m", summary=source, _raw={"raw_text": source})
        self.assertIsNone(signal.funding_amount_usd)

    def test_loan_to_the_company_is_not_its_own_payout(self):
        source = "The bank disbursed $100m to Apple for expansion."
        signal = self.build(funding_amount="$100m", summary=source, _raw={"raw_text": source})
        self.assertEqual(signal.funding_amount_usd, 100_000_000)

    def test_lending_balance_preserves_qualified_raise(self):
        for qualifier in ("over", "about", "more than", "nearly", "approximately"):
            with self.subTest(qualifier=qualifier):
                source = f"Apple raised {qualifier} $100m in funding. Its loan book reached $100m."
                signal = self.build(funding_amount="$100m", summary=source, _raw={"raw_text": source})
                self.assertEqual(signal.funding_amount_usd, 100_000_000)
                self.assertEqual(signal.money_basis, "company_raise")

    def test_lending_distinct_employer_raise_survives(self):
        for amount in ("$100m", "$25m"):
            source = f"Apple raised {amount} in funding. Its loan book reached $100m."
            signal = self.build(funding_amount=amount, summary=source, _raw={"raw_text": source})
            self.assertEqual(signal.funding_amount, amount)
            self.assertEqual(signal.money_basis, "company_raise")

    def test_all_new_fields_default_to_none(self):
        signal = self.build()
        for column in NEW_COLUMNS:
            self.assertIsNone(getattr(signal, column), column)

    def test_effective_date_is_kept_when_the_month_is_in_the_text(self):
        """'Steps down in September' is a July article about a September event.
        Filing it under published_date answers the wrong question."""
        signal = self.build(effective_date="2026-09-01")
        self.assertEqual(signal.effective_date, "2026-09-01")

    def test_effective_date_is_dropped_when_the_month_is_not_in_the_text(self):
        """An inferred effective date is the same class of mistake as an
        inferred headcount."""
        signal = self.build(effective_date="2026-11-01")
        self.assertIsNone(signal.effective_date)

    def test_effective_date_equal_to_published_is_dropped(self):
        signal = self.build(effective_date="2026-07-20")
        self.assertIsNone(signal.effective_date)

    def test_effective_date_ignores_junk(self):
        for value in ("soon", "next quarter", "2026", "", None, "1902-01-01",
                      "0001-03-04"):
            with self.subTest(value=value):
                self.assertIsNone(self.build(effective_date=value).effective_date)

    def test_ticker_is_kept_only_when_the_text_prints_it(self):
        self.assertEqual(self.build(ticker="AAPL").ticker, "AAPL")
        self.assertEqual(self.build(ticker="NASDAQ: AAPL").ticker, "AAPL")
        self.assertIsNone(self.build(ticker="MSFT").ticker)
        self.assertIsNone(self.build(ticker="").ticker)

    def test_ticker_matching_is_case_sensitive(self):
        """A case-insensitive match lets a ticker of 'IT' or 'ON' be confirmed
        by any ordinary sentence."""
        signal = self.build(
            ticker="IT",
            _raw={"raw_text": "Acme said it will hire in Dublin. Reported by Reuters."},
        )
        self.assertIsNone(signal.ticker)

    def test_cik_comes_from_the_collector_not_the_model(self):
        signal = self.build(_raw={"cik": "0000320193"})
        self.assertEqual(signal.cik, "320193")
        self.assertIsNone(self.build(_raw={"cik": ""}).cik)
        self.assertIsNone(self.build(_raw={"cik": "not-a-cik"}).cik)

    def test_machine_units_cannot_substantiate_a_hiring_signal(self):
        for evidence in ("KDDI plans to deploy over 1000 robots in stores.",
                         "KDDIはロボット1,000台以上の導入を目指す。専門組織は300人。",
                         "KDDI plans to deploy 1,000+ robots and train 300 people."):
            with self.subTest(evidence=evidence), self.assertRaisesRegex(validate.Rejected, "machine"):
                self.build(company="KDDI", pillar="how_we_work", signal_direction="hiring",
                           headline="KDDI robotics rollout", summary="KDDI plans a robotics rollout.",
                           headcount="1,000", headcount_scope="new_roles",
                           _raw={"raw_text": evidence + " Retail and logistics sites are included."})

    def test_supplier_is_not_the_recipient_of_a_financing_facility(self):
        title = "Dangote Refinery to supply fuel under Afreximbank’s $10 billion African Financing deal"
        body = ("Dangote Refinery is expected to supply the initial fuel volumes under a "
                "$10 billion African fuel financing facility led by the African Export-Import Bank.")
        for source in (title, body, title + ". " + body,
                       body + " Another firm raised $10 billion.",
                       body + " Dangote Refinery did not raise $10 billion."):
            with self.subTest(source=source), self.assertRaisesRegex(validate.Rejected, "supplier"):
                self.build(company="Dangote Refinery", headline=title,
                           summary="Dangote Refinery has secured a $10 billion financing deal.",
                           funding_amount="$10 billion", _raw={"raw_text": source})

    def test_supplier_separate_raise_survives(self):
        for amount in ("$50 million", "$10 billion"):
            source = ("Apple will supply computers under a $10 billion financing facility. "
                      f"Apple raised {amount} in September.")
            signal = self.build(funding_amount=amount, summary=f"Apple raised {amount}.",
                                _raw={"raw_text": source})
            self.assertEqual(signal.funding_amount, amount)

    def test_supplier_same_amount_requires_independent_raise_by_named_company(self):
        facility = "Acme will supply computers under a $50 million financing facility. "

        def build_with(statement):
            return self.build(company="Acme", funding_amount="$50 million",
                              summary="Acme raised $50 million.", _raw={"raw_text": facility + statement})

        for statement in ("Acme raises $50 million in Series B funding.",
                          "Acme has raised an additional $50 million.",
                          "Acme secures a further $50 million in financing.",
                          "Acme closes a new $50 million round.",
                          "Acme receives another $50 million in Series B funding."):
            with self.subTest(statement=statement):
                signal = build_with(statement)
                self.assertEqual(signal.funding_amount_usd, 50_000_000)
                self.assertEqual(signal.money_basis, "company_raise")
        for statement in ("Acme receives $50 million in purchase orders under the facility.",
                          "Acme secures $50 million in supply contracts.",
                          "Acme closes a $50 million acquisition.",
                          "Acme receives another $50 million.",
                          "Acme secures a further $50 million.",
                          "Acme has not raised an additional $50 million.",
                          "Another firm raises $50 million in Series B funding.",
                          "Acme raises $5 million in Series B funding."):
            with self.subTest(statement=statement), self.assertRaisesRegex(validate.Rejected, "supplier"):
                build_with(statement)

    def test_project_impact_is_not_employer_hiring(self):
        title = "Brightness International opens AfriMall in Afienya, announces over 30,000 jobs"
        for body in ("The project had created more than 30,000 direct and indirect jobs.",
                     "The project will create 30000 direct & indirect jobs.",
                     "It will not hire 30,000 workers. The project supports 30,000 indirect jobs.",
                     "The investment supports 30,000 indirect jobs."):
            with self.subTest(body=body), self.assertRaisesRegex(validate.Rejected, "indirect"):
                self.build(company="Brightness International", headline=title, summary=title,
                           headcount=30000, headcount_scope="new_roles", signal_direction="hiring",
                           _raw={"headline": title, "raw_text": title + ". " + body})

    def test_distinct_employer_hiring_survives_an_impact_estimate(self):
        for count in (200, 30000):
            text = ("Apple supported 30,000 direct and indirect jobs last year. "
                    f"Apple will hire {count} employees in September.")
            signal = self.build(headcount=count, headcount_scope="new_roles",
                                signal_direction="hiring", _raw={"raw_text": text})
            self.assertEqual(signal.headcount, count)

    def test_past_hiring_can_independently_support_an_impact_count(self):
        impact = "Apple supported 30,000 direct and indirect jobs last year. "
        for verb in ("has hired", "recruited"):
            with self.subTest(verb=verb):
                text = impact + f"Apple {verb} 30,000 employees this year."
                signal = self.build(headcount=30000, headcount_scope="new_roles",
                                    signal_direction="hiring", _raw={"raw_text": text})
                self.assertEqual(signal.headcount, 30000)
        for denial in ("has not hired", "never recruited"):
            with self.subTest(denial=denial), self.assertRaisesRegex(validate.Rejected, "indirect"):
                text = impact + f"Apple {denial} 30,000 employees this year."
                self.build(headcount=30000, headcount_scope="new_roles",
                           signal_direction="hiring", _raw={"raw_text": text})

    def test_robot_variants_and_existing_staff_do_not_support_new_roles(self):
        for evidence, scope in (
            ("deploys 1,000 autonomous robots.", "new_roles"),
            ("deploys 1,000 warehouse robots.", "new_roles"),
            ("deploys 1,000 autonomous delivery robots.", "new_roles"),
            ("deploys 1,000 robot units.", "new_roles"),
            ("installs 1,000 robot arms.", "new_roles"),
            ("installs 1,000 industrial robotic arms.", "new_roles"),
            ("deploys 1,000 robotic arms and hires 300 workers.", "new_roles"),
            ("installs 1,000 robotic arms and will hire 300 robotic arm technicians.", "new_roles"),
            ("installs 1,000 robotic arms and will not hire 1,000 robotic arm technicians.", "new_roles"),
            ("installs 1,000 robot arms and employs 1,000 robot arm technicians.", "new_roles"),
            ("deploys 1,000 robots. It will not hire 1,000 workers.", "new_roles"),
            ("deploys 1,000 robots. No 1,000 new roles are planned.", "new_roles"),
            ("deploys 1,000 mobile robots.", "new_roles"),
            ("deploys 1,000 robots. It currently employs 1,000 people.", "new jobs"),
            ("deploys 1,000 robots. It trains 1,000 workers.", None),
            ("deploys 1,000 robots. It already employs 1,000 engineers.", "new_roles"),
            ("deploys 1,000 robots. It will not recruit 1,000 engineers.", "new_roles"),
            ("ロボット1,000台を導入。従業員は1,000名。", "new_roles"),
        ):
            with self.subTest(evidence=evidence), self.assertRaisesRegex(validate.Rejected, "machine"):
                self.build(headcount=1000, headcount_scope=scope, signal_direction="hiring",
                           _raw={"raw_text": "Apple robotics announcement. Apple " + evidence
                                 + " The company announced the change in September."})

    def test_robot_arm_installations_do_not_hide_real_hires(self):
        for evidence in ("is hiring 1,000 robotic arm technicians.",
                         "installs 1,000 robotic arms and will hire 1,000 workers.",
                         "installs 1,000 robotic arms and will hire 1,000 robotic arm technicians.",
                         "installs 1,000 robot arms and will hire 1,000 robot-arm technicians."):
            with self.subTest(evidence=evidence):
                signal = self.build(headcount=1000, headcount_scope="new_roles",
                                    signal_direction="hiring",
                                    _raw={"raw_text": "Apple " + evidence})
                self.assertEqual(signal.headcount, 1000)

    def test_negated_hiring_cannot_confirm_a_matching_machine_quantity(self):
        for denial in ("will not be hiring", "is not currently hiring",
                       "won’t be hiring", "isn't currently hiring",
                       "has never actually hired", "will not be adding over",
                       "has no plans to hire", "is not planning to hire"):
            with self.subTest(denial=denial), self.assertRaisesRegex(validate.Rejected, "machine"):
                self.build(headcount=1000, headcount_scope="new_roles", signal_direction="hiring",
                           _raw={"raw_text": f"Apple deploys 1,000 robots. It {denial} 1,000 workers."})

    def test_separate_hiring_evidence_can_match_a_robot_quantity(self):
        for hiring in ("will hire 1,000 people", "will create 1,000 new jobs",
                       "will hire over 1,000 employees", "will be hiring 1,000 workers",
                       "is currently hiring 1,000 workers", "plans to hire 1,000 workers",
                       "is hiring 1,000 engineers", "will recruit 1,000 workers",
                       "is recruiting 1,000 software engineers",
                       "is not closing. It will be hiring 1,000 workers",
                       "is hiring 1,000 robot technicians", "1,000人を新規採用", "1,000名を採用"):
            with self.subTest(hiring=hiring):
                signal = self.build(headcount=1000, headcount_scope="new_roles",
                                    signal_direction="hiring",
                                    _raw={"raw_text": "Apple deploys 1,000 robots. Apple " + hiring
                                          + " in September."})
                self.assertEqual(signal.headcount, 1000)

    def test_preserve_separately_supported_people_even_with_matching_robot_count(self):
        for people in ("1000人", "1,000名", "1,000 employees"):
            with self.subTest(people=people):
                signal = self.build(headcount=1000, headcount_scope="total_workforce",
                                    _raw={"raw_text": "Apple deploys 1,000 robots. Apple employs "
                                          + people + " across its manufacturing sites."})
                self.assertEqual(signal.headcount, 1000)

    def test_different_machine_quantity_and_robot_jobs_do_not_block_headcount(self):
        for evidence in ("ロボット1,000台を導入。300名を採用。", "Employs 300 robot technicians."):
            with self.subTest(evidence=evidence):
                signal = self.build(headcount=300, _raw={"raw_text": "Apple robotics update. "
                                    + evidence + " The company announced the change in September."})
                self.assertEqual(signal.headcount, 300)

    def test_percentage_alone_cannot_support_a_headcount(self):
        for rate in ("25%", "25 %", "25 percent", "25 per cent", "2.5%", "25％",
                     "25-percent", "25-per-cent", "25 percentage points", "25‑percent"):
            with self.subTest(rate=rate):
                signal = self.build(headcount=25, headcount_scope="new_roles",
                                    _raw={"raw_text": f"Apple expects hiring to rise by {rate} in September."})
                self.assertIsNone(signal.headcount)
                self.assertIsNone(signal.headcount_scope)

    def test_percentage_does_not_hide_a_separate_headcount(self):
        signal = self.build(headcount=25, headcount_scope="new_roles",
                            _raw={"raw_text": "Apple sales rose 25%. Apple will hire 25 workers in September."})
        self.assertEqual(signal.headcount, 25)

    def test_headcount_scope_needs_a_headcount(self):
        """A scope with no number describes nothing, and would put 'Total
        workforce' on a row that never said how many people that is."""
        with_number = self.build(headcount="164000", headcount_scope="total workforce")
        self.assertEqual(with_number.headcount, 164000)
        self.assertEqual(with_number.headcount_scope, "total_workforce")

        without = self.build(headcount_scope="total workforce")
        self.assertIsNone(without.headcount)
        self.assertIsNone(without.headcount_scope)

    def test_funding_usd_is_derived_not_asked_for(self):
        raw_text = "Holobiome raised $10M in a seed round in Boston."
        signal = self.build(
            funding_amount="$10M",
            funding_stage="Seed",
            summary="Holobiome raised $10M in a seed round.",
            _raw={"raw_text": raw_text},
        )
        self.assertEqual(signal.funding_amount, "$10M")   # quotable source form
        self.assertEqual(signal.funding_amount_usd, 10_000_000)
        self.assertEqual(signal.funding_stage, "seed")

    def test_funding_usd_is_null_when_the_string_is_rejected(self):
        """No accepted string, no number. The USD column can never carry a
        figure the verbatim column refused."""
        signal = self.build(funding_amount="$999M")  # not in the source text
        self.assertIsNone(signal.funding_amount)
        self.assertIsNone(signal.funding_amount_usd)

    def test_work_mode_and_employer_type_normalise(self):
        signal = self.build(work_mode="return to office", employer_type="publicly traded")
        self.assertEqual(signal.work_mode, "rto_mandate")
        self.assertEqual(signal.employer_type, "public")


class PublishPayload(unittest.TestCase):
    def test_every_new_column_is_sent_to_wordpress(self):
        """A column missing from the allowlist is invisible to the site however
        well it is populated locally."""
        for column in NEW_COLUMNS:
            self.assertIn(column, publish.FIELDS, column)

    def test_the_allowlist_only_names_real_columns(self):
        with tempfile.TemporaryDirectory() as tmp:
            conn = schema.connect(Path(tmp) / "fields.db")
            columns = {r[1] for r in conn.execute("PRAGMA table_info(signals)")}
            conn.close()
        self.assertLessEqual(set(publish.FIELDS), columns)

    def test_the_signal_dataclass_matches_the_allowlist(self):
        fields = set(validate.Signal.__dataclass_fields__)
        self.assertLessEqual(set(publish.FIELDS) - {"signal_id"}, fields | {"signal_id"})
        for column in NEW_COLUMNS:
            self.assertIn(column, fields, column)


if __name__ == "__main__":
    unittest.main()
