"""Languages: i18n.py rules, the French catalogue, and the EN / FR switch in the app."""
import os
import re
import sys
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path

from babel.messages.extract import extract_from_dir
from babel.messages.pofile import read_po
from streamlit.testing.v1 import AppTest

sys.path.insert(0, str(Path(__file__).parent))
import apptest_login  # noqa: E402
import auth  # noqa: E402
import glossary  # noqa: E402
import i18n  # noqa: E402
import notice_texts  # noqa: E402
import storage  # noqa: E402

ROOT = Path(__file__).parent
APP = str(ROOT / "app.py")
FR_PO = ROOT / "locale" / "fr" / "LC_MESSAGES" / "messages.po"
PLACEHOLDER = re.compile(r"\{[a-z_0-9]*\}")
NOT_FRENCH = re.compile(r"\b(FADP|GDPR|FDPIC)\b")


def code_texts() -> set:
    """Every text in the code marked with _(), N_() or ngettext(), as pybabel finds it."""
    with open(ROOT / "babel.cfg") as handle:
        from babel.messages.frontend import parse_mapping_cfg
        method_map, options_map = parse_mapping_cfg(handle)
    found = set()
    for _file, _line, message, _comments, _context in extract_from_dir(
            str(ROOT), method_map, options_map):
        found.add(tuple(message) if isinstance(message, (list, tuple)) else message)
    return found


def french_catalogue():
    with FR_PO.open("rb") as handle:
        return read_po(handle, locale="fr")


