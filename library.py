"""Castrum DPO, document library: the rules (no Streamlit, no database).

The library keeps an organisation's internal data protection documents (policies,
procedures, signed processing agreements, evidence), says which ones this organisation needs,
and when each must be reviewed. External texts (privacy and cookie notices) stay in Privacy
notices; the library only lists what the other modules produce.

Inputs are plain dicts:
- context: {"org", "processors", "large_scale", "profiling"} (large_scale and profiling as in
  security.py: "yes", "no" or "unsure", from the register check or the setup wizard)
- documents: rows of library_documents with "current" (approved version or None) and "draft"
  (version waiting for approval or None), see storage.list_library_documents
- sessions: rows of training_sessions

Legal basis (read on Fedlex, FADP state 7 July 2025 and OPDo state 1 December 2025, and on
EUR-Lex, 17 December 2026):
- OPDo art. 5 para. 1 let. a and b: a private controller or processor issues a processing
  regulation if it processes a large volume of sensitive data or carries out high-risk
  profiling; para. 2: its content; para. 3: updated regularly, given to the DPO.
- FADP art. 9 para. 1: processing may be assigned to a processor by contract or by law.
- GDPR art. 24 para. 2: where proportionate, the controller implements data protection
  policies; art. 28 para. 3 and para. 9: processor contract, in writing (electronic form too);
  art. 39 para. 1 let. b: awareness-raising and training of staff.
- GDPR art. 32 para. 4: people acting under the controller's authority process only on its
  instructions (confidentiality undertaking).
- FADP art. 8 para. 1 (security policy), FADP art. 24 and OPDo art. 15 para. 4 (breach
  procedure, documentation kept two years), FADP art. 25 (right of access).
"""
import io
import re
import zipfile
from dataclasses import dataclass
from datetime import date, timedelta

import i18n
import registre_check as rc
from i18n import N_, pgettext

RULE_VERSION = "2026-12-17"
YES, NO, UNSURE = rc.YES, rc.NO, rc.UNSURE

# How much this organisation needs a type of document
REQUIRED, TO_CHECK, RECOMMENDED, OPTIONAL, NOT_NEEDED = (
    "required", "to_check", "recommended", "optional", "not_needed")
NEED_LABELS = {REQUIRED: N_("Required"), TO_CHECK: N_("Maybe required: ask your DPO"),
               RECOMMENDED: N_("Recommended"), OPTIONAL: N_("Optional"),
               NOT_NEEDED: N_("Not needed")}
COUNTED = (REQUIRED, TO_CHECK, RECOMMENDED)  # what the cards, the score and the dashboard count

# Where a document stands
MISSING, DRAFT, APPROVED, REVIEW_DUE, OVERDUE, NONE = (
    "missing", "draft", "approved", "review_due", "overdue", "none")
STATUS_LABELS = {MISSING: N_("Missing"), DRAFT: pgettext("library", "Draft"),
                 APPROVED: pgettext("library", "Approved"), REVIEW_DUE: N_("Review due"),
                 OVERDUE: N_("Review overdue"), NONE: N_("Not needed")}
STATUS_ORDER = {MISSING: 0, OVERDUE: 1, REVIEW_DUE: 2, DRAFT: 3, APPROVED: 4, NONE: 5}
NEED_ORDER = {REQUIRED: 0, TO_CHECK: 1, RECOMMENDED: 2, OPTIONAL: 3, NOT_NEEDED: 4}
IN_ORDER = (APPROVED, REVIEW_DUE)  # an approved document whose review date has not passed
SOON_DAYS = 30  # "review due" this many days before the review date

REVIEW_CHOICES = (0, 6, 12, 24, 36)  # months; 0 = no review date
AUDIENCES = {"staff": N_("Staff"), "volunteers": N_("Volunteers"), "board": N_("Board"),
             "mixed": N_("Several groups")}

MAX_TITLE = 120
MAX_NOTE = 1000
MAX_FILENAME = 120
MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_PARTICIPANTS = 100000
CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


