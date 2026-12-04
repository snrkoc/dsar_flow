"""Collect one customer's records and build the access report (synthetic data only)."""
import csv
from datetime import date
from pathlib import Path

from fpdf import FPDF

DATA = Path(__file__).parent / "data"
SOURCES = {"crm": "Fichier client", "billing": "Facturation", "support": "Support"}
CONTROLLER = "Entreprise Fictive SA, Rue de l'Exemple 10, 1000 Lausanne, privacy@example.com"


def _read(name: str, folder: Path) -> list:
    with open(folder / f"{name}.csv", newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def collect(customer_id: str, folder: Path = DATA):
    """Return (records per source, number of internal notes held back for human review).

    Only rows of this customer are returned. Columns starting with 'internal_' may name
    other people, so they are never put in the report automatically.
    """
    records, held_back = {}, 0
    for source in SOURCES:
        rows = [r for r in _read(source, folder) if r["customer_id"] == customer_id]
        held_back += sum(1 for r in rows for k, v in r.items() if k.startswith("internal_") and v)
        records[source] = [
            {k: v for k, v in r.items() if not k.startswith("internal_")} for r in rows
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


def build_pdf(case: dict, customer_id: str, approved: bool, folder: Path = DATA) -> bytes:
    records, held_back = collect(customer_id, folder)
    info = {row["source"]: row for row in _read("processing", folder)}
    pdf = _Report()
    pdf.draft = not approved
    pdf.add_page()
    pdf.line_of("Réponse à votre demande d'accès", "B", 16)
    pdf.line_of(f"Dossier {case['id']} - {case['requester']} - demande reçue le "
                f"{case['received']} - établi le {date.today()}")
    pdf.line_of(f"Cadre : {'nLPD et RGPD' if case['law'] == 'both' else case['law']}")
    pdf.line_of(f"Responsable du traitement : {CONTROLLER}")
    for source, title in SOURCES.items():
        pdf.ln(3)
        pdf.line_of(title, "B", 12)
        meta = info[source]
        pdf.line_of(f"Finalité : {meta['purpose']}\nConservation : {meta['retention']}\n"
                    f"Origine : {meta['origin']}\nDestinataires : {meta['recipients']}")
        if not records[source]:
            pdf.line_of("Aucune donnée vous concernant dans cette source.", "I")
        for row in records[source]:
            pdf.ln(1)
            pdf.line_of("\n".join(f"- {key}: {value}" for key, value in row.items()))
    pdf.ln(3)
    pdf.line_of("Informations complémentaires", "B", 12)
    pdf.line_of("Décision individuelle automatisée : aucune.")
    if case["law"] in ("GDPR", "both"):
        pdf.line_of("Vous pouvez demander la rectification ou l'effacement de vos données, la "
                    "limitation du traitement ou vous y opposer, dans les conditions légales, et "
                    "introduire une réclamation auprès d'une autorité de contrôle (RGPD).")
    if held_back:
        pdf.line_of("Des notes internes mentionnant des tiers n'ont pas été communiquées afin de "
                    "protéger leurs intérêts (art. 26 al. 1 let. b nLPD ; art. 15 par. 4 RGPD).")
    return bytes(pdf.output())
