"""Tests for the data processor rules (processors.py) and their storage (storage.py)."""
import os
import tempfile
import unittest
from datetime import date

import processors as pr
import registre_check as rc
import storage


def processor(**fields):
    base = {"ref": "DP-001", "name": "Cloud AG", "hosting_country": "Switzerland",
            "provider_country": "Switzerland", "access_countries": [], "safeguard": "",
            "contract_status": "signed", "security_checked": rc.YES, "sub_processors": "general",
            "secrecy": rc.NO, "activity_ids": [1]}
    base.update(fields)
    return base


def levels(findings):
    return [level for level, _, _ in findings]


class AbroadTest(unittest.TestCase):
    def test_swiss_servers_swiss_provider_is_not_abroad(self):
        self.assertEqual(pr.abroad_status(processor()), pr.NOT_ABROAD)
        self.assertEqual(pr.assess(processor()), [])

    def test_servers_abroad_is_a_disclosure_abroad(self):
        self.assertEqual(pr.abroad_status(processor(hosting_country="Germany")), pr.ABROAD)

    def test_access_from_abroad_counts(self):
        p = processor(access_countries=["India"])
        self.assertEqual(pr.abroad_status(p), pr.ABROAD)
        self.assertEqual(pr.foreign_countries(p), ["India"])

    def test_swiss_servers_foreign_provider_is_possibly_abroad(self):
        p = processor(provider_country="United States")
        self.assertEqual(pr.abroad_status(p), pr.POSSIBLY_ABROAD)
        self.assertIn(pr.CHECK, levels(pr.assess(p)))

    def test_adequate_country_needs_no_safeguard(self):
        findings = pr.assess(processor(hosting_country="Ireland"))
        self.assertNotIn(pr.ACTION, levels(findings))
        self.assertTrue(any("FADP art. 19 para. 4" in ref for _, _, ref in findings))

    def test_non_adequate_country_without_safeguard_needs_action(self):
        findings = pr.assess(processor(hosting_country="India"))
        self.assertEqual(pr.summary(findings), pr.ACTION)
        with_clauses = pr.assess(processor(hosting_country="India", safeguard="standard_clauses"))
        self.assertNotEqual(pr.summary(with_clauses), pr.ACTION)

    def test_united_states_is_conditional(self):
        level, sentence = pr.country_status("United States", "")
        self.assertEqual(level, pr.CHECK)
        self.assertIn("Data Privacy Framework", sentence)

    def test_no_storage_country_is_unknown(self):
        p = processor(hosting_country="")
        self.assertEqual(pr.abroad_status(p), pr.UNKNOWN)
        self.assertIn("Enter the country", pr.assess(p)[0][1])

    def test_countries_are_not_repeated(self):
        p = processor(hosting_country="India", access_countries=["india", "Switzerland"])
        self.assertEqual(pr.foreign_countries(p), ["India"])


class DutiesTest(unittest.TestCase):
    def test_missing_contract_is_first(self):
        findings = pr.assess(processor(contract_status="missing"), rc.YES)
        self.assertEqual(findings[0][0], pr.ACTION)
        self.assertIn("GDPR art. 28", findings[0][2])

    def test_security_and_sub_processors_to_check(self):
        findings = pr.assess(processor(security_checked=rc.UNSURE, sub_processors="unknown"))
        refs = [ref for _, _, ref in findings]
        self.assertIn("FADP art. 9 para. 2", refs)
        self.assertIn("FADP art. 9 para. 3, OPDo art. 7", refs)

    def test_secrecy_abroad_needs_action(self):
        self.assertEqual(levels(pr.assess(processor(secrecy=rc.YES))), [pr.CHECK])
        self.assertIn(pr.ACTION, levels(pr.assess(processor(secrecy=rc.YES,
                                                            hosting_country="Germany"))))

    def test_unlinked_processor_gets_a_note(self):
        self.assertEqual(levels(pr.assess(processor(activity_ids=[]))), [pr.INFO])


class RopaReuseTest(unittest.TestCase):
    activities = [
        {"id": 1, "ref": "REF-001", "recipients": [
            {"type": "processors", "detail": "Infomaniak"},
            {"type": "internal", "detail": "Board"}],
         "transfers": [{"recipient": "Mailchimp", "country": "United States",
                        "safeguard": "adequacy"}]},
        {"id": 2, "ref": "REF-002", "recipients": [{"type": "processors", "detail": "infomaniak"}],
         "transfers": [{"recipient": "Partner", "country": "India", "safeguard": "derogation"}]},
    ]

    def test_suggestions_merge_names_and_skip_known(self):
        found = pr.ropa_suggestions(self.activities, [{"name": "Partner"}])
        by_name = {item["name"]: item for item in found}
        self.assertEqual(set(by_name), {"Infomaniak", "Mailchimp"})
        self.assertEqual(by_name["Infomaniak"]["activity_ids"], [1, 2])
        self.assertEqual(by_name["Mailchimp"]["country"], "United States")

    def test_disclosures_abroad_combines_both_sources(self):
        rows = pr.disclosures_abroad([processor(hosting_country="Japan")], self.activities)
        self.assertEqual([(r["source"], r["country"]) for r in rows],
                         [("Data processor DP-001", "Japan"), ("RoPA REF-001", "United States"),
                          ("RoPA REF-002", "India")])
        self.assertEqual(rows[0]["level"], pr.ACTION)
        self.assertEqual(rows[2]["level"], pr.INFO)  # derogation recorded

    def test_linked_to_activity(self):
        activity = self.activities[0]
        linked, missing = pr.linked_to_activity(
            [{"name": "Other", "activity_ids": [1]}, {"name": "X", "activity_ids": [2]}], activity)
        self.assertEqual([p["name"] for p in linked], ["Other"])
        self.assertEqual(missing, ["Infomaniak"])
        _, missing = pr.linked_to_activity([{"name": "INFOMANIAK", "activity_ids": []}], activity)
        self.assertEqual(missing, [])