class LanguageRulesTest(unittest.TestCase):
    def test_normalise_and_browser(self):
        self.assertEqual(i18n.from_browser("fr-CH"), "fr")
        self.assertEqual(i18n.from_browser("fr_FR"), "fr")
        self.assertEqual(i18n.from_browser("de-CH"), "en")
        self.assertEqual(i18n.from_browser(None), "en")
        self.assertEqual(i18n.normalise("FR"), "fr")

    def test_document_default_from_canton(self):
        for canton in ("VD", "GE", "NE", "JU", "FR", "VS", "vd"):
            self.assertEqual(i18n.document_default(canton), "fr", canton)
        for canton in ("ZH", "BE", "", None):
            self.assertEqual(i18n.document_default(canton), "en", canton)

    def test_legal_ref_english(self):
        self.assertEqual(i18n.legal_ref("FADP", 19, 1, "a"), "FADP art. 19 para. 1 let. a")
        self.assertEqual(i18n.legal_ref("OPDo", 15), "OPDo art. 15")
        self.assertEqual(i18n.legal_ref("GDPR", 6, 1, "a"), "GDPR art. 6 para. 1 let. a")

    def test_legal_ref_french(self):
        self.assertEqual(i18n.legal_ref("FADP", 19, 1, "a", "fr"), "art. 19, al. 1, let. a, LPD")
        self.assertEqual(i18n.legal_ref("FADP", 49, 1, lang="fr"), "art. 49, al. 1, LPD")
        self.assertEqual(i18n.legal_ref("OPDo", 15, lang="fr"), "art. 15 OPDo")
        self.assertEqual(i18n.legal_ref("GDPR", 6, 1, "a", "fr"), "art. 6, par. 1, point a), RGPD")
        self.assertEqual(i18n.legal_ref("LPrD", 3, 2, "e", "fr"), "art. 3, al. 2, let. e, LPrD")

    def test_legal_ref_never_nlpd_and_unknown_law(self):
        for law in i18n.LAWS:
            for lang in i18n.LANGUAGES:
                self.assertNotIn("nLPD", i18n.legal_ref(law, 1, 1, "a", lang))
        with self.assertRaises(ValueError):
            i18n.legal_ref("nLPD", 1)

    def test_dates(self):
        day = date(2026, 12, 17)
        self.assertEqual(i18n.format_date(day, "en"), "17.12.2026")
        self.assertEqual(i18n.format_date(day, "fr"), "17.12.2026")
        self.assertEqual(i18n.format_date("2026-12-17", "fr", long=True), "17 décembre 2026")
        self.assertEqual(i18n.format_date(day, "en", long=True), "17 December 2026")
        self.assertEqual(i18n.format_datetime(datetime(2026, 12, 17, 14, 30), "fr"),
                         "17.12.2026 14:30")
        self.assertEqual(i18n.format_date(None, "fr"), "")

    def test_numbers_group_thousands(self):
        self.assertNotEqual(i18n.format_number(1250, "fr"), "1250")
        self.assertNotEqual(i18n.format_number(1250, "en"), "1250")

    def test_gettext_and_fallback(self):
        self.assertEqual(i18n.gettext("Dashboard", "fr"), "Tableau de bord")
        self.assertEqual(i18n.gettext("Dashboard", "en"), "Dashboard")
        self.assertEqual(i18n.gettext("No such text anywhere", "fr"), "No such text anywhere")
        self.assertEqual(i18n.ngettext("1 request", "{n} requests", 3, "en"), "{n} requests")
        self.assertEqual(i18n.ngettext("1 request", "{n} requests", 1, "fr"), "1 request")

    def test_catalogue_data_in_french(self):
        """translated() changes only marked texts; keys and typed texts stay as they are."""
        data = {"title": "Recruitment", "key": "recruitment", "items": ["Low", "my own text"],
                "pair": ("Medium", 3)}
        self.assertEqual(i18n.translated(data, "fr"),
                         {"title": "Recrutement", "key": "recruitment",
                          "items": ["Faible", "my own text"], "pair": ("Moyen", 3)})
        self.assertIs(i18n.translated(data, "en"), data)

    def test_texts_with_values_translate_later(self):
        text = i18n.fmt(i18n.N_("Data processors: {names}"), names="Mailchimp")
        self.assertEqual(text, "Data processors: Mailchimp")  # a normal English str
        self.assertEqual(i18n.gettext(text, "fr"), "Sous-traitants\u00a0: Mailchimp")
        joined = i18n.Joined("; ", ["Low", "Medium"])
        self.assertEqual(joined, "Low; Medium")
        self.assertEqual(i18n.gettext(joined, "fr"), "Faible; Moyen")

    def test_text_with_context(self):
        """ "Open" the status and "Open" the button have their own French words."""
        status = i18n.pgettext("status", "Open")
        self.assertEqual(status, "Open")
        self.assertEqual(i18n.gettext(status, "fr"), "Ouvert")
        self.assertEqual(i18n.gettext("Open", "fr"), "Ouvrir")

    def test_codes_are_never_translated(self):
        """Status codes that the screens compare ("open", "done") have no plain translation:
        their labels use a context, so a deep translation of rule data keeps the codes."""
        plain = {key for key in i18n.catalogue("fr").messages if isinstance(key, str)}
        codes = {"open", "done", "other", "answered", "required", "exempt", "processor",
                 "security", "retention", "source", "where", "law", "left", "to review",
                 "not applicable", "out of scope", "closed", "draft", "approved"}
        self.assertEqual(plain & codes, set())

    def test_french_legal_refs_in_text(self):
        self.assertEqual(i18n.find_refs("art. 12, al. 2, let. a et al. 3, LPD", "fr"),
                         [("FADP", "12", "2", "a")])
        self.assertEqual(i18n.find_refs("art. 3, 13 et 14 RGPD", "fr"), [("GDPR", "3", None, None)])
        self.assertEqual(i18n.find_refs("art. 5, let. c, ch. 3 et 4, LPD", "fr"),
                         [("FADP", "5", None, "c")])

    def test_french_spacing(self):
        self.assertEqual(i18n.punctuate("Contact : x ?", "fr"), "Contact\u00a0: x\u00a0?")
        self.assertEqual(i18n.punctuate("Contact : x", "en"), "Contact : x")
        self.assertEqual(i18n.punctuate("https://a.ch", "fr"), "https://a.ch")


class FrenchCatalogueTest(unittest.TestCase):
    """The French catalogue must hold every screen text, complete and in Swiss terms."""

    @classmethod
    def setUpClass(cls):
        cls.catalogue = french_catalogue()
        cls.entries = {(tuple(m.id) if isinstance(m.id, (list, tuple)) else m.id): m
                       for m in cls.catalogue if m.id}

    def test_every_code_text_is_translated(self):
        missing = sorted(str(text) for text in code_texts() - set(self.entries))
        self.assertEqual(missing, [], "run pybabel extract + update (README, Languages)")
        for key, message in self.entries.items():
            strings = message.string if isinstance(message.string, (list, tuple)) \
                else [message.string]
            self.assertFalse(message.fuzzy, f"fuzzy: {key}")
            self.assertTrue(all(strings), f"no French for: {key}")

    def test_placeholders_match(self):
        for key, message in self.entries.items():
            sources = key if isinstance(key, tuple) else (key,)
            strings = message.string if isinstance(message.string, (list, tuple)) \
                else [message.string]
            expected = set(PLACEHOLDER.findall(" ".join(sources)))
            for text in strings:
                self.assertEqual(set(PLACEHOLDER.findall(text)), expected, key)

    def test_swiss_terms(self):
        for key, message in self.entries.items():
            strings = message.string if isinstance(message.string, (list, tuple)) \
                else [message.string]
            for text in strings:
                self.assertNotIn("nLPD", text, key)
                self.assertIsNone(NOT_FRENCH.search(text), f"English law name in: {text}")
            for source in (key if isinstance(key, tuple) else (key,)):
                self.assertNotIn("nLPD", source)
                self.assertIsNone(re.search(r"\bLPD\b", source), f"French law name in: {source}")

    def test_glossary_terms(self):
        """Names chosen by Koc on 2026-12-17."""
        self.assertEqual(i18n.gettext("Processors and transfers", "fr"),
                         "Sous-traitants et communication à l'étranger")
        self.assertEqual(i18n.gettext("Privacy notices", "fr"), "Politique de confidentialité")
        self.assertEqual(i18n.gettext("Requests", "fr"), "Droit d'accès")
        self.assertEqual(i18n.gettext("DPIA", "fr"), "AIPD")


