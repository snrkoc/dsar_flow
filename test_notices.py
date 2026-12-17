"""Tests of the privacy notice and cookie notice drafts (notices.py) and their storage."""
import os
import tempfile
import unittest
from datetime import date

import notice_texts as nx
import notices as nt
import registre_check as rc
import storage

TODAY = date(2026, 12, 11)
ORG = {"name": "Asso Lac", "legal_form": "association", "address": "Rue du Lac 1",
       "postcode": "1003", "town": "Lausanne", "contact_email": "info@asso.ch",
       "contact_phone": "", "adviser_name": "", "adviser_company": "", "adviser_email": "",
       "gdpr_applies": "no", "eu_representative": ""}


def activity(id_, **extra):
    base = {"id": id_, "ref": f"REF-{id_:03d}", "name": f"Activity {id_}", "role": "controller",
            "status": "active", "purpose": "Manage members", "sub_purposes": [],
            "data_subjects": ["members"], "data_subjects_note": "",
            "data_categories": [{"category": "identity", "description": "Name, e-mail",
                                 "retention": "Membership, then 2 years"}],
            "sensitive": [], "recipients": [], "transfers": [], "security": ["backup"],
            "updated_at": "2026-12-10T10:00:00+01:00"}
    base.update(extra)
    return base


def processor(id_, **extra):
    base = {"id": id_, "ref": f"DP-{id_:03d}", "name": f"Provider {id_}", "service": "",
            "service_type": "email", "hosting_country": "Switzerland", "provider_country": "",
            "access_countries": [], "safeguard": "", "activity_ids": [1],
            "updated_at": "2026-12-10T10:00:00+01:00"}
    base.update(extra)
    return base


def texts(notice):
    return [f["text"] for f in notice["findings"]]


def refs(notice):
    return [f["reference"] for f in notice["findings"]]


