"""Languages of Castrum DPO: screen texts, legal references, dates and numbers.

UI-independent: every function takes the language as an argument and never reads a global
setting. Streamlit serves many users from one process, so a process-wide language (such as
gettext.install) would switch the language of other users.

Screen texts: the English sentence is the key (gettext). French lives in
locale/fr/LC_MESSAGES/messages.po; a missing, empty or fuzzy entry falls back to English.
Legal templates (notices, consent forms, letters, reports) keep their own keyed dictionaries
per language (notice_texts.py) and take a `lang` argument.

Update the catalogue after changing texts (see README, "Languages"):
    pybabel extract -F babel.cfg -o locale/messages.pot .
    pybabel update -i locale/messages.pot -d locale -l fr --no-fuzzy-matching
"""
import dataclasses
import gettext as _stdlib_gettext
import re
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from babel.dates import format_date as _babel_date
from babel.numbers import format_decimal as _babel_decimal
from babel.messages.pofile import read_po

LANGUAGES = {"en": "English", "fr": "Français"}  # each name in its own language
DEFAULT = "en"
LOCALES = {"en": "en_CH", "fr": "fr_CH"}  # Swiss formats in both languages
LOCALE_DIR = Path(__file__).parent / "locale"
# Cantons where French is the language of most people: new organisations there write their
# documents in French by default (the organisation can change it).
FRENCH_CANTONS = {"VD", "GE", "NE", "JU", "FR", "VS"}

# Law abbreviations per language. Never "nLPD": the revised act is simply the LPD.
LAWS = {
    "FADP": {"en": "FADP", "fr": "LPD"},
    "OPDo": {"en": "OPDo", "fr": "OPDo"},
    "GDPR": {"en": "GDPR", "fr": "RGPD"},
    "LPrD": {"en": "LPrD", "fr": "LPrD"},
    "TCA": {"en": "TCA", "fr": "LTC"},
}
EU_LAWS = {"GDPR"}  # EU acts: "par." and "point a)" in French


def normalise(lang) -> str:
    """A supported language code; anything else becomes the default (English)."""
    code = str(lang or "").strip().lower().replace("_", "-").split("-")[0]
    return code if code in LANGUAGES else DEFAULT


def from_browser(locale_text) -> str:
    """Language for a browser locale such as "fr-CH"; English when unknown or not supported."""
    return normalise(locale_text)


def document_default(canton) -> str:
    """Default language of an organisation's documents, from its canton."""
    return "fr" if (canton or "").strip().upper() in FRENCH_CANTONS else DEFAULT


def N_(text: str) -> str:
    """Marks a text for translation where it is defined (labels in backend modules) without
    translating it there; the screen translates it with gettext() when it shows it."""
    return text


# --- Screen texts ------------------------------------------------------------------------------

class _Catalogue:
    """Translations of one language, read from its .po file."""

    def __init__(self, lang: str):
        self.messages, self.plurals = {}, {}
        self.plural_index = _stdlib_gettext.c2py("n != 1")
        path = LOCALE_DIR / lang / "LC_MESSAGES" / "messages.po"
        if lang == DEFAULT or not path.exists():
            return
        with path.open("rb") as handle:
            catalog = read_po(handle, locale=LOCALES[lang].split("_")[0])
        self.plural_index = _stdlib_gettext.c2py(catalog.plural_expr)
        for message in catalog:
            if not message.id or message.fuzzy:
                continue
            if isinstance(message.id, (list, tuple)):
                forms = list(message.string or ())
                if forms and all(forms):
                    self.plurals[tuple(message.id)] = forms
            elif message.string:
                key = (message.context, message.id) if message.context else message.id
                self.messages[key] = message.string


@lru_cache(maxsize=None)
def catalogue(lang: str) -> _Catalogue:
    """The translations of a language, read once per process."""
    return _Catalogue(normalise(lang))


class InContext(str):
    """An English text that has another meaning elsewhere ("Open" the status, not the button):
    it keeps its context, so the French translation for this meaning is found."""

    def __new__(cls, context: str, text: str):
        marked = super().__new__(cls, text)
        marked.context = context
        return marked

    def __reduce__(self):
        return (InContext, (self.context, str(self)))


def pgettext(context: str, text: str) -> str:
    """Marks a text that needs a context, like N_(); gettext() translates it later."""
    return InContext(context, text)


class LazyText(str):
    """A text with values, written in English by the rules, that can be shown in another
    language later: it keeps its template (marked N_) and its values. It is a normal str
    (the English text), so the rules and the tests use it as before."""

    def __new__(cls, template: str, values: dict):
        text = super().__new__(cls, template.format(**values))
        text.template, text.values = template, values
        return text

    def __reduce__(self):  # copies and pickles keep the template
        return (LazyText, (self.template, self.values))


