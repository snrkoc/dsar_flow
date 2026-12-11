import io
import unittest
import zipfile
from xml.dom import minidom

import pypdf

import registre_check as rc
import registre_export as rx
import storage


class ExportTest(unittest.TestCase):
    def setUp(self):
        self.db = storage.connect(":memory:")
        self.org = storage.add_organisation(
            self.db, "Tester", "Association Exemple", "association", postcode="1003",
            town="Lausanne", canton="VD", responsible_name="Anna Présidente",
            adviser_company="Conseil Exemple Sàrl", adviser_email="dpo@example.ch")
        example = rc.example_activity("association")
        storage.add_activity(self.db, self.org, "Tester", example.pop("name"), example.pop("purpose"),
                             transfers=[{"country": "Inde", "safeguard": "standard_clauses",
                                         "recipient": "Support provider"}],
                             joint_controllers=["Fédération Exemple"], **example)
        storage.save_register_check(self.db, self.org, "Tester", 2027, {"volunteers": 30},
                                    rc.NO, rc.NO)

    def tearDown(self):
        self.db.close()

    def data(self):
        return (storage.get_organisation(self.db, self.org),
                storage.list_activities(self.db, self.org),
                storage.latest_register_check(self.db, self.org))

    def test_xlsx_is_a_valid_workbook_with_one_sheet_per_fiche(self):
        workbook = zipfile.ZipFile(io.BytesIO(rx.to_xlsx(*self.data())))
        for name in workbook.namelist():
            minidom.parseString(workbook.read(name))  # every part is well-formed XML
        names = workbook.read("xl/workbook.xml").decode()
        self.assertIn('name="RoPA"', names)
        self.assertIn('name="REF-001 Member management (exam"', names)  # 31-character limit
        first = workbook.read("xl/worksheets/sheet1.xml").decode()
        for text in ("Association Exemple", "Anna Présidente", "Conseil Exemple Sàrl",
                     "exempt (30 collaborators)", "REF-001"):
            self.assertIn(text, first)
        fiche = workbook.read("xl/worksheets/sheet2.xml").decode()
        for text in ("Purpose (let. b)", "Fédération Exemple", "Abroad: Inde", "Not adequate",
                     "Recipient: Data processors (service providers)"):
            self.assertIn(text, fiche)

    def test_xlsx_escapes_markup_in_user_text(self):
        org, activities, check = self.data()
        activities[0]["name"] = "<b>&\"x\"</b>"
        workbook = zipfile.ZipFile(io.BytesIO(rx.to_xlsx(org, activities, check)))
        for name in workbook.namelist():
            minidom.parseString(workbook.read(name))

    def test_pdf_contains_the_register(self):
        text = pypdf.PdfReader(io.BytesIO(rx.to_pdf(*self.data()))).pages[0].extract_text()
        for expected in ("Record of processing activities (RoPA)", "Ordinance on Data Protection",
                         "Association Exemple",
                         "REF-001", "Purpose (let. b)", "Not adequate"):
            self.assertIn(expected, text)

    def test_empty_register_exports(self):
        org = storage.get_organisation(self.db, self.org)
        self.assertTrue(rx.to_pdf(org, [], None).startswith(b"%PDF"))
        zipfile.ZipFile(io.BytesIO(rx.to_xlsx(org, [], None)))


class AdequacyAndExamplesTest(unittest.TestCase):
    def test_adequacy(self):
        self.assertEqual(rc.adequacy("France")[0], "adequate")
        self.assertEqual(rc.adequacy("germany")[0], "adequate")
        self.assertEqual(rc.adequacy("USA")[0], "conditional")
        self.assertEqual(rc.adequacy("Japon")[0], "not_listed")
        self.assertEqual(rc.adequacy("Suisse")[0], "switzerland")
        self.assertEqual(rc.adequacy("")[0], "not_listed")

    def test_company_and_association_texts(self):
        self.assertIn("Associations with fewer than 250", rc.help_text("association"))
        self.assertIn("Companies and other private-law bodies", rc.help_text("sarl"))
        self.assertNotIn("volunteers", rc.help_text("sa"))
        self.assertIn("associations", rc.HELP_FR)  # French kept for the French version
        self.assertIn("entreprises", rc.HELP_FR_COMPANY)
        self.assertEqual(rc.subject_order("sa")[0], "staff")
        self.assertEqual(rc.subject_order("association")[0], "members")
        self.assertEqual(sorted(rc.subject_order("sa")), sorted(rc.DATA_SUBJECTS))

    def test_examples_are_valid_activities(self):
        db = storage.connect(":memory:")
        for form in ("association", "sa"):
            org = storage.add_organisation(db, "T", f"Org {form}", form)
            example = rc.example_activity(form)
            storage.add_activity(db, org, "T", example.pop("name"), example.pop("purpose"), **example)
        db.close()


if __name__ == "__main__":
    unittest.main()