class PrivacyNoticeTest(unittest.TestCase):
    def test_filled_from_record(self):
        notice = nt.privacy_notice(ORG, [activity(1)], [processor(1)],
                                   {"other_sources": "no", "automated": "no"}, TODAY)
        md = nt.to_markdown(notice)
        self.assertIn("# Privacy notice of Asso Lac", md)
        self.assertIn("Rue du Lac 1, 1003 Lausanne", md)
        self.assertIn("Purpose: Manage members", md)
        self.assertIn("Provider 1", md)
        self.assertIn("We do not disclose personal data outside Switzerland.", md)
        self.assertIn("Membership, then 2 years", md)
        self.assertIn("(FADP art. 25)", md)
        self.assertNotIn("GDPR", md.split("## 1.")[1])  # no GDPR items when it does not apply
        self.assertNotIn("[To complete:", md)
        self.assertEqual(notice["findings"], [])
        titles = [s["title"] for s in notice["sections"]]
        self.assertEqual(titles[1], "1. Who is responsible for your data")
        self.assertEqual(titles[-1], "10. Entry into force and changes")  # no gaps
        self.assertIn("7. How we protect the data", titles)
        self.assertIn("- Backups", md)
        self.assertIn("This notice applies from 11.12.2026.", md)

    def test_missing_address_and_activities_are_actions(self):
        org = dict(ORG, address="", postcode="", town="", contact_email="")
        notice = nt.privacy_notice(org, [], [], {}, TODAY)
        actions = [f for f in notice["findings"] if f["level"] == nt.ACTION]
        self.assertIn("FADP art. 19 para. 2 let. a", [f["reference"] for f in actions])
        self.assertIn("FADP art. 19 para. 2 let. b", [f["reference"] for f in actions])
        self.assertIn("[To complete: postal address]", nt.to_markdown(notice))
        self.assertEqual(notice["findings"][0]["level"], nt.ACTION)  # most urgent first

    def test_countries_abroad_are_named_even_if_adequate(self):
        notice = nt.privacy_notice(ORG, [activity(1)], [
            processor(1, hosting_country="Germany"),
            processor(2, hosting_country="India", safeguard="standard_clauses")], {}, TODAY)
        md = nt.to_markdown(notice)
        self.assertIn("Germany (Provider 1): a country with adequate data protection", md)
        self.assertIn("India (Provider 2): protected by: standard contractual clauses", md)
        self.assertIn("copy of the safeguards", md)

    def test_country_without_safeguard_is_action(self):
        notice = nt.privacy_notice(ORG, [activity(1)], [processor(1, hosting_country="India")],
                                   {}, TODAY)
        self.assertIn("[To complete: safeguard", nt.to_markdown(notice))
        self.assertTrue(any(f["level"] == nt.ACTION and "India" in f["text"]
                            for f in notice["findings"]))

    def test_foreign_provider_with_swiss_servers_is_to_check(self):
        notice = nt.privacy_notice(ORG, [activity(1)], [processor(1, provider_country="United "
                                                                  "States")], {}, TODAY)
        self.assertTrue(any("foreign provider" in t for t in texts(notice)))

    def test_processor_role_activities_left_out(self):
        notice = nt.privacy_notice(ORG, [activity(1), activity(2, role="processor",
                                                               name="Client payroll")], [],
                                   {}, TODAY)
        self.assertNotIn("Client payroll", nt.to_markdown(notice))
        self.assertTrue(any("data processor for others" in t for t in texts(notice)))

    def test_gdpr_needs_legal_basis_and_interest(self):
        org = dict(ORG, gdpr_applies="yes")
        notice = nt.privacy_notice(org, [activity(1), activity(2)], [], {
            "legal_bases": {"1": {"basis": "legitimate_interests", "interest": ""}}}, TODAY)
        self.assertIn("GDPR art. 13 para. 1 let. c, art. 14 para. 1 let. c", refs(notice))
        self.assertIn("GDPR art. 13 para. 1 let. d, art. 14 para. 2 let. b", refs(notice))
        notice = nt.privacy_notice(org, [activity(1)], [], {
            "legal_bases": {"1": {"basis": "consent"}}}, TODAY)
        md = nt.to_markdown(notice)
        self.assertIn("Legal basis (GDPR): your consent.", md)
        self.assertIn("withdraw your consent", md)
        self.assertIn("(art. 77)", md)

    def test_retention_missing(self):
        act = activity(1, data_categories=[{"category": "identity", "description": "Name"}])
        notice = nt.privacy_notice(ORG, [act], [], {}, TODAY)
        finding = next(f for f in notice["findings"] if "Retention" in f["text"])
        self.assertEqual(finding["level"], nt.CHECK)
        notice = nt.privacy_notice(dict(ORG, gdpr_applies="yes"), [act], [], {}, TODAY)
        finding = next(f for f in notice["findings"] if "Retention" in f["text"])
        self.assertEqual(finding["level"], nt.ACTION)

    def test_other_sources_and_automated_decisions(self):
        notice = nt.privacy_notice(ORG, [activity(1)], [], {"other_sources": "yes",
                                                            "automated": "yes"}, TODAY)
        self.assertIn("FADP art. 19 para. 3; GDPR art. 14 para. 2 let. f", refs(notice))
        self.assertIn("FADP art. 19 para. 5", refs(notice))
        self.assertIn("FADP art. 21 para. 1; GDPR art. 13 para. 2 let. f", refs(notice))
        notice = nt.privacy_notice(ORG, [activity(1)], [], {}, TODAY)
        self.assertIn("[To complete: whether decisions", nt.to_markdown(notice))

    def test_exports(self):
        notice = nt.privacy_notice(dict(ORG, name="Asso <b>“Lac”</b>"), [activity(1)], [], {},
                                   TODAY)
        page = nt.to_html(notice)
        self.assertIn("&lt;b&gt;", page)
        self.assertNotIn("<b>", page)
        self.assertIn("<mark>[To complete:", page)
        self.assertTrue(nt.to_pdf(notice).startswith(b"%PDF"))

    def test_scope_law_and_forum(self):
        acts = [activity(1), activity(2, name="Staff")]
        notice = nt.privacy_notice(ORG, acts, [], {"scope_ids": [2], "audience": "our staff",
                                                   "law_forum": "Swiss law applies."}, TODAY)
        md = nt.to_markdown(notice)
        self.assertIn("It is meant for: our staff.", md)
        self.assertIn("### Staff", md)
        self.assertNotIn("### Activity 1", md)
        self.assertIn("Applicable law and place of jurisdiction", md)
        self.assertIn("Swiss law applies.", md)

    def test_missing_security_is_to_check(self):
        notice = nt.privacy_notice(ORG, [activity(1, security=[])], [], {}, TODAY)
        self.assertIn("FADP art. 8", refs(notice))

    def test_guided_checklist(self):
        settings = {"other_sources": "no", "automated": "no"}
        notice = nt.privacy_notice(ORG, [activity(1)], [processor(1)], settings, TODAY)
        rows = nt.guided_checklist(notice, settings)
        self.assertEqual(len(rows), len(nt.GUIDED_QUESTIONS))
        self.assertEqual([r["key"] for r in rows if r["status"] == "open"], ["scope"])
        notice = nt.privacy_notice(dict(ORG, gdpr_applies="yes"), [activity(1, security=[])],
                                   [processor(1, hosting_country="India")], {}, TODAY)
        rows = {r["key"]: r for r in nt.guided_checklist(notice, {"audience": "members"})}
        for key in ("basis", "security", "abroad", "other"):
            self.assertEqual(rows[key]["status"], "open", key)
        self.assertEqual(rows["scope"]["status"], "answered")
        self.assertEqual(rows["purposes"]["status"], "answered")
        # "data from others" belongs to Other, not to "Which data and which people?"
        notice = nt.privacy_notice(ORG, [activity(1)], [processor(1)], {}, TODAY)
        rows = {r["key"]: r for r in nt.guided_checklist(notice, {})}
        self.assertEqual(rows["data"]["status"], "answered")
        self.assertEqual(rows["other"]["status"], "open")
        # a GDPR reference ending in "let. a" or "let. c" does not open the wrong question
        notice = nt.privacy_notice(dict(ORG, gdpr_applies="yes"), [activity(
            1, data_categories=[{"category": "identity", "description": "", "retention": ""}])],
            [processor(1)], {}, TODAY)
        rows = {r["key"]: r for r in nt.guided_checklist(notice, {})}
        for key in ("controller", "processors", "abroad"):
            self.assertEqual(rows[key]["status"], "answered", key)
        for key in ("retention", "basis"):
            self.assertEqual(rows[key]["status"], "open", key)

    def test_findings_say_what_to_fill_in(self):
        org = dict(ORG, gdpr_applies="yes", address="", postcode="", town="")
        notice = nt.privacy_notice(org, [activity(1, data_categories=[], security=[])],
                                   [processor(1, hosting_country="")], {}, TODAY)
        fixes = [f for item in notice["findings"] for f in item["fixes"]]
        self.assertIn(nt.fix("org", ("address", "postcode", "town")), fixes)
        self.assertIn(nt.fix("activity", ("data_categories",), 1), fixes)
        self.assertIn(nt.fix("activity", ("retention",), 1), fixes)
        self.assertIn(nt.fix("activity", ("security",), 1), fixes)
        self.assertIn(nt.fix("setting", ("legal_basis",), 1), fixes)
        self.assertIn(nt.fix("processor", ("hosting_country",), 1), fixes)
        rows = {r["key"]: r for r in nt.guided_checklist(notice, {})}
        self.assertEqual(rows["scope"]["fixes"], [nt.fix("setting", ("audience", "scope_ids"))])
        self.assertIn(nt.fix("activity", ("retention",), 1), rows["retention"]["fixes"])
        self.assertEqual(rows["law"]["fixes"], [])  # answered: nothing to fill in

    def test_changed_since(self):
        self.assertEqual(nt.changed_since("", [activity(1)], []), [])
        self.assertEqual(nt.changed_since("2026-12-09T00:00:00+01:00", [activity(1)],
                                          [processor(1)]), ["REF-001 Activity 1",
                                                            "DP-001 Provider 1"])
        self.assertEqual(nt.changed_since("2026-12-11T00:00:00+01:00", [activity(1)], []), [])