def same_refs(english: str, french: str) -> bool:
    """True when the French text holds the same legal references as the English one: same
    articles, paragraphs and letters, and every law the English names."""
    en, fr = i18n.find_refs(english, "en"), i18n.find_refs(french, "fr")
    parts = lambda refs: sorted(tuple(x or "" for x in ref[1:]) for ref in refs)  # noqa: E731
    laws = lambda refs: sorted({ref[0] for ref in refs if ref[0]})  # noqa: E731
    # French may name the law where English leaves it to the context, never the reverse
    return parts(en) == parts(fr) and set(laws(en)) <= set(laws(fr))


def flat(value) -> list:
    """Every text in a template value (a text, a list or a dict of texts)."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, (list, tuple)):
        return [text for item in value for text in flat(item)]
    if isinstance(value, dict):
        return [text for key in sorted(value) for text in flat(value[key])]
    return []


def french_pairs():
    """(where, English, French) for every screen text and legal template text."""
    for message in french_catalogue():
        if not message.id:
            continue
        sources = message.id if isinstance(message.id, (list, tuple)) else [message.id]
        strings = message.string if isinstance(message.string, (list, tuple)) \
            else [message.string]
        yield f"messages.po: {sources[0]}", " ".join(sources[:1]), strings[0]
    for name in ("TEXTS", "LABELS"):
        table = getattr(notice_texts, name)
        for key in table["en"]:
            yield (f"notice_texts.{name}[{key}]", " ".join(flat(table["en"][key])),
                   " ".join(flat(table["fr"].get(key))))


class TerminologyTest(unittest.TestCase):
    """Glossary, legal references and law names in every French text (step 2 of the design)."""

    def test_french_uses_glossary_terms(self):
        problems = [f"{where}: needs {missing}" for where, en, fr in french_pairs()
                    if (missing := glossary.missing_terms(en, fr))]
        self.assertEqual(problems, [])

    def test_french_keeps_every_legal_reference(self):
        problems = [f"{where}: {i18n.find_refs(en, 'en')} != {i18n.find_refs(fr, 'fr')}"
                    for where, en, fr in french_pairs() if not same_refs(en, fr)]
        self.assertEqual(problems, [])

    def test_french_reference_style(self):
        problems = [f"{where}: {fr}" for where, _en, fr in french_pairs()
                    if i18n.FRENCH_STYLE_PROBLEM.search(fr) or NOT_FRENCH.search(fr)]
        self.assertEqual(problems, [])

    def test_no_forbidden_words_in_visible_texts(self):
        for where, en, fr in french_pairs():
            for word in glossary.FORBIDDEN:
                self.assertNotIn(word, en + fr, where)

    def test_english_screens_use_english_law_names(self):
        """Screen files hold English texts only: FADP, GDPR and FDPIC, never LPD, RGPD or
        PFPDT (stored key "nLPD" excepted, never shown)."""
        import ast
        french = re.compile(r"\b(LPD|RGPD|PFPDT)\b")
        files = [ROOT / "app.py", ROOT / "ui.py", *sorted((ROOT / "modules").glob("*.py"))]
        problems = []
        for path in files:
            for node in ast.walk(ast.parse(path.read_text())):
                if isinstance(node, ast.Constant) and isinstance(node.value, str) \
                        and node.value != "nLPD" and french.search(node.value):
                    problems.append(f"{path.name}:{node.lineno}: {node.value[:60]}")
        self.assertEqual(problems, [])

    def test_find_refs_both_styles(self):
        self.assertEqual(i18n.find_refs("FADP art. 19 para. 1 let. a and art. 17", "en"),
                         [("FADP", "19", "1", "a"), (None, "17", None, None)])
        self.assertEqual(i18n.find_refs("art. 6, par. 1, point a), RGPD", "fr"),
                         [("GDPR", "6", "1", "a")])
        self.assertTrue(same_refs("FADP art. 26 para. 1 let. a", "art. 26, al. 1, let. a, LPD"))
        self.assertFalse(same_refs("FADP art. 26 para. 1 let. a", "art. 26, al. 1, LPD"))
        self.assertTrue(i18n.FRENCH_STYLE_PROBLEM.search("art. 26 al. 1 let. a LPD"))

    def test_glossary_check(self):
        self.assertEqual(glossary.missing_terms("the data controller", "le responsable"),
                         ["responsable du traitement"])
        self.assertEqual(glossary.missing_terms("Requests", "Demandes"), [])  # tab name only


class LanguageStorageTest(unittest.TestCase):
    def setUp(self):
        self._cwd = os.getcwd()
        self._tmp = tempfile.TemporaryDirectory()
        os.chdir(self._tmp.name)
        self.db = storage.connect()
        apptest_login.ensure_user(self.db, "demo")

    def tearDown(self):
        self.db.close()
        os.chdir(self._cwd)
        self._tmp.cleanup()

    def test_user_language(self):
        self.assertIsNone(auth.get_user(self.db, "demo")["language"])
        auth.set_language(self.db, "demo", "fr")
        self.assertEqual(auth.get_user(self.db, "demo")["language"], "fr")
        with self.assertRaises(ValueError):
            auth.set_language(self.db, "demo", "de")

    def test_document_language_of_organisation(self):
        org_id = storage.add_organisation(self.db, "demo", "Club", "association", owner="demo",
                                          postcode="1003", town="Lausanne", canton="VD")
        org = storage.get_organisation(self.db, org_id)
        self.assertEqual(storage.document_language(org), "fr")  # from the canton
        storage.update_organisation(self.db, org_id, "demo", document_language="en")
        self.assertEqual(storage.document_language(storage.get_organisation(self.db, org_id)),
                         "en")
        with self.assertRaises(ValueError):
            storage.update_organisation(self.db, org_id, "demo", document_language="xx")
        self.assertEqual(storage.document_language(None), "en")


class LanguageSwitchAppTest(unittest.TestCase):
    def setUp(self):
        self._cwd = os.getcwd()
        self._tmp = tempfile.TemporaryDirectory()
        os.chdir(self._tmp.name)
        os.environ["DSAR_AUTO_INBOX"] = "0"
        db = storage.connect()
        apptest_login.ensure_user(db, "demo")
        apptest_login.ensure_user(db, "eve")
        org = storage.add_organisation(db, "demo", "Club", "association", owner="demo")
        storage.add_member(db, org, "eve", "editor", "demo")
        db.close()

    def tearDown(self):
        os.chdir(self._cwd)
        self._tmp.cleanup()

    def run_app(self, user_id):
        app = apptest_login.app(APP, user_id).run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        return app

    def labels(self, app):
        current = [re.sub(r"<[^>]+>", "", m.value) for m in app.markdown
                   if 'class="current"' in m.value]
        return [link.label for link in app.get("page_link")] + current

    def test_switch_to_french_is_saved_and_kept_per_session(self):
        french = self.run_app("demo")
        english = self.run_app("demo")
        self.assertIn("Dashboard", self.labels(french))
        french.get("button_group")[0].set_value("fr").run()
        self.assertFalse(french.exception, [e.value for e in french.exception])
        self.assertIn("Tableau de bord", self.labels(french))
        self.assertIn("Registre", self.labels(french))
        # The other open session keeps its language until it signs in again.
        english.run()
        self.assertIn("Dashboard", self.labels(english))
        # Saved on the account: a new sign-in starts in French.
        db = storage.connect()
        self.assertEqual(auth.get_user(db, "demo")["language"], "fr")
        db.close()
        self.assertIn("Tableau de bord", self.labels(self.run_app("demo")))

    def test_other_users_are_not_affected(self):
        french = self.run_app("demo")
        french.get("button_group")[0].set_value("fr").run()
        other = self.run_app("eve")
        self.assertIn("Dashboard", self.labels(other))
        self.assertNotIn("Tableau de bord", self.labels(other))

    def test_sign_in_page_has_switch(self):
        app = AppTest.from_file(APP, default_timeout=30).run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        self.assertTrue(app.get("button_group"))


if __name__ == "__main__":
    unittest.main()