class Joined(str):
    """Texts joined with a separator, each translatable later: Joined("; ", parts).
    lower=True writes each part in lower case (labels used inside a sentence)."""

    def __new__(cls, separator: str, parts: list, lower: bool = False):
        parts = list(parts)
        text = super().__new__(cls, separator.join(p.lower() if lower else p for p in parts))
        text.separator, text.parts, text.lower_parts = separator, parts, lower
        return text

    def __reduce__(self):
        return (Joined, (self.separator, self.parts, self.lower_parts))


def fmt(template: str, **values) -> "LazyText":
    """English text from a marked template and its values, translatable later:
    fmt(N_("{count} outside service(s)"), count=3)."""
    return LazyText(template, values)


def gettext(text: str, lang: str) -> str:
    """The text in the language, or the English text when there is no translation."""
    lang = normalise(lang)
    if lang == DEFAULT or not text or not isinstance(text, str):
        return text  # numbers, tables and other values pass through unchanged
    if isinstance(text, Joined):
        parts = (gettext(part, lang) for part in text.parts)
        return gettext(text.separator, lang).join(
            part.lower() if text.lower_parts else part for part in parts)
    if isinstance(text, LazyText):
        values = {key: translated(value, lang) for key, value in text.values.items()}
        return gettext(text.template, lang).format(**values)
    if isinstance(text, InContext):
        found = catalogue(lang).messages.get((text.context, str(text)))
        return punctuate(found, lang) if found else str(text)
    found = catalogue(lang).messages.get(text)
    return punctuate(found, lang) if found else text


def translated(value, lang: str):
    """A copy of catalogue data with every marked text in the language: texts, and the texts
    inside tuples, lists, dict values and dataclasses. Keys, codes, numbers and texts that are
    not in the catalogue (typed by users) stay as they are, so the copy can still be compared
    by key. English returns the value itself."""
    if normalise(lang) == DEFAULT:
        return value
    if isinstance(value, str):
        return gettext(value, lang)
    if isinstance(value, tuple):
        items = [translated(item, lang) for item in value]
        return type(value)(*items) if hasattr(value, "_fields") else tuple(items)
    if isinstance(value, list):
        return [translated(item, lang) for item in value]
    if isinstance(value, dict):
        return {key: translated(item, lang) for key, item in value.items()}
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        changes = {field.name: translated(getattr(value, field.name), lang)
                   for field in dataclasses.fields(value) if field.init}
        return dataclasses.replace(value, **changes)
    return value


def ngettext(singular: str, plural: str, count: int, lang: str) -> str:
    """Singular or plural form for `count`, e.g. "1 request" / "3 requests"."""
    lang = normalise(lang)
    if lang != DEFAULT:
        found = catalogue(lang)
        forms = found.plurals.get((singular, plural))
        if forms:
            index = min(found.plural_index(count), len(forms) - 1)
            return punctuate(forms[index], lang)
    return singular if count == 1 else plural


def has_translation(text: str, lang: str) -> bool:
    """True when the catalogue of the language holds a translation of the text."""
    lang = normalise(lang)
    return lang == DEFAULT or text in catalogue(lang).messages


# --- Legal references --------------------------------------------------------------------------

def legal_ref(law: str, art, para=None, let=None, lang: str = DEFAULT) -> str:
    """A legal reference written in full in the style of the language.

    English: "FADP art. 19 para. 1 let. a", "OPDo art. 15".
    French:  "art. 19, al. 1, let. a, LPD", "art. 15 OPDo", "art. 6, par. 1, point a), RGPD".
    """
    lang = normalise(lang)
    if law not in LAWS:
        raise ValueError(f"Unknown law: {law}")
    name = LAWS[law][lang]
    if lang == "fr":
        parts = [f"art. {art}"]
        if para is not None:
            parts.append(f"{'par.' if law in EU_LAWS else 'al.'} {para}")
        if let is not None:
            parts.append(f"point {let})" if law in EU_LAWS else f"let. {let}")
        return f"{parts[0]} {name}" if len(parts) == 1 else f"{', '.join(parts)}, {name}"
    text = f"{name} art. {art}"
    if para is not None:
        text += f" para. {para}"
    if let is not None:
        text += f" let. {let}"
    return text


