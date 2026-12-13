"""Streamlit app tests for the DPIA page (runs in a temporary folder with a fresh dsar.db)."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

from streamlit.testing.v1 import AppTest

sys.path.insert(0, str(Path(__file__).parent))
import dpia as dp  # noqa: E402
import dpia_catalogue as dc  # noqa: E402
import apptest_login  # noqa: E402
import storage  # noqa: E402

APP = str(Path(__file__).parent / "app.py")


class DpiaPageTest(unittest.TestCase):
    def setUp(self):
        self._cwd = os.getcwd()
        self._tmp = tempfile.TemporaryDirectory()
        os.chdir(self._tmp.name)
        os.environ["DSAR_AUTO_INBOX"] = "0"
        db = storage.connect()
        self.org = storage.add_organisation(db, "demo", "Asso Aide", "association")
        self.act = storage.add_activity(
            db, self.org, "demo", "Counselling", "Advise people", data_subjects=["beneficiaries"],
            sensitive=["health"])
        db.close()

    def tearDown(self):
        os.chdir(self._cwd)
        self._tmp.cleanup()

    def run_page(self):
        app = apptest_login.app(APP)
        app.switch_page("modules/dpia.py")
        app.run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        return app

    def key(self, name):
        return f"{name}__{self.org}"

    def test_overview_and_faq(self):
        app = self.run_page()
        texts = " ".join(m.value for m in app.markdown)
        self.assertIn("0 of 1 in order", texts)
        self.assertIn("Your next steps", texts)
        self.assertIn("We do not know yet whether this activity needs a DPIA", texts)
        self.assertTrue(any("What is a DPIA?" in e.label for e in app.expander))
        # the next-step button opens the Check tab with the activity chosen
        app.button(key=self.key(f"dpia_go_next_{self.act}")).click().run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        self.assertIn("Check", app.session_state[self.key("dpia_tab")])
        self.assertEqual(app.session_state[self.key("dpia_chk_acts")], [self.act])

    def test_check_starts_dpia(self):
        app = self.run_page()
        app.multiselect(key=self.key("dpia_chk_acts")).set_value([self.act]).run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        tag = str(self.act)
        app.segmented_control(key=self.key(f"dpia_q_sens_large_{tag}")).set_value(dc.YES).run()
        self.assertIn("Required", " ".join(m.value for m in app.markdown))
        # exemptions are asked once the result is "required"
        app.segmented_control(key=self.key(f"dpia_q_legal_obligation_{tag}"))
        next(b for b in app.button if "Confirm as Demo" in b.label).click().run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        db = storage.connect()
        self.assertEqual(storage.list_dpia_checks(db, self.org)[0]["result"], dp.REQUIRED)
        dpias = storage.list_dpias(db, self.org)
        self.assertEqual(len(dpias), 1)
        db.close()
        self.assertIn("Assessments", app.session_state[self.key("dpia_tab")])
        self.assertEqual(app.session_state[self.key("dpia_pick")], dpias[0]["id"])
        texts = " ".join(m.value for m in app.markdown)
        self.assertIn("Complete these parts before approval", texts)
        self.assertIn("done</text>", texts)
        self.assertTrue(any(b.key and b.key.startswith("dpia_edit_") for b in app.button))

    def test_approved_dpia_is_locked(self):
        db = storage.connect()
        dpia_id = storage.start_dpia(db, self.org, "demo", "Counselling DPIA", [self.act])
        for section, fields in dc.FIELDS.items():
            storage.save_dpia_sections(db, self.org, dpia_id, "demo", section,
                                       {k: "x" for k, _, _ in fields})
        storage.save_dpia_sections(db, self.org, dpia_id, "demo", "principles",
                                   {k: "yes" for k, _, _ in dc.PRINCIPLES})
        for risk in storage.list_dpia_risks(db, self.org, dpia_id):
            storage.update_dpia_risk(db, self.org, dpia_id, risk["id"], "demo", likelihood=2,
                                     severity=2, other_measures="rules",
                                     res_likelihood=1, res_severity=2)
        storage.approve_dpia(db, self.org, dpia_id, "demo", "acceptable", "fine")
        db.close()
        app = self.run_page()
        infos = " ".join(i.value for i in app.info)
        self.assertIn("This version is locked", infos)
        self.assertFalse(any(b.key and b.key.startswith("dpia_edit_") for b in app.button))
        texts = " ".join(m.value for m in app.markdown)
        self.assertIn("Before the measures", texts)
        self.assertIn("After the measures", texts)
        next(b for b in app.button if b.label == "Start a new version").click().run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        db = storage.connect()
        self.assertEqual(storage.get_dpia(db, self.org, dpia_id)["version"], 2)
        db.close()

    def test_high_risk_points_to_adviser(self):
        db = storage.connect()
        storage.update_organisation(db, self.org, "demo", adviser_name="Ana Conseil")
        dpia_id = storage.start_dpia(db, self.org, "demo", "D", [self.act])
        for risk in storage.list_dpia_risks(db, self.org, dpia_id):
            storage.update_dpia_risk(db, self.org, dpia_id, risk["id"], "demo", likelihood=4,
                                     severity=4, res_likelihood=4, res_severity=4)
        db.close()
        app = self.run_page()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        self.assertIn("consult them first", " ".join(i.value for i in app.info))
        texts = " ".join(m.value for m in app.markdown)
        self.assertIn("Ana Conseil", texts)
        self.assertIn("Otherwise consult the FDPIC", texts)

    def test_high_risk_without_adviser_offers_appointment(self):
        db = storage.connect()
        dpia_id = storage.start_dpia(db, self.org, "demo", "D", [self.act])
        risk = storage.list_dpia_risks(db, self.org, dpia_id)[0]
        storage.update_dpia_risk(db, self.org, dpia_id, risk["id"], "demo", likelihood=4,
                                 severity=4, res_likelihood=4, res_severity=4)
        for other in storage.list_dpia_risks(db, self.org, dpia_id)[1:]:
            storage.update_dpia_risk(db, self.org, dpia_id, other["id"], "demo", likelihood=1,
                                     severity=1, res_likelihood=1, res_severity=1)
        db.close()
        app = self.run_page()
        texts = " ".join(m.value for m in app.markdown)
        self.assertIn("consult the FDPIC or a DPO", texts)
        self.assertIn("info@alpinelegalcyber.ch", texts)

    def test_risk_dialog_saves(self):
        db = storage.connect()
        dpia_id = storage.start_dpia(db, self.org, "demo", "D", [self.act])
        risk = storage.list_dpia_risks(db, self.org, dpia_id)[0]
        db.close()
        app = self.run_page()
        app.button(key=self.key(f"dpia_edit_{risk['id']}")).click().run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        app.select_slider(key=f"dpia_l_{risk['id']}").set_value(3)
        app.select_slider(key=f"dpia_s_{risk['id']}").set_value(4)
        next(b for b in app.button if b.label == "Save" and "dpia_risk_form" in
             (b.form_id or "")).click().run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        db = storage.connect()
        saved = next(r for r in storage.list_dpia_risks(db, self.org, dpia_id)
                     if r["id"] == risk["id"])
        db.close()
        self.assertEqual((saved["likelihood"], saved["severity"]), (3, 4))


if __name__ == "__main__":
    unittest.main()
