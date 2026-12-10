import tempfile
import unittest
from pathlib import Path

import localities
import storage
from tools import update_localities


class LocalitiesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "swiss_localities.csv"
        self.path.write_text("postcode,locality,canton\n1003,Lausanne,VD\n1700,Fribourg,FR\n",
                             encoding="utf-8")
        localities.load.cache_clear()

    def tearDown(self):
        self.tmp.cleanup()
        localities.load.cache_clear()

    def test_load_and_label(self):
        rows = localities.load(self.path)
        self.assertEqual(rows[0], ("1003", "Lausanne", "VD"))
        self.assertEqual(localities.label(rows[0]), "1003 Lausanne (VD)")

    def test_missing_file_gives_no_rows(self):
        self.assertEqual(localities.load(Path(self.tmp.name) / "missing.csv"), ())

    def test_check_combination(self):
        self.assertEqual(localities.check("1003", "Lausanne", "VD", self.path), [])
        self.assertIn("not in the official directory",
                      localities.check("1003", "Genève", "VD", self.path)[0])
        self.assertIn("canton VD", localities.check("1003", "Lausanne", "GE", self.path)[0])

    def test_check_format_without_directory(self):
        missing = Path(self.tmp.name) / "missing.csv"
        self.assertEqual(localities.check("1003", "Anywhere", "VD", missing), [])
        self.assertTrue(localities.check("100", "", "", missing))
        self.assertTrue(localities.check("10a3", "", "", missing))
        self.assertTrue(localities.check("", "", "XX", missing))
        self.assertEqual(localities.check("", "", "", missing), [])

    def test_convert_swisstopo_format(self):
        header = "Ortschaftsname;PLZ;Zusatzziffer;Gemeindename;BFS-Nr;Kantonskürzel;E;N;Sprache\n"
        rows = "".join(f"Ort {n};{1000 + n};0;Gemeinde;1;VD;6.6;46.5;fr\n" for n in range(3100))
        rows += "Vaduz;9490;0;Vaduz;7001;FL;9.5;47.1;de\n"  # Liechtenstein is left out
        converted = update_localities.convert(header + rows)
        self.assertEqual(len(converted), 3100)
        self.assertEqual(converted[0], ("1000", "Ort 0", "VD"))

    def test_convert_refuses_a_short_file(self):
        header = "Ortschaftsname;PLZ;Zusatzziffer;Gemeindename;BFS-Nr;Kantonskürzel;E;N\n"
        with self.assertRaises(ValueError):
            update_localities.convert(header + "Lausanne;1003;0;Lausanne;5586;VD;6.6;46.5\n")


class OrganisationValidationTest(unittest.TestCase):
    def setUp(self):
        self.db = storage.connect(":memory:")

    def tearDown(self):
        self.db.close()

    def add(self, **fields):
        return storage.add_organisation(self.db, "Tester", "Association Exemple", "association",
                                        **fields)

    def test_refuses_bad_postcode_canton_and_email(self):
        for fields in ({"postcode": "12"}, {"canton": "XX"}, {"contact_email": "not-an-address"}):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                self.add(**fields)

    def test_refuses_control_characters_and_long_text(self):
        with self.assertRaises(ValueError):
            self.add(address="Rue\x00 1")
        with self.assertRaises(ValueError):
            self.add(address="x" * 201)

    def test_injection_text_is_stored_as_plain_text(self):
        org_id = self.add(address="'); DROP TABLE organisations; --")
        self.assertEqual(storage.get_organisation(self.db, org_id)["address"],
                         "'); DROP TABLE organisations; --")
        self.assertEqual(len(storage.list_organisations(self.db)), 1)

    def test_accepts_valid_swiss_address(self):
        self.add(address="Rue Exemple 1", postcode="1003", town="Lausanne", canton="VD",
                 contact_email="info@example.ch")


if __name__ == "__main__":
    unittest.main()
