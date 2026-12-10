import unittest

import registre_check as rc


class HeadcountTest(unittest.TestCase):
    def test_every_person_counts_once_whatever_the_rate(self):
        self.assertEqual(rc.total_collaborators({"full_time": 3, "part_time": 5}), 8)

    def test_volunteers_count(self):
        self.assertEqual(rc.total_collaborators({"part_time": 2, "volunteers": 180}), 182)

    def test_consultants_do_not_count(self):
        self.assertEqual(rc.total_collaborators({"full_time": 1, "consultants": 4}), 1)

    def test_user_can_exclude_a_depends_type(self):
        counts = {"full_time": 1, "interns": 3}
        self.assertEqual(rc.total_collaborators(counts), 4)
        self.assertEqual(rc.total_collaborators(counts, excluded={"interns"}), 1)

    def test_rejects_unknown_type_and_negative_number(self):
        with self.assertRaises(ValueError):
            rc.total_collaborators({"members": 80})
        with self.assertRaises(ValueError):
            rc.total_collaborators({"full_time": -1})


class LargeScaleHintTest(unittest.TestCase):
    def test_example_a_sports_club_isolated_certificates(self):
        self.assertEqual(rc.large_scale_hint({"health"}, regular=False), "unlikely")

    def test_example_b_social_aid_regular(self):
        self.assertEqual(rc.large_scale_hint({"health", "social_aid"}, regular=True), "likely")

    def test_no_sensitive_data(self):
        self.assertEqual(rc.large_scale_hint(set(), regular=True), "no")

    def test_other_sensitive_data_regular_is_possible(self):
        self.assertEqual(rc.large_scale_hint({"beliefs"}, regular=True), "possible")

    def test_rejects_unknown_category(self):
        with self.assertRaises(ValueError):
            rc.large_scale_hint({"religion"}, regular=True)


class NlpdCheckTest(unittest.TestCase):
    def test_small_association_without_risk_is_exempt(self):
        result = rc.check_nlpd("association", 80, rc.NO, rc.NO)
        self.assertEqual(result.status, rc.EXEMPT)
        self.assertEqual(result.scope, "")
        self.assertIn("OPDo art. 24", [ref for _, ref in result.reasons])

    def test_250_or_more_is_required_for_all(self):
        result = rc.check_nlpd("association", 250, rc.NO, rc.NO)
        self.assertEqual((result.status, result.scope), (rc.REQUIRED, "all"))

    def test_249_is_still_small(self):
        self.assertEqual(rc.check_nlpd("association", 249, rc.NO, rc.NO).status, rc.EXEMPT)

    def test_large_scale_sensitive_data_requires_risky_activities_only(self):
        result = rc.check_nlpd("association", 182, rc.YES, rc.NO)
        self.assertEqual((result.status, result.scope), (rc.REQUIRED, "risky_only"))
        self.assertIn("OPDo art. 24 let. a", [ref for _, ref in result.reasons])

    def test_high_risk_profiling_requires_register(self):
        result = rc.check_nlpd("foundation", 10, rc.NO, rc.YES)
        self.assertEqual(result.status, rc.REQUIRED)
        self.assertIn("OPDo art. 24 let. b", [ref for _, ref in result.reasons])

    def test_unsure_is_never_exempt(self):
        self.assertEqual(rc.check_nlpd("association", 20, rc.UNSURE, rc.NO).status, rc.TO_REVIEW)
        self.assertEqual(rc.check_nlpd("association", 20, rc.NO, rc.UNSURE).status, rc.TO_REVIEW)

    def test_natural_person_is_exempt_whatever_the_number(self):
        self.assertEqual(rc.check_nlpd("natural_person", 400, rc.NO, rc.NO).status, rc.EXEMPT)

    def test_federal_body_is_out_of_scope(self):
        self.assertEqual(rc.check_nlpd("federal_body", 10, rc.NO, rc.NO).status, rc.OUT_OF_SCOPE)

    def test_rejects_bad_input(self):
        with self.assertRaises(ValueError):
            rc.check_nlpd("club", 10, rc.NO, rc.NO)
        with self.assertRaises(ValueError):
            rc.check_nlpd("association", 10, "maybe", rc.NO)


class GdprCheckTest(unittest.TestCase):
    def test_not_applicable(self):
        self.assertEqual(rc.check_gdpr(rc.NO, 10, rc.NO, rc.YES, rc.NO).status, rc.NOT_APPLICABLE)

    def test_unsure_whether_it_applies(self):
        self.assertEqual(rc.check_gdpr(rc.UNSURE, 10, rc.NO, rc.YES, rc.NO).status, rc.TO_REVIEW)

    def test_member_list_kept_all_year_is_not_occasional(self):
        result = rc.check_gdpr(rc.YES, 10, rc.NO, rc.NO, rc.NO)
        self.assertEqual(result.status, rc.REQUIRED)

    def test_special_categories_require_register(self):
        self.assertEqual(rc.check_gdpr(rc.YES, 10, rc.YES, rc.YES, rc.NO).status, rc.REQUIRED)

    def test_only_occasional_low_risk_is_exempt(self):
        self.assertEqual(rc.check_gdpr(rc.YES, 10, rc.NO, rc.YES, rc.NO).status, rc.EXEMPT)

    def test_250_employees_required(self):
        self.assertEqual(rc.check_gdpr(rc.YES, 250, rc.NO, rc.YES, rc.NO).status, rc.REQUIRED)

    def test_unsure_answer_gives_review(self):
        self.assertEqual(rc.check_gdpr(rc.YES, 10, rc.NO, rc.YES, rc.UNSURE).status, rc.TO_REVIEW)


class HelpTextTest(unittest.TestCase):
    def test_approved_french_text_is_present(self):
        self.assertIn("Faut-il tenir un registre ?", rc.HELP_FR)
        self.assertIn("bénévoles", rc.HELP_FR)
        self.assertIn("ces traitements-là", rc.HELP_FR)


if __name__ == "__main__":
    unittest.main()