class CookieNoticeTest(unittest.TestCase):
    ROW = {"name": "_ga", "provider": "Google", "category": "statistics",
           "purpose": "Count visits", "duration": "2 years", "country": "United States"}

    def test_non_essential_needs_a_way_to_refuse(self):
        notice = nt.cookie_notice(ORG, {"website": "asso.ch", "cookies": [self.ROW]}, TODAY)
        self.assertTrue(any(f["level"] == nt.ACTION and f["reference"] == "LTC art. 45c let. b"
                            for f in notice["findings"]))
        notice = nt.cookie_notice(ORG, {"website": "asso.ch", "cookies": [self.ROW],
                                        "refuse": ["banner"], "sensitive_site": "no",
                                        "profiling": "no"}, TODAY)
        self.assertFalse(any(f["level"] == nt.ACTION for f in notice["findings"]))
        md = nt.to_markdown(notice)
        self.assertIn("You can refuse the other cookies at any time through the cookie banner",
                      md)
        self.assertIn("United States: Google", md)

    def test_sensitive_site_needs_opt_in(self):
        settings = {"website": "asso.ch", "cookies": [self.ROW], "refuse": ["banner"],
                    "sensitive_site": "yes", "profiling": "no"}
        notice = nt.cookie_notice(ORG, settings, TODAY)
        self.assertTrue(any(f["level"] == nt.ACTION and "express consent" in f["text"]
                            for f in notice["findings"]))
        notice = nt.cookie_notice(ORG, dict(settings, consent_model="opt_in"), TODAY)
        self.assertFalse(any("express consent" in t for t in texts(notice)))
        self.assertIn("only after you agree", nt.to_markdown(notice))

    def test_essential_only_needs_no_choice(self):
        row = dict(self.ROW, name="session", category="essential", country="")
        notice = nt.cookie_notice(ORG, {"website": "asso.ch", "cookies": [row]}, TODAY)
        self.assertEqual(notice["findings"], [])

    def test_gdpr_needs_opt_in(self):
        org = dict(ORG, gdpr_applies="yes")
        settings = {"website": "asso.ch", "cookies": [dict(self.ROW, duration="")],
                    "refuse": ["banner"], "consent_model": "opt_out"}
        notice = nt.cookie_notice(org, settings, TODAY)
        self.assertIn(nt.EU_COOKIE_REFS, [f["reference"] for f in notice["findings"]
                                          if f["level"] == nt.ACTION])
        self.assertIn("CJEU C-673/17 Planet49, point 3 of the ruling", refs(notice))
        self.assertEqual(nt.cookie_settings_for(org, {})["consent_model"], "opt_in")
        self.assertEqual(nt.cookie_settings_for(ORG, {})["consent_model"], "opt_out")
        self.assertEqual(nt.cookie_settings_for(org, {"consent_model": "opt_out"})
                         ["consent_model"], "opt_out")  # a saved choice is kept
        self.assertTrue(nt.opt_out_error(org, "opt_out", ""))
        self.assertEqual(nt.opt_out_error(org, "opt_out", "No EU visitors"), "")
        self.assertEqual(nt.opt_out_error(ORG, "opt_out", ""), "")
        notice = nt.cookie_notice(org, dict(settings, opt_out_reason="No EU visitors"), TODAY)
        finding = next(f for f in notice["findings"] if f["reference"] == nt.EU_COOKIE_REFS)
        self.assertEqual(finding["level"], nt.CHECK)
        self.assertIn("No EU visitors", finding["text"])

    def test_clean_rows(self):
        rows = nt.clean_cookie_rows([{"name": None, "category": "x"},
                                     {"name": " a ", "category": "bad", "purpose": float("nan")}])
        self.assertEqual(rows, [{"name": "a", "provider": "", "category": "", "purpose": "",
                                 "duration": "", "country": ""}])