# Reading references back from a text, to check that a translation kept every reference
# whole. English: "FADP art. 19 para. 1 let. a"; French: "art. 19, al. 1, let. a, LPD".
_ART = r"art\. (?P<art>\d+[a-z]?)"
_EN_ALIASES = {"LTC": "TCA"}  # English texts sometimes use the French abbreviation
_EN_REF = re.compile(r"(?:\b(?P<law>" + "|".join([*LAWS, *_EN_ALIASES]) + r") )?" + _ART
                     + r"(?: para\. (?P<para>\d+)(?:(?:,| and| to) (?:para\. )?\d+)*)?"
                     + r"(?:, second sentence)?(?: let\. (?P<let>[a-z])\b)?")
_FR_NAMES = {names["fr"]: law for law, names in LAWS.items()}
_FR_REF = re.compile(r"(?i:art)\. (?P<art>\d+[a-z]?)"
                     r"(?:,? (?:al|par)\. (?P<para>\d+)(?:(?:,| et| à) (?:(?:al|par)\. )?\d+(?!e))*)?"
                     r"(?:, 2e phrase)?"
                     r"(?:,? (?:let\. (?P<let>[a-z])\b(?: (?:et|à) [a-z]\b)*"
                     r"|points? (?P<point>[a-z])\)(?: (?:et|à) [a-z]\))*|point \d+))?"
                     r"(?:, ch\. \d+(?: (?:et|à) \d+)*)?"  # "let. c, ch. 3 et 4"
                     r"(?:(?:,? et|,? à| ou|,) (?:(?:al|par)\. \d+|\d+[a-z]?(?:, (?:al|par)\. \d+)?"
                     r"|[a-z]\b\)?))*"  # "art. 22 et 23 LPD", "let. b et c", "art. 3, 13 et 14"
                     r"(?:,? (?P<law>" + "|".join(_FR_NAMES) + r")\b)?")
# French references must use commas between the parts: "art. 26, al. 1, let. a, LPD".
FRENCH_STYLE_PROBLEM = re.compile(r"art\. \d+[a-z]? (?:al|par)\.|(?:al|par)\. \d+ (?:let|point)\b"
                                  r"|let\. [a-z] (?:" + "|".join(_FR_NAMES) + r")\b")


def find_refs(text: str, lang: str) -> list:
    """The legal references in a text as (law or None, article, paragraph, letter), in order.
    A reference without a law name ("art. 17") keeps None for the law."""
    found = []
    if normalise(lang) == "fr":
        for match in _FR_REF.finditer(text or ""):
            law = _FR_NAMES.get(match["law"]) if match["law"] else None
            found.append((law, match["art"], match["para"], match["let"] or match["point"]))
    else:
        for match in _EN_REF.finditer(text or ""):
            law = _EN_ALIASES.get(match["law"], match["law"])
            found.append((law, match["art"], match["para"], match["let"]))
    return found


# --- Dates and numbers -------------------------------------------------------------------------

def _as_date(value):
    if value in (None, ""):
        return None
    if isinstance(value, str):
        value = datetime.fromisoformat(value)
    return value


def format_date(value, lang: str = DEFAULT, long: bool = False) -> str:
    """17.12.2026 in both languages; long: "17 December 2026" / "17 décembre 2026".
    Accepts a date, a datetime or an ISO text; empty gives ""."""
    value = _as_date(value)
    if value is None:
        return ""
    day = value.date() if isinstance(value, datetime) else value
    if not long:
        return day.strftime("%d.%m.%Y")
    return _babel_date(day, "d MMMM y", locale=LOCALES[normalise(lang)])


def format_datetime(value, lang: str = DEFAULT) -> str:
    """17.12.2026 14:30 (24 hours) in both languages."""
    value = _as_date(value)
    if value is None:
        return ""
    if not isinstance(value, datetime):
        value = datetime.combine(value, datetime.min.time())
    return value.strftime("%d.%m.%Y %H:%M")


def format_number(value, lang: str = DEFAULT) -> str:
    """A number with the Swiss grouping of the language (CLDR en_CH / fr_CH)."""
    return _babel_decimal(value, locale=LOCALES[normalise(lang)])


# --- French typography -------------------------------------------------------------------------

NBSP = "\u00a0"


def punctuate(text: str, lang: str) -> str:
    """French: a non-breaking space before ":", ";", "?" and "!" where the text has a plain
    space, so the sign never starts a new line. Other languages: unchanged."""
    if normalise(lang) != "fr" or not text:
        return text
    for sign in (":", ";", "?", "!"):
        text = text.replace(f" {sign}", f"{NBSP}{sign}")
    return text


__all__ = ["LANGUAGES", "DEFAULT", "N_", "gettext", "ngettext", "legal_ref", "format_date",
           "format_datetime", "format_number", "punctuate", "normalise", "from_browser",
           "document_default", "has_translation", "find_refs"]