@dataclass(frozen=True)
class DocType:
    key: str
    label: str
    help: str
    ref: str               # legal reference shown under the title ("" for none)
    review_months: int     # default review cycle (0: no review date)
    template: bool = False  # a pre-filled Word draft exists
    measure: str = ""      # Security measure it is evidence for
    per_processor: bool = False


TYPES = (
    DocType("processing_regulation", N_("Processing regulation"),
            N_("Describes the internal organisation, how data is processed and checked, and "
               "the security measures, for sensitive data on a large scale or high-risk "
               "profiling."),
            N_("OPDo art. 5 para. 1 to 3"), 12, template=True, measure="G4"),
    DocType("dp_policy", N_("Internal data protection policy"),
            N_("The organisation's rules for handling personal data, known to staff and "
               "volunteers."),
            N_("GDPR art. 24 para. 2"), 12, template=True),
    DocType("dpa", N_("Data processing agreement"),
            N_("The contract with a service provider that handles personal data for you."),
            N_("FADP art. 9 para. 1; GDPR art. 28 para. 3"), 24, per_processor=True),
    DocType("security_policy", N_("Information security policy"),
            N_("The security rules people must follow (passwords, devices, sharing)."),
            N_("FADP art. 8 para. 1"), 12, measure="G3"),
    DocType("breach_procedure", N_("Breach procedure"),
            N_("Who does what when data is lost, stolen or sent to the wrong person."),
            N_("FADP art. 24; OPDo art. 15 para. 4"), 12, template=True, measure="F3"),
    DocType("access_procedure", N_("Access request procedure"),
            N_("How a request from a person who wants to see their data is handled."),
            N_("FADP art. 25"), 24),
    DocType("confidentiality", N_("Confidentiality undertaking (model)"),
            N_("The text staff and volunteers sign before they see personal data."),
            N_("GDPR art. 32 para. 4"), 24, template=True, measure="G1"),
    DocType("training", N_("Training record"),
            N_("Short data protection training once a year, with the attendance sheet."),
            N_("GDPR art. 39 para. 1 let. b"), 12, measure="G2"),
    DocType("other", N_("Other evidence"),
            N_("Any other proof: board decision, letter from the FDPIC, audit report."),
            "", 0),
)
BY_KEY = {t.key: t for t in TYPES}
UPLOAD_TYPES = tuple(t.key for t in TYPES)
TEMPLATE_TYPES = tuple(t.key for t in TYPES if t.template)

# Allowed files: extension -> stored type. Checked by content, not by the name alone.
FILE_TYPES = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "odt": "application/vnd.oasis.opendocument.text",
    "ods": "application/vnd.oasis.opendocument.spreadsheet",
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
}


# --- Checks on what a person enters ---------------------------------------------------------------

def _text(value, limit: int) -> str:
    value = (value or "").strip()
    if len(value) > limit:
        raise ValueError(N_("The text is too long"))
    if CONTROL_CHARS.search(value):
        raise ValueError(N_("The text contains control characters"))
    return value


def check_title(title: str) -> str:
    title = _text(title, MAX_TITLE)
    if not title:
        raise ValueError(N_("Give the document a title"))
    return title


def check_note(note: str) -> str:
    return _text(note, MAX_NOTE)


def check_type(doc_type: str) -> DocType:
    if doc_type not in BY_KEY:
        raise ValueError(N_("Unknown type of document"))
    return BY_KEY[doc_type]


def check_review_months(months) -> int:
    try:
        months = int(months)
    except (TypeError, ValueError):
        raise ValueError(N_("Choose a review cycle")) from None
    if months not in REVIEW_CHOICES:
        raise ValueError(N_("Choose a review cycle"))
    return months


def clean_filename(name: str) -> str:
    """The file name without folders or control characters, at most MAX_FILENAME long."""
    name = re.split(r"[\\/]", name or "")[-1]
    name = CONTROL_CHARS.sub("", name).strip().lstrip(".")
    if not name:
        raise ValueError(N_("The file has no name"))
    if len(name) > MAX_FILENAME:
        stem, dot, ext = name.rpartition(".")
        name = (stem[:MAX_FILENAME - len(ext) - 1] + dot + ext) if dot else name[:MAX_FILENAME]
    return name


