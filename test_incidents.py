"""Tests for the Incidents rules (incidents.py) and their storage (storage.py)."""
import os
import tempfile
import unittest
from datetime import datetime, timedelta

import incidents as inc
import storage

FOUND = datetime(2026, 12, 1, 9, 0)
ORG = {"name": "Club Test", "gdpr_applies": "no", "adviser_name": "Ana", "adviser_email":
       "ana@example.ch"}
ALL_NO = {k: "no" for k in inc.RISK_QUESTIONS}


def incident(**fields):
    base = {"discovered_at": FOUND.isoformat(), "personal_data": "yes", "role": "controller",
            "effects": ["confidentiality"], "data_categories": ["identity"], "sensitive": [],
            "data_subjects": ["members"], "countries": [{"country": "Switzerland",
                                                         "people": 120}],
            "risk_answers": dict(ALL_NO, identifiable="yes"), "exceptions": []}
    base.update(fields)
    return base


def kinds(rows):
    return [inc.duty_key(r) for r in rows]


class RiskTest(unittest.TestCase):
    def test_no_personal_data_is_no_risk(self):
        self.assertEqual(inc.suggest_risk(incident(personal_data="no"))[0], inc.NONE)

    def test_encrypted_and_key_safe_is_no_risk(self):
        self.assertEqual(inc.suggest_risk(incident(encrypted="yes",
                                                   sensitive=["health"]))[0], inc.NONE)

    def test_encryption_does_not_help_when_data_was_also_deleted(self):
        level = inc.suggest_risk(incident(encrypted="yes", effects=["confidentiality",
                                                                    "availability"],
                                          sensitive=["health"]))[0]
        self.assertEqual(level, inc.HIGH)

    def test_sensitive_data_is_high_risk(self):
        level, reasons = inc.suggest_risk(incident(sensitive=["health"]))
        self.assertEqual(level, inc.HIGH)
        self.assertIn("health", reasons[0])

    def test_names_only_without_harm_is_a_risk_not_high(self):
        self.assertEqual(inc.suggest_risk(incident())[0], inc.RISK)

    def test_not_sure_counts_as_yes(self):
        level, reasons = inc.suggest_risk(incident(risk_answers={}, data_subjects=["minors"]))
        self.assertEqual(level, inc.HIGH)

    def test_data_on_darknet_is_high(self):
        answers = dict(ALL_NO, identifiable="yes", exposed="yes")
        self.assertEqual(inc.suggest_risk(incident(risk_answers=answers))[0], inc.HIGH)

    def test_recovered_without_harm_is_no_risk(self):
        answers = dict(ALL_NO, identifiable="yes", contained="yes")
        self.assertEqual(inc.suggest_risk(incident(risk_answers=answers))[0], inc.NONE)

    def test_confirmed_level_wins(self):
        self.assertEqual(inc.risk_level(incident(sensitive=["health"], risk_confirmed="risk")),
                         "risk")