class ConsentTrackingTest(unittest.TestCase):
    def findings(self, act, settings=None):
        notice = nt.privacy_notice(dict(ORG, gdpr_applies="yes"), [act], [processor(1)],
                                   settings or {}, TODAY)
        return [f for f in notice["findings"] if f["reference"] == rc.CONSENT_REFERENCE]

    def test_consent_basis_asks_where_consents_are_kept(self):
        found = self.findings(activity(1), {"legal_bases": {"1": {"basis": "consent"}}})
        self.assertEqual(len(found), 1)
        self.assertIn("where the consents are kept", found[0]["text"])
        self.assertEqual(found[0]["fixes"][0]["fields"],
                         ["consent", "consent_where", "consent_withdraw", "consent_proof"])
        rows = nt.guided_checklist(nt.privacy_notice(
            dict(ORG, gdpr_applies="yes"), [activity(1)], [processor(1)],
            {"legal_bases": {"1": {"basis": "consent"}}}, TODAY), {})
        self.assertIn(found[0]["text"], [f["text"] for r in rows if r["key"] == "basis"
                                         for f in r["findings"]])

    def test_complete_or_other_basis_gives_no_consent_finding(self):
        self.assertEqual(self.findings(activity(1), {"legal_bases": {"1": {"basis": "contract"}}}),
                         [])
        done = activity(1, consent="yes", consent_where="Tool", consent_withdraw="Link",
                        consent_proof="Log")
        self.assertEqual(self.findings(done, {"legal_bases": {"1": {"basis": "consent"}}}), [])
        self.assertEqual(len(self.findings(activity(1, consent="yes"))), 1)  # ticked in the RoPA


