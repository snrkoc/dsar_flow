"""Swiss postcodes, localities and cantons for address fields (offline, no call at run time).

Data: official directory of towns and cities with postcodes (Amtliches Ortschaftenverzeichnis),
Federal Office of Topography swisstopo, free geodata (OGD), source reference mandatory.
data/swiss_localities.csv is made by tools/update_localities.py; swisstopo updates it monthly.
Without the file the app falls back to free text with validation.
"""
import csv
import re
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).parent / "data" / "swiss_localities.csv"
SOURCE = "© swisstopo, Amtliches Ortschaftenverzeichnis"
CANTONS = ("AG", "AI", "AR", "BE", "BL", "BS", "FR", "GE", "GL", "GR", "JU", "LU", "NE", "NW",
           "OW", "SG", "SH", "SO", "SZ", "TG", "TI", "UR", "VD", "VS", "ZG", "ZH")
POSTCODE = re.compile(r"^[1-9]\d{3}$")


@lru_cache(maxsize=4)
def load(path: Path = DATA) -> tuple:
    """(postcode, locality, canton) rows, sorted; empty when the file is missing."""
    if not Path(path).exists():
        return ()
    with open(path, newline="", encoding="utf-8") as file:
        rows = {(r["postcode"], r["locality"], r["canton"]) for r in csv.DictReader(file)}
    return tuple(sorted(rows))


def label(row) -> str:
    postcode, locality, canton = row
    return f"{postcode} {locality} ({canton})"


def find(postcode: str, locality: str, path: Path = DATA):
    """The matching row, or None."""
    for row in load(path):
        if row[0] == postcode and row[1] == locality:
            return row
    return None


def check(postcode: str, town: str, canton: str, path: Path = DATA) -> list:
    """Problems with a Swiss postcode / town / canton triple (empty list = fine).

    Format checks always run; the combination is checked only when the directory file exists.
    Empty fields are allowed (the address is optional).
    """
    problems = []
    if postcode and not POSTCODE.match(postcode):
        problems.append("A Swiss postcode has 4 digits")
    if canton and canton not in CANTONS:
        problems.append("Unknown canton code")
    if postcode and town and not problems and load(path):
        row = find(postcode, town, path)
        if row is None:
            problems.append(f"{postcode} {town} is not in the official directory")
        elif canton and row[2] != canton:
            problems.append(f"{postcode} {town} is in canton {row[2]}, not {canton}")
    return problems
