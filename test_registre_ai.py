"""Tests for the Registre catalogue and AI helpers. The model is replaced by a fake."""
import unittest

import registre_ai as ra
import registre_catalogue as catalogue
import registre_check as rc
import storage


def fake_chat(answer):
    return lambda **kwargs: {"message": {"content": answer}}


def broken_chat(**kwargs):
    raise ConnectionError("Ollama is not running")


class CatalogueTests(unittest.TestCase):
    def test_entries_fit_legal_form(self):
        nonprofit = catalogue.entries_for("association")
        company = catalogue.entries_for("sarl")
        self.assertIn("members", nonprofit)
        self.assertNotIn("customers", nonprofit)
        self.assertIn("customers", company)
        self.assertNotIn("members", company)
        for shared in ("newsletter", "website", "accounting"):
            self.assertIn(shared, nonprofit)
            self.assertIn(shared, company)

    def test_every_entry_is_a_valid_fiche(self):
        conn = storage.connect(":memory:")
        org = storage.add_organisation(conn, "Tester", "Exemple", "association")
        for key in catalogue.CATALOGUE:
            with self.subTest(key=key):
                fiche = catalogue.draft_fiche(key)
                storage.add_activity(conn, org, "Tester", fiche.pop("name"), fiche.pop("purpose"),
                                     **fiche)
        self.assertEqual(len(storage.list_activities(conn, org)), len(catalogue.CATALOGUE))

    def test_draft_is_a_copy(self):
        fiche = catalogue.draft_fiche("members")
        fiche["data_categories"][0]["description"] = "changed"
        self.assertNotEqual(catalogue.CATALOGUE["members"]["data_categories"][0]["description"],
                            "changed")
        self.assertEqual(fiche["status"], "draft")

    def test_catalogue_texts_raise_no_flags_by_themselves(self):
        for key in catalogue.CATALOGUE:
            with self.subTest(key=key):
                self.assertEqual(ra.open_flags(catalogue.draft_fiche(key)), {})


class SuggestTests(unittest.TestCase):
    def test_keeps_catalogue_order_and_drops_unknown_keys(self):
        chat = fake_chat('{"activities": ["website", "members", "hack", "customers"]}')
        self.assertEqual(ra.suggest_activities("Un club", "association", chat),
                         ["members", "website"])

    def test_broken_answer(self):
        with self.assertRaises(ra.AIUnavailable):
            ra.suggest_activities("Un club", "association", fake_chat("sure!"))
        with self.assertRaises(ra.AIUnavailable):
            ra.suggest_activities("Un club", "association", fake_chat('{"activities": "all"}'))

    def test_model_not_running(self):
        with self.assertRaises(ra.AIUnavailable):
            ra.suggest_activities("Un club", "association", broken_chat)

    def test_empty_description(self):
        with self.assertRaises(ValueError):
            ra.suggest_activities("  ", "association", fake_chat('{"activities": []}'))

    def test_long_description_is_cut_and_schema_limits_keys(self):
        seen = {}

        def chat(**kwargs):
            seen.update(kwargs)
            return {"message": {"content": '{"activities": []}'}}
        ra.suggest_activities("x" * 5000, "sa", chat)
        self.assertEqual(len(seen["messages"][1]["content"]), ra.MAX_DESCRIPTION)
        allowed = seen["format"]["properties"]["activities"]["items"]["enum"]
        self.assertEqual(allowed, catalogue.entries_for("sa"))

    def test_keyword_rules(self):
        text = ("Association à Lausanne qui offre une aide sociale aux migrants, avec 40 "
                "bénévoles. Nous recevons des dons et envoyons une newsletter.")
        self.assertEqual(ra.keyword_activities(text, "association"),
                         ["donors", "volunteers", "beneficiaries", "newsletter"])
        self.assertEqual(ra.keyword_activities(
            "Software company, 30 employees, we hire developers, B2B customers, website.", "sa"),
            ["customers", "staff", "recruitment", "website"])
        self.assertEqual(ra.keyword_activities("Nous donnons des données", "association"), [])


class SensitiveFlagTests(unittest.TestCase):
    def test_flags(self):
        cases = {
            "Certificats médicaux des employés": "health",
            "Liste des membres de la paroisse": "beliefs",
            "Suivi par le service social": "social_aid",
            "Extrait du casier judiciaire des moniteurs": "prosecution",
            "Allergies alimentaires des enfants": "health",
            "Empreintes digitales pour la pointeuse": "biometric",
            "Analyse ADN": "genetic",
            "Mitglieder der Gewerkschaft": "beliefs",
        }
        for text, category in cases.items():
            with self.subTest(text=text):
                self.assertIn(category, ra.flag_sensitive(text))

    def test_no_flags_on_ordinary_data(self):
        for text in ("Nom, e-mail, cotisations", "Numéro AVS, salaire", "Pénalités de retard",
                     "Racine du site", "Données des donateurs"):
            with self.subTest(text=text):
                self.assertEqual(ra.flag_sensitive(text), {})

    def test_open_flags_skip_ticked_and_dismissed(self):
        activity = {"name": "Camp", "purpose": "Organiser le camp",
                    "data_categories": [{"description": "Allergies, certificat médical"}],
                    "recipients": [{"detail": "Paroisse"}], "sensitive": ["health"],
                    "sensitive_dismissed": []}
        self.assertEqual(list(ra.open_flags(activity)), ["beliefs"])
        activity["sensitive_dismissed"] = ["beliefs"]
        self.assertEqual(ra.open_flags(activity), {})

    def test_flag_categories_are_known(self):
        self.assertEqual(set(ra.SENSITIVE_TERMS), set(rc.SENSITIVE_CATEGORIES))


if __name__ == "__main__":
    unittest.main()
