"""RoPA page in the web API: list, entries, sensitive-data hints, register check, organisation
details, journal, AI draft (model mocked) and audited exports, with the role checks."""
import unittest
from unittest import mock

import audit
import registre_ai
import storage
from test_api_base import ApiTestCase

ENTRY = {
    "name": "Social support", "purpose": "Support people in need", "status": "active",
    "data_subjects": ["beneficiaries"],
    "data_categories": [{"category": "identity", "description": "Name", "retention": "2 years"},
                        {"category": "", "description": "empty row", "retention": ""}],
    "sensitive": ["health"],
    "recipients": [{"type": "processors", "detail": "Bexio"}],
    "transfers": [{"recipient": "Mailchimp", "country": "India", "safeguard": "standard_clauses",
                   "note": ""}, {"recipient": "", "country": "", "safeguard": None, "note": ""}],
    "sub_purposes": ["Advice", " "],
}


class RopaTest(ApiTestCase):
    def url(self, path: str) -> str:
        return f"/api/orgs/{self.org}/{path}"

    def add(self, **changes) -> dict:
        answer = self.send("POST", self.url("ropa/activities"), json={**ENTRY, **changes})
        self.assertEqual(answer.status_code, 201, answer.text)
        return answer.json()

    def test_add_read_update_entry(self):
        self.sign_in_as("eve")
        saved = self.add()
        self.assertEqual(saved["ref"], "REF-001")
        entry = self.client.get(self.url(f"ropa/activities/{saved['id']}")).json()
        self.assertEqual(entry["sub_purposes"], ["Advice"])
        self.assertEqual(len(entry["data_categories"]), 1)  # the empty row is dropped
        self.assertEqual(len(entry["transfers"]), 1)
        self.assertEqual(entry["adequacy"][0]["status"], "not_listed")
        self.assertEqual(entry["missing_processors"], ["Bexio"])
        same = self.send("PUT", self.url(f"ropa/activities/{saved['id']}"), json=ENTRY).json()
        self.assertFalse(same["changed"])
        changed = self.send("PUT", self.url(f"ropa/activities/{saved['id']}"),
                            json={**ENTRY, "purpose": "Help people"}).json()
        self.assertTrue(changed["changed"])
        page = self.client.get(self.url("ropa")).json()
        self.assertEqual(page["counts"], {"activities": 1, "active": 1, "sensitive": 1, "abroad": 1})
        row = page["activities"][0]
        self.assertEqual(row["sensitive"], "yes")
        self.assertIn("India", row["abroad"][0])
        self.assertTrue(page["can_edit"])
        self.assertIn("beneficiaries", [c["key"] for c in page["choices"]["subjects"]])

    def test_bad_values_are_refused(self):
        self.sign_in_as("eve")
        bad = self.send("POST", self.url("ropa/activities"),
                        json={**ENTRY, "data_subjects": ["aliens"]})
        self.assertEqual(bad.status_code, 400)
        self.assertEqual(bad.json()["error"]["code"], "bad_request")
        self.assertEqual(self.send("POST", self.url("ropa/activities"),
                                   json={**ENTRY, "name": "x" * 1001}).status_code, 422)

    def test_viewer_reads_but_does_not_write(self):
        self.sign_in_as("eve")
        saved = self.add()
        self.sign_in_as("vic")
        self.assertEqual(self.client.get(self.url(f"ropa/activities/{saved['id']}")).status_code, 200)
        self.assertFalse(self.client.get(self.url("ropa")).json()["can_edit"])
        for method, path, body in (("POST", "ropa/activities", ENTRY),
                                   ("PUT", f"ropa/activities/{saved['id']}", ENTRY),
                                   ("POST", "ropa/example", None),
                                   ("PUT", "organisation", {"name": "X", "legal_form": "association"})):
            self.assertEqual(self.send(method, self.url(path), json=body).status_code, 403, path)

    def test_reporter_and_outsider(self):
        self.sign_in_as("rex")
        self.assertEqual(self.client.get(self.url("ropa")).status_code, 403)
        self.sign_in_as("out")
        self.assertEqual(self.client.get(self.url("ropa")).status_code, 404)

    def test_other_organisation_entry_is_not_found(self):
        db = storage.connect(self.path)
        other = storage.add_organisation(db, self.root, "Other", "association", owner="out")
        foreign = storage.add_activity(db, other, "out", "Secret", "Not yours")
        db.close()
        self.sign_in_as("eve")
        self.assertEqual(self.client.get(self.url(f"ropa/activities/{foreign}")).status_code, 400)
        self.assertEqual(self.send("PUT", self.url(f"ropa/activities/{foreign}"),
                                   json=ENTRY).status_code, 400)

    def test_sensitive_hint_decision(self):
        self.sign_in_as("eve")
        saved = self.add(sensitive=[], purpose="Advice on health and illness of members")
        entry = self.client.get(self.url(f"ropa/activities/{saved['id']}")).json()
        self.assertIn("health", [f["category"] for f in entry["flags"]])
        self.assertEqual(self.send("POST", self.url(f"ropa/activities/{saved['id']}/sensitive"),
                                   json={"decision": "maybe"}).status_code, 400)
        self.send("POST", self.url(f"ropa/activities/{saved['id']}/sensitive"),
                  json={"decision": "mark"})
        entry = self.client.get(self.url(f"ropa/activities/{saved['id']}")).json()
        self.assertEqual(entry["flags"], [])
        self.assertIn("health", entry["sensitive"])

    def test_consent_gaps(self):
        self.sign_in_as("eve")
        saved = self.add(consent="yes", consent_where="Newsletter tool")
        entry = self.client.get(self.url(f"ropa/activities/{saved['id']}")).json()
        self.assertEqual(len(entry["consent_gaps"]), 2)

    def test_example_and_processor_from_entry(self):
        self.sign_in_as("eve")
        example = self.send("POST", self.url("ropa/example")).json()
        self.assertEqual(example["ref"], "REF-001")
        saved = self.add()
        added = self.send("POST", self.url(f"ropa/activities/{saved['id']}/processors"),
                          json={"name": "Bexio"})
        self.assertEqual(added.status_code, 201)
        entry = self.client.get(self.url(f"ropa/activities/{saved['id']}")).json()
        self.assertEqual([p["name"] for p in entry["processors"]], ["Bexio"])
        self.assertEqual(entry["missing_processors"], [])

    def test_draft_from_description(self):
        self.sign_in_as("eve")
        options = self.client.get(self.url("ropa/draft")).json()
        keys = [e["key"] for e in options["entries"]]
        self.assertIn("members", keys)
        with mock.patch.object(registre_ai, "suggest_activities",
                               side_effect=registre_ai.AIUnavailable("No model")):
            answer = self.send("POST", self.url("ropa/draft/suggest"),
                               json={"description": "We have members and send a newsletter"}).json()
        self.assertEqual(answer["ai"], [])
        self.assertIn("No model", answer["note"])
        self.assertTrue(answer["rules"])
        empty = self.send("POST", self.url("ropa/draft/suggest"), json={"description": "  "})
        self.assertEqual(empty.status_code, 400)
        added = self.send("POST", self.url("ropa/draft/add"), json={"keys": ["members"]})
        self.assertEqual(added.status_code, 201)
        options = self.client.get(self.url("ropa/draft")).json()
        self.assertTrue(next(e for e in options["entries"] if e["key"] == "members")["present"])
        bad = self.send("POST", self.url("ropa/draft/add"), json={"keys": ["nope"]})
        self.assertEqual(bad.status_code, 400)

    def test_register_check(self):
        self.sign_in_as("eve")
        page = self.client.get(self.url("ropa/check")).json()
        self.assertIsNone(page["last"])
        self.assertEqual(page["threshold"], 250)
        answers = {"year": 2026, "headcount": {"full_time": 3, "volunteers": 20},
                   "sensitive": "no", "profiling": "no"}
        result = self.send("POST", self.url("ropa/check/evaluate"), json=answers).json()
        self.assertEqual(result["collaborators"], 23)
        self.assertEqual(result["nlpd"]["status"], "exempt")
        self.assertTrue(result["nlpd"]["reasons"][0]["reference"])
        differs = self.send("POST", self.url("ropa/check"), json={**answers, "decision": "required"})
        self.assertEqual(differs.status_code, 400)  # a different decision needs a note
        saved = self.send("POST", self.url("ropa/check"), json={**answers, "decision": "exempt"})
        self.assertEqual(saved.status_code, 201)
        last = self.client.get(self.url("ropa/check")).json()["last"]
        self.assertEqual(last["decision"], "exempt")
        self.assertEqual(last["answers"]["headcount"]["volunteers"], 20)
        hint = self.send("POST", self.url("ropa/check/hint"),
                         json={"categories": ["health"], "regular": True}).json()
        self.assertEqual(hint["hint"], "likely")
        bad = self.send("POST", self.url("ropa/check/evaluate"),
                        json={**answers, "headcount": {"robots": 2}})
        self.assertEqual(bad.status_code, 400)

    def test_organisation_details(self):
        self.sign_in_as("eve")
        page = self.client.get(self.url("organisation")).json()
        self.assertEqual(page["values"]["name"], "Club")
        self.assertFalse(page["can_edit"])  # Org Admins only
        self.sign_in_as("ada")
        body = {**page["values"], "contact_email": "not an e-mail"}
        self.assertEqual(self.send("PUT", self.url("organisation"), json=body).status_code, 400)
        body = {**page["values"], "postcode": "1003", "town": "Lausanne", "canton": "VD"}
        self.assertEqual(self.send("PUT", self.url("organisation"), json=body).status_code, 204)
        self.assertEqual(self.client.get(self.url("organisation")).json()["values"]["canton"], "VD")
        found = self.client.get(self.url("localities"), params={"q": "1003"}).json()
        self.assertTrue(any(row["town"] == "Lausanne" for row in found) or found == [])
        journal = self.client.get(self.url("ropa/journal")).json()
        self.assertIn("organisation updated", journal[0]["what"])

    def test_exports_are_audited(self):
        self.sign_in_as("eve")
        self.add()
        self.sign_in_as("vic")
        xlsx = self.client.get(self.url("ropa/export.xlsx"))
        self.assertEqual(xlsx.status_code, 200)
        self.assertTrue(xlsx.content.startswith(b"PK"))
        pdf = self.client.get(self.url("ropa/export.pdf"))
        self.assertTrue(pdf.content.startswith(b"%PDF"))
        self.assertEqual(self.client.get(self.url("ropa/export.csv")).status_code, 404)
        db = storage.connect(self.path)
        actions = [e["action"] for e in audit.entries(db, self.org)]
        self.assertIsNone(audit.verify_chain(db))
        db.close()
        self.assertIn("export downloaded: RoPA Excel", actions)
        self.assertIn("export downloaded: RoPA PDF", actions)

    def test_french_labels(self):
        self.sign_in_as("eve")
        self.send("PUT", "/api/me/language", json={"language": "fr"})
        page = self.client.get(self.url("ropa")).json()
        self.assertEqual(page["check_label"], "Pas vérifié")
        statuses = {c["key"]: c["label"] for c in page["choices"]["statuses"]}
        self.assertEqual(statuses["draft"], "Brouillon")


if __name__ == "__main__":
    unittest.main()
