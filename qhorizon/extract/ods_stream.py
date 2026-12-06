"""Read one sheet of a large .ods file without loading the whole document.

pandas' odf engine builds the full XML tree, which runs out of memory on the
CQC ratings file (28 MB zipped, ~340,000 rows). This streams content.xml.
"""
from __future__ import annotations

import zipfile
import xml.etree.ElementTree as ET

import pandas as pd

T = "{urn:oasis:names:tc:opendocument:xmlns:table:1.0}"
TXT = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"
OFF = "{urn:oasis:names:tc:opendocument:xmlns:office:1.0}"


def _cell_value(c):
    for attr in ("value", "date-value", "boolean-value"):
        v = c.get(OFF + attr)
        if v is not None:
            return v
    return "\n".join("".join(p.itertext()) for p in c.iter(TXT + "p")) or None


def read_sheet(path, sheet: str, header_row: int = 0) -> pd.DataFrame:
    rows, inside = [], False
    with zipfile.ZipFile(path) as z, z.open("content.xml") as f:
        for ev, el in ET.iterparse(f, events=("start", "end")):
            if el.tag == T + "table":
                if ev == "start":
                    inside = el.get(T + "name") == sheet
                elif inside:
                    break
                else:
                    el.clear()
                continue
            if ev != "end" or el.tag != T + "table-row":
                continue
            if inside:
                vals = []
                for c in el:
                    if c.tag in (T + "table-cell", T + "covered-table-cell"):
                        rep = min(int(c.get(T + "number-columns-repeated", 1)), 200)
                        vals.extend([_cell_value(c)] * rep)
                while vals and vals[-1] is None:
                    vals.pop()
                if vals:
                    rows.append(vals)
            el.clear()
    head = [str(h).strip() for h in rows[header_row]]
    body = [r[:len(head)] + [None] * (len(head) - len(r)) for r in rows[header_row + 1:]]
    return pd.DataFrame(body, columns=head)
