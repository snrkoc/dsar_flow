"""Download the swisstopo directory of localities and write data/swiss_localities.csv.

Run by hand (about 190 KB download): python tools/update_localities.py
Source: Federal Office of Topography swisstopo, Amtliches Ortschaftenverzeichnis, free geodata
(OGD, commercial use allowed, source reference mandatory). Updated on the 1st of each month.
"""
import csv
import io
import sys
import urllib.request
import zipfile
from pathlib import Path

URL = ("https://data.geo.admin.ch/ch.swisstopo-vd.ortschaftenverzeichnis_plz/"
       "ortschaftenverzeichnis_plz/ortschaftenverzeichnis_plz_4326.csv.zip")
TARGET = Path(__file__).resolve().parent.parent / "data" / "swiss_localities.csv"
sys.path.insert(0, str(TARGET.parent.parent))
from localities import CANTONS, POSTCODE  # noqa: E402


def convert(raw_csv: str) -> list:
    """Keep postcode, locality and canton from the swisstopo CSV (semicolon separated)."""
    reader = csv.DictReader(io.StringIO(raw_csv), delimiter=";")
    columns = {name.lower(): name for name in reader.fieldnames}
    postcode_col = next(columns[c] for c in columns if c in ("plz", "plz4", "postleitzahl"))
    locality_col = next(columns[c] for c in columns if c in ("ortschaftsname", "ortschaft"))
    canton_col = next(columns[c] for c in columns if c in ("kantonskürzel", "kanton"))
    rows = set()
    for record in reader:
        postcode = record[postcode_col].strip()
        canton = record[canton_col].strip()
        if POSTCODE.match(postcode) and canton in CANTONS:  # skips Liechtenstein (FL)
            rows.add((postcode, record[locality_col].strip(), canton))
    if len(rows) < 3000:
        raise ValueError(f"Only {len(rows)} rows read: the file format may have changed")
    return sorted(rows)


def main() -> None:
    with urllib.request.urlopen(URL, timeout=60) as response:
        archive = zipfile.ZipFile(io.BytesIO(response.read()))
    name = next(n for n in archive.namelist() if n.lower().endswith(".csv"))
    rows = convert(archive.read(name).decode("utf-8-sig"))
    with open(TARGET, "w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["postcode", "locality", "canton"])
        writer.writerows(rows)
    print(f"{len(rows)} localities written to {TARGET}")


if __name__ == "__main__":
    main()