class EditedTextTest(unittest.TestCase):
    def notice(self, **settings):
        return nt.privacy_notice(dict(ORG, gdpr_applies="yes"), [activity(1)],
                                 [processor(1)], settings, TODAY)

    def test_generated_text_reads_back_the_same(self):
        for notice in (self.notice(), self.notice(language="fr")):
            md = nt.to_markdown(notice)
            self.assertEqual(nt.to_markdown(nt.from_markdown(md, notice)), md)

    def test_edited_text_is_used_and_flagged_when_the_data_changes(self):
        generated = self.notice()
        md = nt.to_markdown(generated)
        edited = md.replace("## ", "## Edited ", 1) + "\nA sentence of our own.\n"
        settings = {"edited": {"body": edited, "base": md}}
        shown, state = nt.with_edits(generated, settings)
        self.assertEqual(state, "edited")
        self.assertIn("A sentence of our own.", nt.to_markdown(shown))
        self.assertIn("A sentence of our own.", nt.to_html(shown))
        self.assertTrue(nt.to_pdf(shown).startswith(b"%PDF"))
        changed = self.notice(audience="members")
        self.assertEqual(nt.with_edits(changed, settings)[1], "outdated")
        self.assertEqual(nt.with_edits(changed, {})[1], "generated")

    def test_text_before_the_first_section_is_kept(self):
        notice = nt.from_markdown("# Title\n\nIntro line\nsame paragraph\n\n- a\n- b\n",
                                  self.notice())
        self.assertEqual(notice["title"], "Title")
        self.assertEqual(notice["sections"][0]["blocks"],
                         [("p", "Intro line same paragraph"), ("ul", ["a", "b"])])
        self.assertEqual(nt.to_markdown(notice),
                         "# Title\n\nIntro line same paragraph\n\n- a\n- b\n")


