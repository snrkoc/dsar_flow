"""Top menu of Castrum DPO: the pages grouped into five sections.

Plain data and rules, no Streamlit, so the menu can be tested on its own and a later frontend can
reuse it. Which pages a person may open is decided elsewhere (access.PAGES); this module only
groups the allowed pages; each section opens a drop-down list of them.
"""
from dataclasses import dataclass

from i18n import pgettext


@dataclass(frozen=True)
class Section:
    """One heading of the top menu and the pages under it (page url paths, in menu order)."""

    key: str
    title: str  # English msgid in context "menu" (i18n.pgettext), translated where it is shown
    pages: tuple


SECTIONS = (
    Section("overview", pgettext("menu", "Overview"),
            ("dashboard", "data-flow", "wizard", "gap-analysis")),
    Section("records", pgettext("menu", "Records"), ("ropa", "processors", "dpia")),
    Section("documents", pgettext("menu", "Documents"),
            ("privacy-notices", "consent-forms", "documents")),
    Section("events", pgettext("menu", "Requests and incidents"), ("requests", "incidents")),
    Section("security", pgettext("menu", "Security"), ("security",)),
)


def all_pages() -> list:
    """Every page url path of the menu, section by section, in menu order."""
    return [page for section in SECTIONS for page in section.pages]


def sections_for(allowed) -> list:
    """The sections a person sees: only the pages in `allowed`, and no empty section."""
    shown = []
    for section in SECTIONS:
        pages = tuple(page for page in section.pages if page in allowed)
        if pages:
            shown.append(Section(section.key, section.title, pages))
    return shown


def section_of(page: str, sections=SECTIONS):
    """The section holding the page (url path), or None (Home, account and admin pages)."""
    return next((section for section in sections if page in section.pages), None)