class DutiesTest(unittest.TestCase):
    def test_no_personal_data_only_documentation(self):
        self.assertEqual(kinds(inc.duties(incident(personal_data="no"), ORG)), ["document"])

    def test_high_risk_swiss_only_fdpic_in_24_hours(self):
        rows = inc.duties(incident(risk_confirmed="high"), ORG)
        fdpic = next(r for r in rows if r["kind"] == inc.FDPIC)
        self.assertEqual(fdpic["requirement"], inc.REQUIRED)
        self.assertEqual(fdpic["due"], FOUND + timedelta(hours=24))
        self.assertNotIn("eu", " ".join(kinds(rows)))
        self.assertIn("people", kinds(rows))

    def test_risk_swiss_only_fdpic_is_voluntary(self):
        rows = inc.duties(incident(risk_confirmed="risk"), ORG)
        self.assertIn("fdpic_voluntary:Switzerland", kinds(rows))
        self.assertNotIn(inc.FDPIC, [r["kind"] for r in rows])

    def test_risk_with_eu_people_needs_each_eu_authority_in_72_hours(self):
        org = dict(ORG, gdpr_applies="yes")
        countries = [{"country": "France", "people": 10}, {"country": "Italy", "people": 3},
                     {"country": "Switzerland", "people": 100}]
        rows = inc.duties(incident(risk_confirmed="risk", countries=countries), org)
        eu = [r for r in rows if r["kind"] == inc.EU]
        self.assertEqual([r["country"] for r in eu], ["France", "Italy"])
        self.assertTrue(all(r["due"] == FOUND + timedelta(hours=72) for r in eu))
        self.assertIn("CNIL", eu[0]["note"])
        self.assertIn("9/2022", eu[0]["note"])
        self.assertNotIn(inc.FDPIC, [r["kind"] for r in rows])  # FADP: no duty below high risk

    def test_eu_establishment_means_one_lead_authority(self):
        org = dict(ORG, gdpr_applies="yes")
        countries = [{"country": "France", "people": 10}, {"country": "Italy", "people": 3}]
        rows = inc.duties(incident(risk_confirmed="risk", countries=countries,
                                   eu_establishment="Austria"), org)
        eu = [r for r in rows if r["kind"] == inc.EU]
        self.assertEqual(len(eu), 1)
        self.assertEqual(eu[0]["country"], "Austria")

    def test_gdpr_unsure_makes_eu_rows_to_check(self):
        rows = inc.duties(incident(risk_confirmed="risk",
                                   countries=[{"country": "Germany", "people": 2}]),
                          dict(ORG, gdpr_applies="unsure"))
        eu = next(r for r in rows if r["kind"] == inc.EU)
        self.assertEqual(eu["requirement"], inc.CHECK)

    def test_no_risk_means_no_notice(self):
        rows = inc.duties(incident(risk_confirmed="none",
                                   countries=[{"country": "France", "people": 2}]),
                          dict(ORG, gdpr_applies="yes"))
        self.assertEqual(kinds(rows), ["document", "other"])

    def test_people_informed_when_they_can_protect_themselves(self):
        answers = dict(ALL_NO, identifiable="yes", self_protect="yes")
        rows = inc.duties(incident(risk_confirmed="risk", risk_answers=answers), ORG)
        people = next(r for r in rows if r["kind"] == inc.PEOPLE)
        self.assertEqual(people["requirement"], inc.REQUIRED)
        self.assertIn("FADP art. 24 para. 4", people["basis"])

    def test_exception_removes_people_duty_and_disproportionate_asks_public_notice(self):
        base = dict(risk_confirmed="high", countries=[{"country": "France", "people": 5}])
        org = dict(ORG, gdpr_applies="yes")
        rows = inc.duties(incident(exceptions=["encrypted"], **base), org)
        self.assertEqual(next(r for r in rows if r["kind"] == inc.PEOPLE)["requirement"],
                         inc.NOT_NEEDED)
        rows = inc.duties(incident(exceptions=["disproportionate"], **base), org)
        people = next(r for r in rows if r["kind"] == inc.PEOPLE)
        self.assertEqual(people["requirement"], inc.REQUIRED)
        self.assertIn("public announcement", people["note"])

    def test_processor_only_tells_the_controller(self):
        rows = inc.duties(incident(role="processor", risk_confirmed="high",
                                   controller_name="Federation X", controller_hours=24,
                                   countries=[{"country": "France", "people": 5}]),
                          dict(ORG, gdpr_applies="yes"))
        self.assertEqual(kinds(rows), ["document", "controller"])
        self.assertEqual(rows[1]["due"], FOUND + timedelta(hours=24))
        self.assertIn("Federation X", rows[1]["title"])

    def test_processor_must_tell_even_without_risk(self):
        rows = inc.duties(incident(role="processor", risk_confirmed="none"), ORG)
        self.assertEqual(rows[1]["requirement"], inc.REQUIRED)

    def test_other_countries_get_a_check_row(self):
        rows = inc.duties(incident(countries=[{"country": "United Kingdom", "people": 4}]), ORG)
        self.assertIn("foreign:United Kingdom", kinds(rows))

    def test_unknown_personal_data_keeps_clocks_as_to_check(self):
        rows = inc.duties(incident(personal_data="unsure", sensitive=["health"]), ORG)
        self.assertEqual(next(r for r in rows if r["kind"] == inc.FDPIC)["requirement"],
                         inc.CHECK)

    def test_state_overdue_and_done(self):
        rows = inc.duties(incident(risk_confirmed="high"), ORG)
        fdpic = next(r for r in rows if r["kind"] == inc.FDPIC)
        later = FOUND + timedelta(hours=30)
        self.assertEqual(inc.duty_state(fdpic, [], later), "overdue")
        self.assertEqual(inc.duty_state(fdpic, [{"duty": "fdpic:Switzerland"}], later), "done")
        self.assertEqual(inc.countdown(FOUND + timedelta(hours=24), FOUND), "24 h left")

    def test_late_reason_only_for_eu_after_72_hours(self):
        rows = inc.duties(incident(risk_confirmed="risk",
                                   countries=[{"country": "France", "people": 1}]),
                          dict(ORG, gdpr_applies="yes"))
        eu = next(r for r in rows if r["kind"] == inc.EU)
        self.assertFalse(inc.needs_late_reason(eu, FOUND + timedelta(hours=71)))
        self.assertTrue(inc.needs_late_reason(eu, FOUND + timedelta(hours=73)))


