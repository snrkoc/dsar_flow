"""Tests for menu.py: sections of the top menu, role filtering, section of a page."""
import unittest

import access
import menu


class MenuTest(unittest.TestCase):
    def test_every_menu_page_is_in_exactly_one_section(self):
        pages = menu.all_pages()
        self.assertEqual(len(pages), len(set(pages)))
        self.assertEqual(len(pages), 13)

    def test_data_flow_map_in_overview_after_dashboard_for_every_reader(self):
        self.assertEqual(menu.section_of("data-flow").key, "overview")
        self.assertEqual(menu.SECTIONS[0].pages[:2], ("dashboard", "data-flow"))
        for role in ("admin", "editor", "viewer"):
            self.assertIn("data-flow", access.PAGES[role])
        self.assertNotIn("data-flow", access.PAGES["reporter"])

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
        self.assertEqual(shown[0].pages, ("dashboard", "data-flow", "gap-analysis"))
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


if __name__ == "__main__":
    unittest.main()
