"""Tests for menu.py: sections of the top menu, role filtering and the page a section opens."""
import unittest

import access
import menu


class MenuTest(unittest.TestCase):
    def test_every_menu_page_is_in_exactly_one_section(self):
        pages = menu.all_pages()
        self.assertEqual(len(pages), len(set(pages)))
        self.assertEqual(len(pages), 11)

    def test_every_role_page_except_home_and_account_pages_is_in_a_section(self):
        outside = {"home", "members", "account", "report-request", "incidents"}
        for role in ("admin", "editor", "viewer"):
            self.assertEqual(access.PAGES[role] - set(menu.all_pages()) - outside, set(), role)

    def test_five_sections_in_order(self):
        self.assertEqual([s.key for s in menu.SECTIONS],
                         ["overview", "records", "documents", "events", "security"])
        self.assertEqual([s.title for s in menu.SECTIONS],
                         ["Overview", "Records", "Documents", "Requests and incidents", "Security"])

    def test_admin_sees_all_sections_and_pages(self):
        shown = menu.sections_for(access.PAGES["admin"])
        self.assertEqual([s.pages for s in shown], [s.pages for s in menu.SECTIONS])

    def test_viewer_has_no_setup_wizard(self):
        shown = menu.sections_for(access.PAGES["viewer"])
        self.assertEqual(shown[0].pages, ("dashboard",))
        self.assertEqual(len(shown), 5)

    def test_empty_sections_are_dropped(self):
        shown = menu.sections_for({"home", "incidents", "account"})
        self.assertEqual([(s.key, s.pages) for s in shown], [("events", ("incidents",))])
        self.assertEqual(menu.sections_for({"home"}), [])

    def test_section_of(self):
        self.assertEqual(menu.section_of("dpia").key, "records")
        self.assertEqual(menu.section_of("documents").key, "documents")
        self.assertIsNone(menu.section_of("home"))
        self.assertIsNone(menu.section_of("members"))

    def test_landing_page_is_first_page_then_last_used(self):
        records = menu.SECTIONS[1]
        self.assertEqual(menu.landing_page(records, {}), "ropa")
        last = menu.remember({}, "dpia")
        self.assertEqual(menu.landing_page(records, last), "dpia")
        self.assertEqual(menu.landing_page(menu.SECTIONS[0], last), "dashboard")

    def test_landing_page_ignores_a_page_the_role_no_longer_has(self):
        overview = menu.sections_for(access.PAGES["viewer"])[0]
        self.assertEqual(menu.landing_page(overview, {"overview": "wizard"}), "dashboard")

    def test_remember_ignores_pages_outside_sections(self):
        last = {"records": "ropa"}
        self.assertEqual(menu.remember(last, "account"), last)
        self.assertEqual(menu.remember(last, "processors"), {"records": "processors"})
        self.assertEqual(last, {"records": "ropa"})  # not changed in place


if __name__ == "__main__":
    unittest.main()