class DraftTest(unittest.TestCase):
    def test_fdpic_draft_has_the_seven_points(self):
        rows = inc.duties(incident(risk_confirmed="high", description="Laptop stolen"), ORG)
        text = inc.draft(next(r for r in rows if r["kind"] == inc.FDPIC),
                         incident(description="Laptop stolen"), ORG)
        for letter in "abcdefg":
            self.assertIn(f"\n{letter}. ", "\n" + text)
        self.assertIn("Ana", text)

    def test_texts_never_say_nlpd(self):
        texts = [inc.INTRO] + [q + a + s for q, a, s in inc.FAQ]
        rows = inc.duties(incident(role="processor"), ORG) + inc.duties(
            incident(risk_confirmed="high"), ORG)
        texts += [inc.draft(r, incident(), ORG) for r in rows]
        texts += [r["basis"] + r["note"] for r in rows]
        self.assertFalse(any("nLPD" in t or "nlpd" in t.lower() for t in texts))


class IncidentStorageTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = storage.connect(os.path.join(self._tmp.name, "test.db"))
        self.org = storage.add_organisation(self.db, "ana", "Club A", "association", owner="ana")
        self.other = storage.add_organisation(self.db, "ben", "Club B", "association",
                                              owner="ben")

    def tearDown(self):
        self.db.close()
        self._tmp.cleanup()

    def add(self, **fields):
        return storage.add_incident(self.db, self.org, "ana", "Lost USB key",
                                    datetime.now() - timedelta(hours=2), **fields)

    def test_add_update_and_journal(self):
        incident_id = self.add(effects=["confidentiality"], cause="lost_device")
        current = storage.get_incident(self.db, self.org, incident_id)
        self.assertEqual(current["ref"], "INC-001")
        self.assertTrue(storage.update_incident(
            self.db, self.org, incident_id, "ana", personal_data="yes",
            countries=[{"country": "France", "people": 3}], risk_answers={"harm": "yes"}))
        self.assertFalse(storage.update_incident(self.db, self.org, incident_id, "ana",
                                                 personal_data="yes"))
        current = storage.get_incident(self.db, self.org, incident_id)
        self.assertEqual(current["countries"], [{"country": "France", "people": 3}])
        actions = [e["action"] for e in storage.list_incident_events(self.db, self.org,
                                                                     incident_id)]
        self.assertTrue(actions[-1].startswith("incident INC-001 recorded"))

    def test_other_organisation_cannot_read(self):
        incident_id = self.add()
        with self.assertRaises(ValueError):
            storage.get_incident(self.db, self.other, incident_id)
        self.assertEqual(storage.list_incidents(self.db, self.other), [])

    def test_bad_values_are_refused(self):
        for fields in ({"cause": "aliens"}, {"countries": [{"country": "Atlantis"}]},
                       {"risk_answers": {"harm": "maybe"}}, {"eu_establishment": "Japan"},
                       {"people_count": -1}, {"started_at": "yesterday"}):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                self.add(**fields)
        with self.assertRaises(ValueError):
            storage.add_incident(self.db, self.org, "ana", " ", datetime.now())

    def test_confirm_needs_a_reason(self):
        incident_id = self.add(personal_data="yes")
        with self.assertRaises(ValueError):
            storage.confirm_risk(self.db, self.org, incident_id, "ana", "high", " ")
        storage.confirm_risk(self.db, self.org, incident_id, "ana", "high", "Health data")
        current = storage.get_incident(self.db, self.org, incident_id)
        self.assertEqual((current["risk_confirmed"], current["confirmed_by"]), ("high", "ana"))
        self.assertEqual(current["rule_version"], inc.RULE_VERSION)

    def test_close_needs_notices_then_is_read_only(self):
        incident_id = self.add(personal_data="yes", measures="Passwords reset")
        storage.confirm_risk(self.db, self.org, incident_id, "ana", "high", "Health data")
        with self.assertRaisesRegex(ValueError, "Notify the FDPIC"):
            storage.close_incident(self.db, self.org, incident_id, "ana")
        current = storage.get_incident(self.db, self.org, incident_id)
        org = dict(storage.get_organisation(self.db, self.org))
        for duty in inc.open_duties(current, org, [], datetime.now()):
            storage.record_notice(self.db, self.org, incident_id, "ana", duty, datetime.now(),
                                  "portal", reference="FD-1")
        storage.close_incident(self.db, self.org, incident_id, "ana")
        closed = storage.get_incident(self.db, self.org, incident_id)
        self.assertEqual(closed["status"], "closed")
        self.assertEqual(closed["retain_until"][:4], str(datetime.now().year + 2))
        with self.assertRaises(ValueError):
            storage.update_incident(self.db, self.org, incident_id, "ana", title="Changed")

    def test_eu_notice_after_72_hours_needs_reasons(self):
        incident_id = storage.add_incident(
            self.db, self.org, "ana", "Hack", datetime.now() - timedelta(hours=80),
            personal_data="yes", countries=[{"country": "France", "people": 2}])
        storage.update_organisation(self.db, self.org, "ana", gdpr_applies="yes")
        storage.confirm_risk(self.db, self.org, incident_id, "ana", "risk", "Names only")
        current = storage.get_incident(self.db, self.org, incident_id)
        org = dict(storage.get_organisation(self.db, self.org))
        eu = next(d for d in inc.duties(current, org) if d["kind"] == inc.EU)
        with self.assertRaisesRegex(ValueError, "72 hours"):
            storage.record_notice(self.db, self.org, incident_id, "ana", eu, datetime.now(),
                                  "portal")
        storage.record_notice(self.db, self.org, incident_id, "ana", eu, datetime.now(),
                              "portal", late_reason="Investigation took longer")
        self.assertEqual(storage.list_notices(self.db, self.org, incident_id)[0]["duty"],
                         "eu:France")

    def test_notice_cannot_be_before_discovery_or_in_future(self):
        incident_id = self.add(personal_data="yes")
        duty = inc.duties(storage.get_incident(self.db, self.org, incident_id), {})[0]
        for when in (datetime.now() - timedelta(days=3), datetime.now() + timedelta(days=1)):
            with self.subTest(when=when), self.assertRaises(ValueError):
                storage.record_notice(self.db, self.org, incident_id, "ana", duty, when,
                                      "email")

    def test_deleting_the_organisation_removes_incidents(self):
        incident_id = self.add()
        storage.add_member(self.db, self.org, "ana", "admin", "ana")
        storage.delete_organisation(self.db, self.org, "ana", "Club A")
        with self.assertRaises(ValueError):
            storage.get_incident(self.db, self.org, incident_id)


if __name__ == "__main__":
    unittest.main()
