"""DPIA page in the web API: check, assessment, risks, consultation, approval, versions,
export and the role checks."""
import unittest

import audit
import storage
from test_api_base import ApiTestCase

FILLED = {
    "responsible": {"controller": "Club"},
    "context": {"current": "Paper files", "planned": "Online files"},
    "processing": {"purpose": "Social support", "basis": "Consent", "subjects": "Beneficiaries",
                   "data": "Health", "retention": "Two years", "systems": "Bexio"},
    "residual": {"balance": "Needed for the support"},
}
PRINCIPLES = ("lawful", "good_faith", "purpose", "proportional", "retention", "accuracy",
              "transparency", "security", "by_design")


class DpiaTest(ApiTestCase):
    def setUp(self):
        super().setUp()
        db = storage.connect(self.path)
        self.support = storage.add_activity(db, self.org, "ada", "Social support",
                                            "Help people in need", sensitive=["health"],
                                            data_subjects=["beneficiaries"])
        db.close()

    def url(self, path: str = "") -> str:
        return f"/api/orgs/{self.org}/dpia{path}"

    def start(self) -> int:
        """Check the activity, decide to do a DPIA, return its id."""
        answers = {"sens_large": "yes"}
        done = self.send("POST", self.url("/check"), json={
            "activity_ids": [self.support], "answers": answers, "decision": "do"})
        self.assertEqual(done.status_code, 201, done.text)
        return done.json()["dpia_id"]

    def fill(self, dpia_id: int, after=(1, 1)) -> None:
        for section, values in FILLED.items():
            saved = self.send("PUT", self.url(f"/{dpia_id}/sections/{section}"),
                              json={"values": values})
            self.assertEqual(saved.status_code, 204, saved.text)
        self.send("PUT", self.url(f"/{dpia_id}/sections/principles"),
                  json={"values": {k: "yes" for k in PRINCIPLES}})
        for risk in self.client.get(self.url(f"/{dpia_id}")).json()["risks"]:
            saved = self.send("PUT", self.url(f"/{dpia_id}/risks/{risk['id']}"), json={
                "title": risk["title"], "likelihood": 3, "severity": 3,
                "res_likelihood": after[0], "res_severity": after[1],
                "other_measures": "Staff instruction"})
            self.assertEqual(saved.status_code, 204, saved.text)

    def test_check_suggests_and_decides(self):
        self.sign_in_as("eve")
        page = self.client.get(self.url()).json()
        self.assertEqual(page["lines"][0]["state"], "not_checked")
        self.assertEqual(page["score"], 0)
        view = self.send("POST", self.url("/check/evaluate"),
                         json={"activity_ids": [self.support]}).json()
        self.assertEqual(view["answers"].get("sens_large"), "unsure")  # sensitive, scale unknown
        self.assertEqual(view["result"], "to_review")
        required = self.send("POST", self.url("/check/evaluate"), json={
            "activity_ids": [self.support], "answers": {"sens_large": "yes"}}).json()
        self.assertEqual(required["result"], "required")
        self.assertTrue(required["show_exemptions"])
        self.assertIn("FADP art. 22 para. 2 let. a", required["reasons"][0]["reference"])
        refused = self.send("POST", self.url("/check"), json={
            "activity_ids": [self.support], "answers": {"sens_large": "yes"}, "decision": "dont"})
        self.assertEqual(refused.status_code, 400)
        self.assertIn("required", refused.json()["error"]["message"])
        bad = self.send("POST", self.url("/check/evaluate"), json={
            "activity_ids": [self.support], "answers": {"nope": "yes"}})
        self.assertEqual(bad.status_code, 400)
        dpia_id = self.start()
        item = self.client.get(self.url(f"/{dpia_id}")).json()
        self.assertEqual(item["ref"], "DPIA-001")
        self.assertEqual(item["status"], "draft")
        self.assertTrue(item["risks"])  # preselected by the rules
        self.assertIn("Help people in need", [f["value"] for s in item["sections"]
                                              for f in s["fields"] if f["key"] == "purpose"])
        self.assertLess(item["percent"], 100)
        page = self.client.get(self.url()).json()
        self.assertEqual(page["lines"][0]["state"], "in_progress")
        self.assertEqual(page["assessments"][0]["ref"], "DPIA-001")

    def test_planned_activity(self):
        self.sign_in_as("eve")
        made = self.send("POST", self.url("/planned"),
                         json={"name": "Cameras", "purpose": "Protect the building"})
        self.assertEqual(made.status_code, 201, made.text)
        line = next(x for x in self.client.get(self.url()).json()["lines"]
                    if x["activity_id"] == made.json()["id"])
        self.assertTrue(line["draft_in_ropa"])

    def test_assess_approve_version_export(self):
        self.sign_in_as("eve")
        dpia_id = self.start()
        early = self.send("POST", self.url(f"/{dpia_id}/approve"),
                          json={"acceptable": "acceptable", "reason": "ok"})
        self.assertEqual(early.status_code, 400)
        self.fill(dpia_id)
        item = self.client.get(self.url(f"/{dpia_id}")).json()
        self.assertEqual(item["percent"], 100, item["missing"])
        self.assertEqual(item["result"], "reduced")
        cell = next(c for c in item["matrix"] if c["severity"] == 3 and c["likelihood"] == 3)
        self.assertEqual(cell["level"], "high")
        self.assertEqual(len(cell["before"]), len(item["risks"]))
        approved = self.send("POST", self.url(f"/{dpia_id}/approve"), json={
            "acceptable": "acceptable", "reason": "Measures are enough"})
        self.assertEqual(approved.status_code, 204, approved.text)
        item = self.client.get(self.url(f"/{dpia_id}")).json()
        self.assertTrue(item["locked"])
        self.assertFalse(item["can_edit"])
        self.assertEqual(item["status"], "approved")
        self.assertTrue(item["review_date"])
        self.assertFalse(item["can_delete"])
        locked = self.send("PUT", self.url(f"/{dpia_id}/sections/context"),
                           json={"values": {"current": "x"}})
        self.assertEqual(locked.status_code, 400)
        self.assertEqual(self.send("DELETE", self.url(f"/{dpia_id}")).status_code, 400)
        md = self.client.get(self.url(f"/{dpia_id}/export.md"))
        self.assertEqual(md.status_code, 200)
        self.assertIn(b"DPIA-001", md.content)
        db = storage.connect(self.path)
        self.assertTrue(any("DPIA DPIA-001" in e["action"] for e in audit.entries(db)))
        self.assertIsNone(audit.verify_chain(db))
        db.close()
        self.assertEqual(self.send("POST", self.url(f"/{dpia_id}/new-version")).status_code, 204)
        item = self.client.get(self.url(f"/{dpia_id}")).json()
        self.assertEqual((item["version"], item["status"]), (2, "draft"))
        self.assertEqual(len(item["versions"]), 1)

    def test_high_residual_needs_consultation(self):
        self.sign_in_as("eve")
        dpia_id = self.start()
        self.fill(dpia_id, after=(3, 3))
        item = self.client.get(self.url(f"/{dpia_id}")).json()
        self.assertEqual(item["result"], "high")
        self.assertTrue(item["consultation"]["required"])
        self.assertIn("fdpic", [d["key"] for d in item["consultation"]["duties"]])
        self.assertTrue(item["advice"]["appoint"])  # no adviser: offer one
        self.assertEqual(self.send("POST", self.url(f"/{dpia_id}/approve"), json={
            "acceptable": "acceptable", "reason": "x"}).status_code, 400)
        saved = self.send("PUT", self.url(f"/{dpia_id}/consultation"),
                          json={"fdpic_sent": "2026-12-01"})
        self.assertEqual(saved.status_code, 204, saved.text)
        duty = next(d for d in self.client.get(self.url(f"/{dpia_id}")).json()[
            "consultation"]["duties"] if d["key"] == "fdpic")
        self.assertEqual(duty["due"], "2027-02-01")
        adviser = self.send("PUT", self.url(f"/{dpia_id}/consultation"),
                            json={"adviser_consulted": True})
        self.assertEqual(adviser.status_code, 400)  # no adviser in the organisation details

    def test_risks_add_plan_delete_and_french_title(self):
        self.sign_in_as("eve")
        dpia_id = self.start()
        added = self.send("POST", self.url(f"/{dpia_id}/risks"),
                          json={"title": "Wrong person reads the file"})
        self.assertEqual(added.status_code, 201, added.text)
        risk_id = added.json()["id"]
        planned = self.send("POST", self.url(f"/{dpia_id}/risks/{risk_id}/plan"), json={
            "title": "Lock the cupboard", "area": "B", "owner": "Eve", "due": "2027-01-31"})
        self.assertEqual(planned.status_code, 201, planned.text)
        key = planned.json()["key"]
        risk = next(r for r in self.client.get(self.url(f"/{dpia_id}")).json()["risks"]
                    if r["id"] == risk_id)
        self.assertEqual(risk["measures"], [key])
        self.assertEqual(risk["weak"], 1)  # planned, not in place yet
        self.assertEqual(self.send("DELETE", self.url(f"/{dpia_id}/risks/{risk_id}")).status_code,
                         204)
        self.send("PUT", "/api/me/language", json={"language": "fr"})
        french = self.client.get(self.url(f"/{dpia_id}")).json()["risks"][0]
        self.assertNotEqual(french["title"], "Someone without permission sees the data")
        self.send("PUT", self.url(f"/{dpia_id}/risks/{french['id']}"),
                  json={"title": french["title"], "likelihood": 2, "severity": 2})
        db = storage.connect(self.path)
        stored = next(r for r in storage.list_dpia_risks(db, self.org, dpia_id)
                      if r["id"] == french["id"])
        db.close()
        self.assertEqual(stored["title"], "Someone without permission sees the data")
        self.assertEqual(stored["likelihood"], 2)

    def test_delete_draft(self):
        self.sign_in_as("eve")
        dpia_id = self.start()
        self.assertEqual(self.send("DELETE", self.url(f"/{dpia_id}")).status_code, 204)
        self.assertEqual(self.client.get(self.url(f"/{dpia_id}")).status_code, 404)

    def test_roles(self):
        self.sign_in_as("eve")
        dpia_id = self.start()
        self.sign_in_as("vic")
        self.assertEqual(self.client.get(self.url(f"/{dpia_id}")).status_code, 200)
        self.assertFalse(self.client.get(self.url()).json()["can_edit"])
        self.assertEqual(self.send("POST", self.url("/check"), json={
            "activity_ids": [self.support], "answers": {}, "decision": "do"}).status_code, 403)
        self.assertEqual(self.send("PUT", self.url(f"/{dpia_id}/sections/context"),
                                   json={"values": {"current": "x"}}).status_code, 403)
        self.sign_in_as("rex")
        self.assertEqual(self.client.get(self.url()).status_code, 403)
        self.sign_in_as("out")
        self.assertEqual(self.client.get(self.url()).status_code, 404)


if __name__ == "__main__":
    unittest.main()
