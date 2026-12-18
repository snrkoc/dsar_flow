"""Overview pages in the web API: Dashboard, Home and Data flow map (role checks, content,
template review, filters, audited downloads)."""
import unittest
from datetime import date, timedelta

import audit
import storage
from test_api_base import ApiTestCase


class OverviewTest(ApiTestCase):
    """The organisation "Club" with two activities, a processor abroad and a request due soon."""

    def setUp(self):
        super().setUp()
        db = storage.connect(self.path)
        news = storage.add_activity(
            db, self.org, "ada", "Newsletter", "Send the newsletter",
            data_subjects=["subscribers"],
            data_categories=[{"category": "identity", "description": "E-mail",
                              "retention": "Until unsubscription"}])
        self.support = storage.add_activity(
            db, self.org, "ada", "Social support", "Support people in need",
            data_subjects=["beneficiaries"], sensitive=["health"],
            data_categories=[{"category": "identity", "description": "Name", "retention": ""}])
        storage.add_processor(db, self.org, "ada", "Mailchimp", service_type="newsletter",
                              hosting_country="India", activity_ids=[news],
                              data_categories=["identity"])
        storage.add_case(db, "Marie Exemple", date.today() - timedelta(days=27), "both",
                         org_id=self.org)
        self.item = storage.add_template_item(db, self.org, "ada", "swiss_association",
                                              "activity", "members", self.support)
        db.close()

    def url(self, path: str) -> str:
        return f"/api/orgs/{self.org}/{path}"

    def test_dashboard_content(self):
        self.sign_in_as("eve")
        body = self.client.get(self.url("dashboard")).json()
        self.assertEqual(body["organisation"], "Club")
        self.assertTrue(body["can_edit"])
        self.assertEqual(set(body["counts"]), {"todo", "check", "done"})
        self.assertTrue(body["areas"])
        self.assertTrue(all(not a["page"].endswith(".py") for a in body["areas"]))
        self.assertTrue(any("Marie" in u["text"] or u["page"] == "requests"
                            for u in body["urgent"]))
        self.assertEqual([t["id"] for t in body["template_review"]], [self.item])
        self.assertTrue(body["next_step"]["text"])
        self.assertGreater(body["onboarding"]["total"], 0)

    def test_dashboard_in_french(self):
        self.sign_in_as("eve")
        self.send("PUT", "/api/me/language", json={"language": "fr"})
        body = self.client.get(self.url("dashboard")).json()
        self.assertTrue(any("é" in a["detail"] or "à" in a["detail"] for a in body["areas"]))

    def test_viewer_reads_but_may_not_review(self):
        self.sign_in_as("vic")
        body = self.client.get(self.url("dashboard")).json()
        self.assertFalse(body["can_edit"])
        answer = self.send("POST", self.url(f"template-items/{self.item}"),
                           json={"decision": "kept"})
        self.assertEqual(answer.status_code, 403)

    def test_reporter_has_no_overview_pages(self):
        self.sign_in_as("rex")
        for path in ("dashboard", "home", "data-flow", "data-flow/export.pdf"):
            answer = self.client.get(self.url(path))
            self.assertEqual(answer.status_code, 403, path)
            self.assertEqual(answer.json()["error"]["code"], "forbidden")

    def test_outsider_gets_404(self):
        self.sign_in_as("out")
        self.assertEqual(self.client.get(self.url("dashboard")).status_code, 404)

    def test_template_review(self):
        self.sign_in_as("eve")
        bad = self.send("POST", self.url(f"template-items/{self.item}"), json={"decision": "x"})
        self.assertEqual(bad.status_code, 400)
        done = self.send("POST", self.url(f"template-items/{self.item}"),
                         json={"decision": "dismissed"})
        self.assertEqual(done.status_code, 204)
        body = self.client.get(self.url("dashboard")).json()
        self.assertEqual(body["template_review"], [])

    def test_home(self):
        self.sign_in_as("vic")
        body = self.client.get(self.url("home")).json()
        self.assertEqual(body["organisation"], "Club")
        self.assertTrue(all("." not in s["page"] for s in body["onboarding"]["steps"]))

    def test_data_flow_map(self):
        self.sign_in_as("vic")
        body = self.client.get(self.url("data-flow")).json()
        self.assertFalse(body["empty"])
        self.assertEqual(body["total_activities"], 2)
        self.assertFalse(body["applied"]["only_flagged"])  # small map: everything shown
        layout = body["layout"]
        self.assertEqual(len(layout["columns"]), 4)
        labels = {b["label"] for b in layout["boxes"]}
        self.assertTrue({"Newsletter", "Social support", "Mailchimp"} <= labels)
        self.assertTrue(all(line["d"].startswith("M") for line in layout["lines"]))
        self.assertTrue(body["fixes"])
        ids = {n["id"] for n in body["nodes"]}
        self.assertIn(body["first_selected"], ids)
        self.assertTrue({f["node"] for f in body["fixes"]} <= ids | {""})

    def test_data_flow_filters(self):
        self.sign_in_as("vic")
        body = self.client.get(self.url("data-flow"), params={"only_sensitive": True}).json()
        self.assertEqual(body["shown_activities"], 1)
        labels = {b["label"] for b in body["layout"]["boxes"]}
        self.assertIn("Social support", labels)
        self.assertNotIn("Newsletter", labels)
        long = self.client.get(self.url("data-flow"), params={"category": "x" * 200})
        self.assertEqual(long.status_code, 422)

    def test_empty_map(self):
        db = storage.connect(self.path)
        org = storage.add_organisation(db, self.root, "Empty", "association", owner="ada")
        db.close()
        self.sign_in_as("ada")
        body = self.client.get(f"/api/orgs/{org}/data-flow").json()
        self.assertTrue(body["empty"])
        self.assertIsNone(body["layout"])

    def test_exports_are_audited(self):
        self.sign_in_as("vic")
        pdf = self.client.get(self.url("data-flow/export.pdf"))
        self.assertEqual(pdf.status_code, 200)
        self.assertTrue(pdf.content.startswith(b"%PDF"))
        self.assertIn("attachment", pdf.headers["content-disposition"])
        svg = self.client.get(self.url("data-flow/export.svg"))
        self.assertIn(b"<svg", svg.content)
        self.assertEqual(self.client.get(self.url("data-flow/export.png")).status_code, 404)
        db = storage.connect(self.path)
        actions = [e["action"] for e in audit.entries(db, self.org)]
        self.assertIsNone(audit.verify_chain(db))
        db.close()
        self.assertIn("export downloaded: Data flow map PDF", actions)
        self.assertIn("export downloaded: Data flow map SVG", actions)


if __name__ == "__main__":
    unittest.main()
