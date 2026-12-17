"""Collect one customer's records and build the access report (synthetic data only)."""
import csv
from i18n import N_
from datetime import date
from pathlib import Path

from fpdf import FPDF

import storage

DATA = Path(__file__).parent / "data"
SOURCES = {"crm": "Fichier client", "billing": "Facturation", "support": "Support"}
CONTROLLER = "Entreprise Fictive SA, Rue de l'Exemple 10, 1000 Lausanne, privacy@example.com"


def _read(name: str, folder: Path) -> list:
    with open(folder / f"{name}.csv", newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def internal_notes(customer_id: str, folder: Path = DATA) -> list:
    """Internal notes about this customer, shown to the DPO to review: (source, id, text)."""
    notes = []
    for source in SOURCES:
        for row in _read(source, folder):
            if row["customer_id"] != customer_id:
                continue
            for key, value in row.items():
                if key.startswith("internal_") and value:
                    reference = next((v for k, v in row.items() if k in ("ticket", "invoice")),
                                     row["customer_id"])
                    notes.append((SOURCES[source], reference, value))
    return notes


def collect(customer_id: str, folder: Path = DATA, include_internal: bool = False):
    """Return (records per source, number of internal notes held back for human review).

    Only rows of this customer are returned. Columns starting with 'internal_' may name
    other people, so they are never put in the report automatically.
    """
    records, held_back = {}, 0
    for source in SOURCES:
        rows = [r for r in _read(source, folder) if r["customer_id"] == customer_id]
        held_back += sum(1 for r in rows for k, v in r.items() if k.startswith("internal_") and v)
        records[source] = [
            {k: v for k, v in r.items() if include_internal or not k.startswith("internal_")}
            for r in rows
        ]
    return records, held_back


def _latin(text) -> str:
    return str(text).encode("latin-1", "replace").decode("latin-1")  # limit of built-in fonts


class _Report(FPDF):
    draft = True

    def header(self):
        if self.draft:
            self.set_font("Helvetica", "B", 11)
            self.set_text_color(190, 0, 0)
            self.cell(0, 6, "PROJET - NON APPROUVE - NE PAS ENVOYER", align="C",
                      new_x="LMARGIN", new_y="NEXT")
            self.set_text_color(0, 0, 0)

    def footer(self):
        self.set_y(-12)
        self.set_font("Helvetica", "", 8)
        self.cell(0, 5, f"Prototype, données fictives - page {self.page_no()}/{{nb}}", align="C")

    def line_of(self, text, style="", size=10):
        self.set_font("Helvetica", style, size)
        self.multi_cell(0, 5.5, _latin(text), new_x="LMARGIN", new_y="NEXT")


def register(folder: Path = DATA) -> dict:
    """The register of processing activities: one entry per source system.
    Who (processor), what (source), why (purpose), where (location), until when (retention),
    how (security measures)."""
    return {row["source"]: row for row in _read("processing", folder)}


def lexicon(folder: Path = DATA) -> dict:
    return {row["term"]: row["meaning"] for row in _read("lexicon", folder)}


def unexplained_fields(records: dict, folder: Path = DATA) -> list:
    """Column names in the collected records that the lexicon does not explain."""
    known = lexicon(folder)
    return sorted({key for rows in records.values() for row in rows for key in row} - set(known))


def lexicon_entries(records: dict, folder: Path = DATA) -> list:
    """Only the terms that actually appear in this person's records (as column or value)."""
    known = lexicon(folder)
    seen = {key for rows in records.values() for row in rows for key in row}
    seen |= {value for rows in records.values() for row in rows for value in row.values()}
    return [(term, meaning) for term, meaning in known.items() if term in seen]


def _ground_fr(case) -> str:
    return next((g[2] for g in storage.GROUNDS if g[0] == case.get("decision_ground")), "")


def _header(pdf, case, title):
    pdf.line_of(title, "B", 16)
    pdf.line_of(f"Dossier {case['id']} - {case['requester']} - demande reçue le "
                f"{case['received']} - établi le {date.today()}")
    pdf.line_of(f"Cadre : { {'both': 'LPD et RGPD', 'nLPD': 'LPD'}.get(case['law'], case['law'])}")
    pdf.line_of(f"Responsable du traitement : {dict(case).get('controller') or CONTROLLER}")


def build_pdf(case, customer_id, approved: bool, folder: Path = DATA) -> bytes:
    case = dict(case)
    decision = case.get("decision") or "full"
    pdf = _Report()
    pdf.draft = not approved
    if decision in ("refused", "deferred"):
        pdf.add_page()
        _header(pdf, case, "Réponse à votre demande d'accès")
        pdf.ln(3)
        if decision == "refused":
            pdf.line_of("Nous ne pouvons pas donner suite à votre demande, car "
                        f"{_ground_fr(case)}.")
        else:
            pdf.line_of("Nous reportons la communication des renseignements, car "
                        f"{_ground_fr(case)}.")
        pdf.line_of(f"Motif : {case.get('decision_note') or ''}")
        pdf.ln(2)
        pdf.line_of("Vous pouvez saisir le tribunal compétent ou dénoncer la situation au "
                    "Préposé fédéral à la protection des données et à la transparence (PFPDT).")
        return bytes(pdf.output())
    full = decision == "full"
    records, held_back = collect(customer_id, folder,
                                 include_internal=full and bool(case.get("include_internal")))
    if full and held_back and not case.get("include_internal"):
        raise ValueError(N_("Internal notes exist: review them or choose a partial answer"))
    info = register(folder)
    pdf.add_page()
    _header(pdf, case, "Réponse à votre demande d'accès")
    for source, title in SOURCES.items():
        pdf.ln(3)
        pdf.line_of(title, "B", 12)
        meta = info[source]
        text = (f"Finalité : {meta['purpose']}\nConservation : {meta['retention']}\n"
                f"Origine : {meta['origin']}\nLieu d'hébergement : {meta['location']}\n"
                f"Sous-traitant : {meta['processor']}\nDestinataires : {meta['recipients']}")
        if meta["abroad_safeguard"]:  # security measures stay internal, never in the report
            text += f"\nCommunication à l'étranger, garanties : {meta['abroad_safeguard']}"
        pdf.line_of(text)
        if not records[source]:
            pdf.line_of("Aucune donnée vous concernant dans cette source.", "I")
        for row in records[source]:
            pdf.ln(1)
            pdf.line_of("\n".join(f"- {key}: {value}" for key, value in row.items()))
    entries = lexicon_entries(records, folder)
    if entries:
        pdf.ln(3)
        pdf.line_of("Lexique des termes et codes utilisés", "B", 12)
        pdf.line_of("\n".join(f"- {term} : {meaning}" for term, meaning in entries))
    pdf.ln(3)
    pdf.line_of("Informations complémentaires", "B", 12)
    pdf.line_of("Décision individuelle automatisée : aucune.")
    if case["law"] in ("GDPR", "both"):
        pdf.line_of("Vous pouvez demander la rectification ou l'effacement de vos données, la "
                    "limitation du traitement ou vous y opposer, dans les conditions légales, et "
                    "introduire une réclamation auprès d'une autorité de contrôle (RGPD).")
    if decision == "partial":
        pdf.ln(2)
        pdf.line_of("Communication partielle", "B", 12)
        pdf.line_of(f"Certaines informations n'ont pas été communiquées, car {_ground_fr(case)}."
                    f"\nMotif : {case.get('decision_note') or ''}")
    return bytes(pdf.output())
