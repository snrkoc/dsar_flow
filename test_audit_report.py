"""Tests of audit_report.py: the audit-ready compliance report (build, PDF, approval, roles)."""
import io
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path

import pypdf

import access
import audit
import audit_report as ar
import auth
import storage
import wizard_apply as wa
from test_wizard import complete

PW = "correct horse battery"
NOW = datetime(2026, 12, 16, 10, 0)
START, END = date(2025, 12, 16), date(2026, 12, 16)


def pdf_text(pdf_bytes: bytes) -> str:
    return "\n".join(page.extract_text() for page in pypdf.PdfReader(io.BytesIO(pdf_bytes)).pages)


class ReportTest(unittest.TestCase):
    """Without accounts (open mode): content of the report."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = storage.connect(str(Path(self.tmp.name) / "t.db"))
        self.org = storage.add_organisation(self.db, "demo", "Asso Test", "association")

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def fill(self):
        storage.update_organisation(self.db, self.org, "demo", address="Rue 1", town="Lausanne")
        storage.save_wizard(self.db, self.org, "demo", complete(), 9)
        wa.apply(self.db, self.org, "demo", complete())
        storage.add_case(self.db, "Jean Secret", date(2026, 11, 20), "GDPR", org_id=self.org)
        storage.add_case(self.db, "Old Requester", date(2024, 1, 10), "GDPR", org_id=self.org)
        storage.add_incident(self.db, self.org, "demo", "Laptop of Marie Dupont stolen",
                             "2026-12-10T09:00", reported_by="Pierre Reporter")

    def build(self, **kwargs):
        data = ar.collect(self.db, self.org, START, END, **kwargs)
        return ar.build(data, "Ana Muster", NOW)

    def section(self, report, key):
        return next(s for s in report.sections if s.key == key)

    def test_empty_organisation_gives_a_complete_draft(self):
        report = self.build()
        self.assertEqual(report.status, ar.DRAFT)
        keys = [s.key for s in report.sections]
        for key in ("profile", "ropa", "processors", "notices", "security", "dpia", "requests",
                    "incidents", "log", "plan", "method"):
            self.assertIn(key, keys)
        self.assertNotIn("consent", keys)  # no activity based on consent
        pdf = ar.to_pdf(report)
        self.assertTrue(pdf.startswith(b"%PDF"))
        text = pdf_text(pdf)
        self.assertIn("Data protection compliance report", text)
        self.assertIn("DRAFT", text)
        self.assertIn("No processing activity recorded yet.", text)

    def test_sections_follow_the_data(self):
        self.fill()
        report = self.build()
        ropa = dict(self.section(report, "ropa").facts)
        self.assertEqual(ropa["Activities"], "6")
        self.assertEqual(ropa["With sensitive data"], "1")
        self.assertEqual(self.section(report, "ropa").status, "todo")
        self.assertEqual(len(self.section(report, "processors").tables[0].rows), 4)
        self.assertGreater(report.counts["todo"], 0)
        self.assertTrue(report.open_items)
        profile = dict(self.section(report, "profile").facts)
        self.assertEqual(profile["FADP"], "Applies")

    def test_no_names_of_people_who_asked_or_reported(self):
        self.fill()
        text = pdf_text(ar.to_pdf(self.build()))
        for name in ("Jean Secret", "Old Requester", "Marie Dupont", "Pierre Reporter"):
            self.assertNotIn(name, text)
        self.assertIn("INC-001", text)
        self.assertIn("Request no.", text)

    def test_period_filters_requests_and_incidents(self):
        self.fill()
        requests = dict(self.section(self.build(), "requests").facts)
        self.assertEqual(requests["Received in the period"], "1")
        self.assertEqual(requests["Open now"], "2")  # open requests are listed whatever the date
        data = ar.collect(self.db, self.org, date(2026, 12, 11), date(2026, 12, 16))
        incidents = dict(self.section(ar.build(data, "x", NOW), "incidents").facts)
        self.assertEqual(incidents["Recorded in the period"], "0")
        with self.assertRaises(ValueError):
            ar.collect(self.db, self.org, END, START)

    def test_default_period_is_twelve_months(self):
        self.assertEqual(ar.default_period(date(2026, 12, 16)),
                         (date(2025, 12, 16), date(2026, 12, 16)))
        self.assertEqual(ar.default_period(date(2028, 2, 29))[0], date(2027, 2, 28))
        self.assertTrue(ar.in_period("2026-01-05T10:00", START, END))
        self.assertFalse(ar.in_period("", START, END))

    def test_appendix_with_ropa_records(self):
        self.fill()
        report = self.build(include_fiches=True)
        self.assertEqual(len(report.fiches), 6)
        text = pdf_text(ar.to_pdf(report))
        self.assertIn("Appendix B: Record of processing activities", text)
        self.assertIn("Appendix C: Data flow map", text)
        self.assertIn("Purpose (let. b)", text)
        without = pdf_text(ar.to_pdf(self.build()))
        self.assertNotIn("Appendix B: Record of processing activities", without)
        self.assertIn("Appendix B: Data flow map", without)

    def test_data_flows_section(self):
        self.fill()
        report = self.build()
        section = next(s for s in report.sections if s.key == "flows")
        self.assertEqual(section.title, "Data flows")
        self.assertIn("FADP art. 12 para. 2 let. c, d and g", section.basis)
        self.assertEqual(dict(section.facts)["Activities on the map"], "6")
        self.assertIsNotNone(report.flow_map)

    def test_unicode_names_print(self):
        storage.update_organisation(self.db, self.org, "demo", name="Œuvre d’entraide – Café €")
        text = pdf_text(ar.to_pdf(self.build()))
        self.assertIn("Œuvre d’entraide – Café €", text)

    def test_log_groups(self):
        self.assertEqual(ar.log_group("consent form CF-001 version 1 approved"),
                         "Approvals and confirmations")
        self.assertEqual(ar.log_group("export downloaded: RoPA PDF"), "Exports and downloads")
        self.assertEqual(ar.log_group("activity REF-002 deleted"), "Deletions")
        self.assertEqual(ar.log_group("member eve added as editor"), "Team and access changes")
        self.assertEqual(ar.log_group("activity REF-001 changed"), "")

    def test_without_accounts_the_log_section_says_so(self):
        log = self.section(self.build(), "log")
        self.assertIn("not switched on", log.empty)

    def test_draft_and_approval_in_open_mode(self):
        self.fill()
        report, pdf = ar.draft(self.db, self.org, "demo", START, END)
        self.assertFalse(report.approved)
        self.assertEqual(storage.list_audit_reports(self.db, self.org), [])  # drafts not kept
        saved = ar.approve(self.db, self.org, "demo", START, END, now=NOW)
        self.assertEqual(saved["number"], "CR-2026-001")
        self.assertEqual(saved["sha256"], ar.fingerprint(saved["pdf"]))
        text = pdf_text(saved["pdf"])
        self.assertIn("CR-2026-001", text)
        self.assertNotIn("DRAFT", text)
        again = ar.approve(self.db, self.org, "demo", START, END, now=NOW)
        self.assertEqual(again["number"], "CR-2026-002")
        listed = storage.list_audit_reports(self.db, self.org)
        self.assertEqual([r["number"] for r in listed], ["CR-2026-002", "CR-2026-001"])
        self.assertNotIn("pdf", listed[0])
        self.assertEqual(ar.file_name(report), "compliance_report_2026-12-16_draft.pdf")

    def test_stored_report_needs_file_and_fingerprint(self):
        with self.assertRaises(ValueError):
            storage.add_audit_report(self.db, self.org, "demo", "CR-2026-001", "2026-01-01",
                                     "2026-12-01", "Ana", "2026-12-16", "abc", b"%PDF",
                                     ar.REPORT_VERSION)


class ReportAccessTest(unittest.TestCase):
    """With accounts: roles, audit log entry, hash chain."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = storage.connect(str(Path(self.tmp.name) / "t.db"))
        db = self.db
        self.root = auth.create_user(db, "root@castrum.ch", "Root", PW, platform_admin=True)
        for name in ("ada", "eve", "rex", "vic"):
            auth.create_user(db, f"{name}@example.ch", name.capitalize(), PW, user_id=name)
        self.org = storage.add_organisation(db, self.root, "Club", "association", owner="ada")
        storage.add_member(db, self.org, "eve", "editor", "ada")
        storage.add_member(db, self.org, "rex", "reporter", "ada")
        storage.add_member(db, self.org, "vic", "viewer", "ada")

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def test_roles(self):
        for user in ("ada", "eve"):
            self.assertTrue(ar.may_generate(self.db, self.org, user))
            self.assertTrue(ar.may_download(self.db, self.org, user))
        self.assertFalse(ar.may_generate(self.db, self.org, "vic"))
        self.assertTrue(ar.may_download(self.db, self.org, "vic"))
        for user in ("rex", self.root):
            self.assertFalse(ar.may_download(self.db, self.org, user))
        for user in ("vic", "rex", self.root):
            with self.assertRaises(access.AccessDenied):
                ar.approve(self.db, self.org, user, START, END)
            with self.assertRaises(access.AccessDenied):
                ar.draft(self.db, self.org, user, START, END)
        self.assertEqual(storage.list_audit_reports(self.db, self.org), [])

    def test_approval_is_signed_and_logged(self):
        saved = ar.approve(self.db, self.org, "eve", START, END, now=NOW)
        self.assertEqual(saved["approved_by"], "Eve (DPO / Editor)")
        self.assertIn("Approved by Eve (DPO / Editor)", pdf_text(saved["pdf"]))
        entry = audit.entries(self.db, org_id=self.org, limit=1)[0]
        self.assertIn("compliance report CR-2026-001 approved", entry["action"])
        self.assertIn(saved["sha256"], entry["action"])
        self.assertEqual(entry["user_id"], "eve")

    def test_log_section_counts_and_checks_the_chain(self):
        storage.add_activity(self.db, self.org, "eve", "Members", "Manage members")
        ar.approve(self.db, self.org, "eve", START, date.today(), now=NOW)
        data = ar.collect(self.db, self.org, START, date.today())
        log = next(s for s in ar.build(data, "Eve", NOW).sections if s.key == "log")
        facts = dict(log.facts)
        self.assertEqual(facts["Approvals and confirmations"], "1")
        self.assertTrue(facts["Log intact"].startswith("Yes"))
        self.assertIn("Eve", log.tables[0].rows[0][2])
        with self.db:
            self.db.execute("UPDATE audit.audit_log SET action = 'changed' WHERE id = 1")
        data = ar.collect(self.db, self.org, START, date.today())
        log = next(s for s in ar.build(data, "Eve", NOW).sections if s.key == "log")
        self.assertTrue(dict(log.facts)["Log intact"].startswith("No"))

    def test_deleting_the_organisation_removes_its_reports(self):
        ar.approve(self.db, self.org, "ada", START, END, now=NOW)
        storage.delete_organisation(self.db, self.org, "ada", "Club")
        count = self.db.execute("SELECT COUNT(*) FROM audit_reports").fetchone()[0]
        self.assertEqual(count, 0)


if __name__ == "__main__":
    unittest.main()