class NoticeLanguageTest(unittest.TestCase):
    def test_every_language_has_every_text_and_label(self):
        for lang in nx.LANGUAGES:
            self.assertEqual(set(nx.TEXTS[lang]), set(nx.TEXTS["en"]), lang)
            self.assertEqual(set(nx.LABELS[lang]), set(nx.LABELS["en"]), lang)
            for group, labels in nx.LABELS["en"].items():
                self.assertEqual(set(nx.LABELS[lang][group]), set(labels), (lang, group))

    def french(self, **settings):
        org = dict(ORG, gdpr_applies="yes")
        base = {"language": "fr", "other_sources": "no", "automated": "no",
                "legal_bases": {"1": {"basis": "consent"}}}
        base.update(settings)
        return nt.privacy_notice(org, [activity(1, purpose="Gérer les membres", data_categories=[
            {"category": "identity", "description": "", "retention": "Membership, then 2 years"}
        ])], [processor(1, hosting_country="Germany")], base, TODAY)

    def test_french_privacy_notice_uses_swiss_terms(self):
        notice = self.french()
        md = nt.to_markdown(notice)
        self.assertEqual(notice["lang"], "fr")
        self.assertIn("# Politique de confidentialité d'Asso Lac", md)
        for term in ("Le responsable du traitement est :", "(sous-traitants)", "(art. 25 LPD)",
                     "PFPDT", "RGPD", "Allemagne (Provider 1) : un État dont la législation",
                     "Identité, coordonnées, images", "Membres", "votre consentement",
                     "de retirer votre consentement", "Cette politique s'applique dès le "
                     "11.12.2026."):
            self.assertIn(term, md)
        for english in ("FADP", "data controller", "To complete", "Purpose:"):
            self.assertNotIn(english, md)

    def test_text_typed_in_english_is_flagged_then_replaced(self):
        notice = self.french()
        self.assertEqual(notice["foreign_texts"], ["Membership, then 2 years"])
        flagged = [f for f in notice["findings"] if f["where"] == nt.WHERE_TEXTS]
        self.assertEqual(len(flagged), 1)
        self.assertIn("French", flagged[0]["text"])
        self.assertIn("Membership, then 2 years", nt.to_markdown(notice))  # used as typed
        notice = self.french(text_overrides={"fr": [
            {"original": "Membership, then 2 years", "text": "Durée de l'affiliation, puis 2 ans"}
        ]})
        self.assertEqual(notice["foreign_texts"], [])
        self.assertIn("Durée de l'affiliation, puis 2 ans", nt.to_markdown(notice))
        self.assertNotIn(nt.WHERE_TEXTS, [f["where"] for f in notice["findings"]])
        # the English notice ignores the French wording and flags nothing
        notice = self.french(language="en", text_overrides={"fr": [
            {"original": "Membership, then 2 years", "text": "Durée de l'affiliation"}]})
        self.assertIn("Membership, then 2 years", nt.to_markdown(notice))
        self.assertEqual(notice["foreign_texts"], ["Gérer les membres"])

    def test_text_language_hint(self):
        self.assertEqual(nt.text_language("Membership, then 2 years"), "en")
        self.assertEqual(nt.text_language("Cotisations des membres"), "fr")
        self.assertEqual(nt.text_language("Newsletter"), "")  # cannot tell: not flagged
        self.assertEqual(nt.text_language(""), "")

    def test_unknown_language_falls_back_to_english(self):
        self.assertEqual(nt.notice_language({"language": "xx"}), "en")
        self.assertEqual(nt.todo("purpose", "fr"), "[À compléter : purpose]")

    def test_notice_language_follows_document_language(self):
        self.assertEqual(nt.notice_language({}, {"canton": "VD"}), "fr")
        self.assertEqual(nt.notice_language({}, {"canton": "ZH"}), "en")
        self.assertEqual(nt.notice_language({}, {"canton": "VD", "document_language": "en"}), "en")
        self.assertEqual(nt.notice_language({"language": "en"}, {"canton": "VD"}), "en")

    def test_french_cookie_notice_and_exports(self):
        notice = nt.cookie_notice(ORG, {
            "language": "fr", "consent_model": "opt_in", "refuse": ["banner", "settings_link"],
            "cookies": [{"name": "_ga", "provider": "Google", "category": "statistics",
                         "purpose": "", "duration": "2 ans", "country": "United States"}]},
            TODAY)
        md = nt.to_markdown(notice)
        self.assertIn("# Politique en matière de cookies d'Asso Lac", md)
        self.assertIn("via la bannière cookies affichée lors de votre première visite, ou via "
                      "le lien « Paramètres des cookies »", md)
        self.assertIn("_ga (Google, États-Unis) : [À compléter : finalité]", md)
        self.assertIn("[À compléter : adresse du site web]", md)
        page = nt.to_html(notice)
        self.assertIn('<html lang="fr">', page)
        self.assertIn("<mark>[À compléter : finalité]</mark>", page)
        self.assertTrue(nt.to_pdf(notice).startswith(b"%PDF"))
        self.assertEqual(nx.of_name("Club Vaud", "fr"), "de Club Vaud")


class NoticeStorageTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = storage.connect(os.path.join(self.tmp.name, "t.db"))
        self.org = storage.add_organisation(self.db, "anna", "Asso", "association", owner="anna")
        self.other = storage.add_organisation(self.db, "ben", "Other", "association",
                                              owner="ben")

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def test_settings_saved_per_organisation(self):
        self.assertEqual(storage.get_notice_settings(self.db, self.org, "privacy"), {})
        self.assertTrue(storage.save_notice_settings(self.db, self.org, "privacy", "anna",
                                                     {"website": "asso.ch"}))
        self.assertFalse(storage.save_notice_settings(self.db, self.org, "privacy", "anna",
                                                      {"website": "asso.ch"}))
        self.assertEqual(storage.get_notice_settings(self.db, self.org, "privacy"),
                         {"website": "asso.ch"})
        self.assertEqual(storage.get_notice_settings(self.db, self.other, "privacy"), {})
        events = [e["action"] for e in storage.list_registre_events(self.db, self.org)]
        self.assertIn("privacy notice settings saved", events)

    def test_settings_refused(self):
        with self.assertRaises(ValueError):
            storage.save_notice_settings(self.db, self.org, "letters", "anna", {})
        with self.assertRaises(ValueError):
            storage.save_notice_settings(self.db, self.org, "privacy", "anna",
                                         {"website": "x\x00"})
        with self.assertRaises(ValueError):
            storage.save_notice_settings(self.db, self.org, "privacy", "anna",
                                         {"sources_text": "x" * 2001})
        with self.assertRaises(ValueError):
            storage.save_notice_settings(self.db, self.org, "privacy", "", {})
        storage.save_notice_settings(self.db, self.org, "privacy", "anna",
                                     {"sources_text": "line one\r\nline two"})

    def test_versions_numbered_per_kind(self):
        self.assertEqual(storage.approve_notice(self.db, self.org, "privacy", "anna", "# A"), 1)
        self.assertEqual(storage.approve_notice(self.db, self.org, "privacy", "anna", "# B",
                                                "published", "2027-01-01"), 2)
        self.assertEqual(storage.approve_notice(self.db, self.org, "cookies", "anna", "# C"), 1)
        versions = storage.list_notice_versions(self.db, self.org, "privacy")
        self.assertEqual([(v["version"], v["body"], v["approved_by"]) for v in versions],
                         [(2, "# B", "anna"), (1, "# A", "anna")])
        self.assertEqual(versions[0]["effective_date"], "2027-01-01")
        self.assertTrue(versions[1]["effective_date"])  # today by default
        self.assertEqual(versions[1]["body"], "# A")  # the old version is kept as it was
        self.assertEqual(storage.list_notice_versions(self.db, self.other, "privacy"), [])
        with self.assertRaises(ValueError):
            storage.approve_notice(self.db, self.org, "privacy", "anna", "  ")


if __name__ == "__main__":
    unittest.main()