class ControllersServedTest(unittest.TestCase):
    def test_only_processor_activities_with_their_sub_processors(self):
        activities = [
            {"id": 1, "ref": "REF-001", "name": "Payroll for clients", "role": "processor",
             "controller_name": "Client SA", "transfers": [{"country": "Germany"}]},
            {"id": 2, "ref": "REF-002", "name": "Our members", "role": "controller",
             "controller_name": "", "transfers": []},
        ]
        rows = pr.controllers_served(activities, [{"name": "Cloud AG", "activity_ids": [1]},
                                                  {"name": "Mail", "activity_ids": [2]}])
        self.assertEqual(rows, [{"controller": "Client SA", "ref": "REF-001",
                                 "activity": "Payroll for clients",
                                 "sub_processors": ["Cloud AG"], "countries": ["Germany"]}])


class FaqTest(unittest.TestCase):
    def test_every_answer_has_a_source_and_no_nlpd(self):
        self.assertGreaterEqual(len(pr.FAQ), 10)
        for question, answer, source in pr.FAQ:
            self.assertTrue(question.endswith("?"))
            self.assertTrue(answer and source)
            self.assertNotIn("nLPD", answer + source)


class ProcessorStorageTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = storage.connect(os.path.join(self._tmp.name, "test.db"))
        self.org = storage.add_organisation(self.db, "demo", "Asso", "association")
        self.other = storage.add_organisation(self.db, "demo", "Other", "association")

    def tearDown(self):
        self.db.close()
        self._tmp.cleanup()

    def test_add_update_list_and_journal(self):
        activity = storage.add_activity(self.db, self.org, "demo", "Members", "Manage members")
        pid = storage.add_processor(self.db, self.org, "demo", " Infomaniak ",
                                    service_type="cloud_storage", hosting_country="Switzerland",
                                    contract_date=date(2026, 1, 15), activity_ids=[activity],
                                    data_categories=["identity"])
        saved = storage.get_processor(self.db, self.org, pid)
        self.assertEqual((saved["ref"], saved["name"], saved["contract_date"]),
                         ("DP-001", "Infomaniak", "2026-01-15"))
        self.assertEqual(saved["activity_ids"], [activity])
        self.assertTrue(storage.update_processor(self.db, self.org, pid, "demo",
                                                 contract_status="signed"))
        self.assertFalse(storage.update_processor(self.db, self.org, pid, "demo",
                                                  contract_status="signed"))
        actions = [e["action"] for e in storage.list_registre_events(self.db, self.org)]
        self.assertIn("data processor DP-001 created: Infomaniak", actions)
        self.assertIn("data processor DP-001 updated: contract_status", actions)

    def test_other_organisation_cannot_read_or_link(self):
        pid = storage.add_processor(self.db, self.org, "demo", "Cloud")
        with self.assertRaises(ValueError):
            storage.get_processor(self.db, self.other, pid)
        foreign = storage.add_activity(self.db, self.other, "demo", "X", "Y")
        with self.assertRaises(ValueError):
            storage.add_processor(self.db, self.org, "demo", "Mail", activity_ids=[foreign])
        self.assertEqual(storage.list_processors(self.db, self.other), [])

    def test_bad_values_are_refused(self):
        for fields in ({"contract_status": "maybe"}, {"safeguard": "privacy_shield"},
                       {"data_categories": ["dna"]}, {"hosting_country": "Swit\x07zerland"}):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                storage.add_processor(self.db, self.org, "demo", "Cloud", **fields)
        with self.assertRaises(ValueError):
            storage.add_processor(self.db, self.org, "demo", "  ")

    def test_delete_keeps_numbering_and_logs(self):
        first = storage.add_processor(self.db, self.org, "demo", "A")
        storage.add_processor(self.db, self.org, "demo", "B")
        storage.delete_processor(self.db, self.org, first, "demo")
        third = storage.add_processor(self.db, self.org, "demo", "C")
        self.assertEqual(storage.get_processor(self.db, self.org, third)["ref"], "DP-003")
        self.assertIn("data processor DP-001 deleted: A",
                      [e["action"] for e in storage.list_registre_events(self.db, self.org)])


if __name__ == "__main__":
    unittest.main()