def _zip_names(data: bytes) -> list:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            return archive.namelist()
    except zipfile.BadZipFile:
        return []


def _odf_mimetype(data: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            return archive.read("mimetype").decode("ascii", "replace").strip()
    except (zipfile.BadZipFile, KeyError):
        return ""


def check_file(filename: str, data: bytes) -> tuple:
    """(clean file name, stored type) of an upload, or ValueError.

    Only PDF, Word, Excel, OpenDocument and images, at most 10 MB. The content must match the
    extension (a renamed program is refused) and Office files with macros are refused."""
    name = clean_filename(filename)
    if not data:
        raise ValueError(N_("The file is empty"))
    if len(data) > MAX_FILE_BYTES:
        raise ValueError(N_("The file is larger than 10 MB"))
    ext = name.rpartition(".")[2].lower() if "." in name else ""
    if ext not in FILE_TYPES:
        raise ValueError(N_("Only PDF, Word, Excel, OpenDocument, PNG and JPG files can be "
                            "stored"))
    mime = FILE_TYPES[ext]
    if ext == "pdf":
        ok = data[:1024].lstrip().startswith(b"%PDF-")
    elif ext == "png":
        ok = data.startswith(b"\x89PNG\r\n\x1a\n")
    elif ext in ("jpg", "jpeg"):
        ok = data.startswith(b"\xff\xd8\xff")
    elif ext in ("docx", "xlsx"):
        names = _zip_names(data)
        if any(n.lower().endswith("vbaproject.bin") for n in names):
            raise ValueError(N_("Files with macros cannot be stored"))
        ok = "[Content_Types].xml" in names
    else:  # odt, ods
        names = _zip_names(data)
        if any(n.lower().startswith("basic/") for n in names):
            raise ValueError(N_("Files with macros cannot be stored"))
        ok = _odf_mimetype(data) == mime
    if not ok:
        raise ValueError(N_("The content of the file does not match its extension"))
    return name, mime


def check_session(day, topic: str, audience: str, participants, note: str = "") -> tuple:
    """(day, topic, audience, participants, note) of a training session, or ValueError."""
    if not isinstance(day, date):
        try:
            day = date.fromisoformat(str(day))
        except ValueError:
            raise ValueError(N_("Enter the date of the session")) from None
    topic = _text(topic, MAX_TITLE)
    if not topic:
        raise ValueError(N_("Enter the topic of the session"))
    if audience not in AUDIENCES:
        raise ValueError(N_("Choose who took part"))
    try:
        participants = int(participants)
    except (TypeError, ValueError):
        raise ValueError(N_("Enter the number of people")) from None
    if not 1 <= participants <= MAX_PARTICIPANTS:
        raise ValueError(N_("Enter the number of people"))
    return day, topic, audience, participants, check_note(note)


# --- Dates ----------------------------------------------------------------------------------------

def add_months(day: date, months: int) -> date:
    """The same day `months` later (the last day of the month when it does not exist)."""
    month = day.month - 1 + months
    year, month = day.year + month // 12, month % 12 + 1
    for last in (31, 30, 29, 28):
        try:
            return date(year, month, min(day.day, last))
        except ValueError:
            continue
    raise ValueError("invalid date")


def next_review(approved_on: date, months: int):
    """Next review date, or None when the document has no review cycle."""
    return add_months(approved_on, months) if months else None


def _as_date(value):
    if value in (None, ""):
        return None
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def review_status(next_date, today: date) -> str:
    """APPROVED, REVIEW_DUE (within 30 days) or OVERDUE for an approved document."""
    next_date = _as_date(next_date)
    if next_date is None:
        return APPROVED
    if today > next_date:
        return OVERDUE
    if today >= next_date - timedelta(days=SOON_DAYS):
        return REVIEW_DUE
    return APPROVED


def document_status(document: dict, today: date) -> str:
    """Where one stored document stands."""
    if document.get("current"):
        return review_status(document.get("next_review"), today)
    return DRAFT if document.get("draft") else MISSING


def training_status(sessions: list, today: date) -> tuple:
    """(status, last session date) of the yearly training: missing without a session in the
    last 12 months, review due in the last 30 days before the year is over."""
    days = [_as_date(s["day"]) for s in sessions or []]
    days = [d for d in days if d and d <= today]
    if not days:
        return MISSING, None
    last = max(days)
    return review_status(add_months(last, 12), today), last


# --- What this organisation needs ----------------------------------------------------------------

def _regulation_need(context: dict) -> str:
    """OPDo art. 5 para. 1 let. a and b: large volume of sensitive data or high-risk profiling.
    Same trigger as the RoPA exemption check and Security measure G4."""
    answers = (context.get("large_scale") or UNSURE, context.get("profiling") or NO)
    if YES in answers:
        return REQUIRED
    return TO_CHECK if UNSURE in answers else NOT_NEEDED


def need_for(doc_type: str, context: dict) -> str:
    """How much this organisation needs a type of document (rules only, no AI)."""
    if doc_type == "processing_regulation":
        return _regulation_need(context)
    if doc_type == "dp_policy":
        gdpr = (dict(context.get("org") or {}).get("gdpr_applies") or UNSURE) == YES
        return REQUIRED if gdpr else RECOMMENDED
    if doc_type == "dpa":
        return REQUIRED
    if doc_type == "other":
        return OPTIONAL
    return RECOMMENDED


def need_reason(doc_type: str, context: dict) -> str:
    """One line on why, for the "Why?" text of a row (English msgid, translated by the
    screen)."""
    need = need_for(doc_type, context)
    if doc_type == "processing_regulation":
        return {REQUIRED: N_("You process sensitive data on a large scale or carry out "
                             "high-risk profiling."),
                TO_CHECK: N_("It is not yet clear whether you process sensitive data on a "
                             "large scale: answer the register check in the RoPA."),
                NOT_NEEDED: N_("You do not process sensitive data on a large scale and do no "
                               "high-risk profiling.")}[need]
    if doc_type == "dp_policy":
        return (N_("The GDPR applies to you.") if need == REQUIRED
                else N_("Good practice: it shows staff and volunteers the rules."))
    if doc_type == "dpa":
        return N_("This service provider handles personal data for you.")
    if doc_type == "other":
        return N_("Kept as evidence.")
    measure = BY_KEY[doc_type].measure
    if measure:
        return N_("Good practice and evidence for a Security measure.")
    return N_("Good practice.")


@dataclass
class Row:
    """One line of the "What you need" table."""
    doc_type: str
    title: str                  # English msgid for expected rows, the person's title otherwise
    need: str
    status: str
    ref: str = ""
    document: dict = None       # the stored document, None for a missing one
    processor: dict = None      # for a data processing agreement
    last_training: date = None  # for the training row
    has_draft: bool = False     # a new version waits for approval

    @property
    def key(self) -> str:
        if self.document:
            return f"doc-{self.document['id']}"
        if self.processor:
            return f"dpa-{self.processor['id']}"
        return f"type-{self.doc_type}"

    @property
    def in_order(self) -> bool:
        return self.status in IN_ORDER

    @property
    def label(self) -> str:
        """Title for other pages: the person's title, or the type (and the provider)."""
        if self.document:
            return self.document["title"]
        if self.processor:
            return i18n.fmt(N_("{label}: {name}"), label=self.title, name=self.processor["name"])
        return self.title


def _row(document: dict, need: str, today: date, processor: dict = None) -> Row:
    kind = BY_KEY.get(document["doc_type"]) or BY_KEY["other"]
    return Row(document["doc_type"], document["title"], need, document_status(document, today),
               kind.ref, document=document, processor=processor,
               has_draft=bool(document.get("current") and document.get("draft")))


def rows(context: dict, documents: list, sessions: list, today: date) -> list:
    """The table of what the organisation needs and has: open items first, then the rest.
    Archived documents are left out (they have their own list)."""
    active = [d for d in documents if not d.get("archived_at")]
    used, result = set(), []
    processors = {p["id"]: p for p in context.get("processors", [])}
    for kind in TYPES:
        need = need_for(kind.key, context)
        if kind.key == "training":
            status, last = training_status(sessions, today)
            result.append(Row(kind.key, kind.label, need, status, kind.ref, last_training=last))
            continue
        if kind.per_processor:
            for processor in processors.values():
                own = [d for d in active if d["doc_type"] == kind.key
                       and d.get("processor_id") == processor["id"]]
                used.update(d["id"] for d in own)
                result.extend(_row(d, need, today, processor) for d in own)
                if not own:
                    result.append(Row(kind.key, kind.label, need, MISSING, kind.ref,
                                      processor=processor))
            continue
        own = [d for d in active if d["doc_type"] == kind.key]
        used.update(d["id"] for d in own)
        result.extend(_row(d, need, today) for d in own)
        if not own and kind.key != "other":
            status = NONE if need == NOT_NEEDED else MISSING
            result.append(Row(kind.key, kind.label, need, status, kind.ref))
    for document in active:  # e.g. an agreement whose processor was removed
        if document["id"] not in used:
            result.append(_row(document, OPTIONAL, today,
                               processors.get(document.get("processor_id"))))
    return sort_rows(result)


def sort_rows(row_list: list) -> list:
    """Open items first (missing, overdue, due, draft), then approved, then not needed; within a
    status the more needed first."""
    return sorted(row_list, key=lambda r: (STATUS_ORDER[r.status], NEED_ORDER[r.need]))


def counts(row_list: list) -> dict:
    """Numbers of the four cards at the top of the page."""
    return {
        "approved": sum(1 for r in row_list if r.document and r.document.get("current")),
        "missing": sum(1 for r in row_list if r.status == MISSING and r.need in COUNTED),
        "review": sum(1 for r in row_list if r.status in (REVIEW_DUE, OVERDUE)
                      and r.need != NOT_NEEDED),
        "drafts": sum(1 for r in row_list if r.document and r.document.get("draft")),
    }


def score(row_list: list) -> tuple:
    """(needed items in order, needed items) for the dashboard: Required, To check and
    Recommended rows, one per expected item (several documents of one type count once)."""
    best = {}
    for r in row_list:
        if r.need not in COUNTED:
            continue
        slot = (r.doc_type, (r.processor or {}).get("id"))
        best[slot] = best.get(slot, False) or r.in_order
    return sum(best.values()), len(best)


def urgent(row_list: list) -> list:
    """Rows for the dashboard's urgent list: reviews overdue (a date has passed). Missing
    documents are not deadlines: the Document library card on the dashboard counts them."""
    return [r for r in row_list if r.status == OVERDUE and r.need != NOT_NEEDED]


def due_soon(row_list: list) -> list:
    """Rows whose review is due or overdue (for the internal digest mail)."""
    return [r for r in row_list if r.status in (REVIEW_DUE, OVERDUE) and r.need != NOT_NEEDED]


def evidence_for(measure: str, row_list: list) -> list:
    """Approved documents (or the training row) that are evidence for a Security measure."""
    types = {t.key for t in TYPES if t.measure == measure}
    return [r for r in row_list if r.doc_type in types and r.in_order]


def dashboard_status(row_list: list) -> tuple:
    """(status, detail) for the dashboard: "todo", "check" or "done"."""
    done, total = score(row_list)
    missing = sum(1 for r in row_list if r.status == MISSING and r.need == REQUIRED)
    overdue = sum(1 for r in row_list if r.status == OVERDUE and r.need != NOT_NEEDED)
    if missing or overdue:
        return "todo", i18n.fmt(N_("{done} of {total} needed documents in order; {missing} "
                                   "required missing, {overdue} review(s) overdue."),
                                done=done, total=total, missing=missing, overdue=overdue)
    if done < total:
        return "check", i18n.fmt(N_("{done} of {total} needed documents in order."),
                                 done=done, total=total)
    return "done", i18n.fmt(N_("All {total} needed documents in order."), total=total)


def suggest_signed(processor: dict, document) -> bool:
    """True when an approved agreement is in the library but Processors and transfers does not
    say "Signed" yet: the page suggests the change, a person confirms it."""
    return bool(document and document.get("current")
                and processor.get("contract_status") != "signed")
