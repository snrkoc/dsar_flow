"""Processors and transfers page in the web API: list, entries, rules, names found in the
RoPA, agreement in the Document library, deletion and the role checks."""
import unittest

import storage
from test_api_base import ApiTestCase

PDF = b"%PDF-1.4\n%%EOF\n"
ENTRY = {"name": "Mailchimp", "service_type": "newsletter", "hosting_country": "United States",
         "provider_country": "United States", "access_countries": ["India"],
         "data_categories": ["identity"], "contract_status": "missing"}


class ProcessorsTest(ApiTestCase):
    def setUp(self):
        super().setUp()
        db = storage.connect(self.path)
        self.news = storage.add_activity(
            db, self.org, "ada", "Newsletter", "Send the newsletter",
            recipients=[{"type": "processors", "detail": "Bexio"}],
            transfers=[{"recipient": "Brevo", "country": "France", "safeguard": "adequacy",
                        "note": ""}])
        db.close()

    def url(self, path: str = "") -> str:
        return f"/api/orgs/{self.org}/processors{path}"

    def test_add_read_update_delete(self):
        self.sign_in_as("eve")
        saved = self.send("POST", self.url(), json={**ENTRY, "activity_ids": [self.news]})
        self.assertEqual(saved.status_code, 201, saved.text)
        pid = saved.json()["id"]
        entry = self.client.get(self.url(f"/{pid}")).json()
        self.assertEqual(entry["summary"], "action")
        self.assertTrue(any("agreement" in f["text"] for f in entry["findings"]))
        self.assertEqual(entry["access_countries"], ["India"])
        self.assertIsNone(entry["dpa"])
        same = self.send("PUT", self.url(f"/{pid}"), json={**ENTRY, "activity_ids": [self.news]})
        self.assertFalse(same.json()["changed"])
        signed = self.send("PUT", self.url(f"/{pid}"),
                           json={**ENTRY, "contract_status": "signed", "contract_date": "2026-01-10",
                                 "security_checked": "yes", "sub_processors": "general",
                                 "safeguard": "standard_clauses"})
        self.assertTrue(signed.json()["changed"])
        page = self.client.get(self.url()).json()
        self.assertEqual(page["counts"]["processors"], 1)
        self.assertEqual(page["counts"]["abroad"], 1)
        self.assertIn("India", {d["country"] for d in page["disclosures"]})
        self.assertEqual(self.send("DELETE", self.url(f"/{pid}")).status_code, 204)
        self.assertEqual(self.client.get(self.url()).json()["processors"], [])

    def test_names_found_in_the_ropa(self):
        self.sign_in_as("eve")
        page = self.client.get(self.url()).json()
        self.assertEqual({s["name"] for s in page["suggestions"]}, {"Bexio", "Brevo"})
        added = self.send("POST", self.url("/from-ropa"), json={"name": "brevo"}).json()
        entry = self.client.get(self.url(f"/{added['id']}")).json()
        self.assertEqual(entry["hosting_country"], "France")
        self.assertEqual(entry["activity_ids"], [self.news])
        self.assertEqual(self.send("POST", self.url("/from-ropa"),
                                   json={"name": "Nobody"}).status_code, 404)

    def test_agreement_in_the_library(self):
        self.sign_in_as("eve")
        pid = self.send("POST", self.url(), json=ENTRY).json()["id"]
        self.assertEqual(self.send("POST", self.url(f"/{pid}/signed")).status_code, 400)
        db = storage.connect(self.path)
        doc = storage.add_library_document(db, self.org, "eve", "dpa", "DPA", "dpa.pdf", PDF,
                                           processor_id=pid)
        storage.approve_library_version(db, self.org, doc, "eve")
        db.close()
        entry = self.client.get(self.url(f"/{pid}")).json()
        self.assertTrue(entry["dpa"]["suggest_signed"])
        self.assertEqual(self.send("POST", self.url(f"/{pid}/signed")).status_code, 204)
        entry = self.client.get(self.url(f"/{pid}")).json()
        self.assertEqual(entry["contract_status"], "signed")
        self.assertFalse(entry["dpa"]["suggest_signed"])

    def test_roles(self):
        self.sign_in_as("eve")
        pid = self.send("POST", self.url(), json=ENTRY).json()["id"]
        self.sign_in_as("vic")
        self.assertFalse(self.client.get(self.url()).json()["can_edit"])
        self.assertEqual(self.client.get(self.url(f"/{pid}")).status_code, 200)
        self.assertEqual(self.send("POST", self.url(), json=ENTRY).status_code, 403)
        self.assertEqual(self.send("DELETE", self.url(f"/{pid}")).status_code, 403)
        self.sign_in_as("rex")
        self.assertEqual(self.client.get(self.url()).status_code, 403)
        self.sign_in_as("out")
        self.assertEqual(self.client.get(self.url()).status_code, 404)

    def test_bad_values_and_other_organisation(self):
        self.sign_in_as("eve")
        bad = self.send("POST", self.url(), json={**ENTRY, "contract_status": "maybe"})
        self.assertEqual(bad.status_code, 400)
        db = storage.connect(self.path)
        other = storage.add_organisation(db, self.root, "Other", "association", owner="out")
        foreign = storage.add_processor(db, other, "out", "Secret")
        db.close()
        self.assertEqual(self.client.get(self.url(f"/{foreign}")).status_code, 400)
        self.assertEqual(self.send("DELETE", self.url(f"/{foreign}")).status_code, 400)

    def test_controllers_served_and_french(self):
        db = storage.connect(self.path)
        storage.update_organisation(db, self.org, "ada", role="both")
        storage.add_activity(db, self.org, "ada", "Payroll for clients", "Run payroll",
                             role="processor", controller_name="Client SA")
        db.close()
        self.sign_in_as("eve")
        self.send("PUT", "/api/me/language", json={"language": "fr"})
        page = self.client.get(self.url()).json()
        self.assertTrue(page["acts_as_processor"])
        self.assertEqual(page["served"][0]["controller"], "Client SA")
        self.assertIn("Suisse", {c["label"] for c in page["choices"]["countries"]})
        self.assertTrue(page["faq"])


if __name__ == "__main__":
    unittest.main()
