"""
Extract first-year admissions figures (CDS Section C1) from Vanderbilt's
Common Data Set files into one tidy dataset.

Usage:
    python extract_cds.py <folder with CDS_*.xls/.xlsx files> [output folder]

Outputs (in the output folder, default ./data):
    cds_admissions.csv    one row per year
    cds_admissions.json   same data, plus source and validation notes
    validation.md         every check the script ran, per year

Why this is harder than it looks
--------------------------------
The CDS template has changed several times, so the same number sits in a
different place almost every year:
  * 2015-16 to 2024-25: one label per row ("Total first-time, first-year men
    who applied") with the value a few columns to the right. Men and women are
    reported separately; enrolled students are split again into full-time and
    part-time. "Another gender" and "unknown gender" rows appear from 2022-23.
  * 2023-24: a different grid with Men / Women / Another Gender as columns.
  * 2025-26: "males/females" wording, plus a machine-readable answer key
    (question codes C.116-C.118) placed to the right of the form.
The script therefore finds rows by their wording, not by fixed cell positions,
sums the gender (and full-/part-time) rows itself, and then checks its totals
against any total the file reports directly.
"""

import json
import re
import sys
import warnings
from pathlib import Path

import pandas as pd

warnings.filterwarnings("ignore")  # openpyxl warns about data-validation extensions

SOURCE_PAGE = "https://www.vanderbilt.edu/data/public-data/common-data-sets/"
LABEL_MAX_COL = 3   # form labels live in the leftmost columns; ignore answer keys further right
VALUE_WINDOW = 4    # a label's value must sit within this many columns to its right

ACTIONS = {
    "applied": re.compile(r"\bapplied\b", re.I),
    "admitted": re.compile(r"\badmitted\b", re.I),
    "enrolled": re.compile(r"\benrolled\b", re.I),
}
GENDERS = [  # order matters: "women" contains "men", "females" contains "males"
    ("women", re.compile(r"\b(women|females?)\b", re.I)),
    ("men", re.compile(r"\b(men|males?)\b", re.I)),
    ("other", re.compile(r"another gender|unknown (gender|sex)|students of unknown", re.I)),
]
EXCLUDE = re.compile(r"in-state|out-of-state|international|nonresident|degree[- ]seeking|percent", re.I)


def to_number(v):
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return None
    s = str(v).replace(",", "").strip()
    try:
        return float(s)
    except ValueError:
        return None


def year_from_name(name):
    m = re.search(r"(20\d\d)[-_](20\d\d)", name)
    return f"{m.group(1)}-{m.group(2)[2:]}" if m else name


def classify(label):
    """Return (action, gender, status) for an admissions label, or None."""
    if "first-year" not in label.lower() or EXCLUDE.search(label):
        return None
    action = next((a for a, rx in ACTIONS.items() if rx.search(label)), None)
    if not action:
        return None
    gender = next((g for g, rx in GENDERS if rx.search(label)), None)
    status = "ft" if re.search(r"full-time", label, re.I) else "pt" if re.search(r"part-time", label, re.I) else None
    return action, gender, status


def read_section_c(path):
    return pd.read_excel(path, sheet_name="CDS-C", header=None)


def parse_rows(df):
    """Collect every admissions figure on the form, whatever the layout."""
    records = []
    for i in range(min(len(df), 80)):
        row = df.iloc[i].tolist()
        for j in range(min(LABEL_MAX_COL + 1, len(row))):
            label = row[j]
            if not isinstance(label, str):
                continue
            kind = classify(label)
            if not kind:
                continue
            action, gender, status = kind
            window = row[j + 1 : j + 1 + VALUE_WINDOW]
            numbers = [to_number(v) for v in window]
            if gender:  # one gender per row: take the first number in the window
                value = next((n for n in numbers if n is not None), None)
                records.append(dict(action=action, gender=gender, status=status, value=value, row=i + 1))
            else:
                # Grid layout (2023-24): gender is in the column headers above.
                headers = _find_gender_headers(df, i, j)
                if headers:
                    for col, g in headers.items():
                        records.append(dict(action=action, gender=g, status=status,
                                            value=to_number(row[col]), row=i + 1))
            break
    return records


def _find_gender_headers(df, row_idx, label_col):
    """Look upward for a header row naming Men/Women columns."""
    for r in range(row_idx - 1, max(row_idx - 15, -1), -1):
        found = {}
        for c, v in enumerate(df.iloc[r].tolist()):
            if c <= label_col or not isinstance(v, str):
                continue
            g = next((name for name, rx in GENDERS if rx.search(v)), None)
            if g:
                found[c] = g
        if {"men", "women"} <= set(found.values()):
            return found
    return None


def reported_totals(df):
    """Totals the file states directly, used only to cross-check our sums."""
    totals = {}
    for i in range(min(len(df), 80)):
        row = df.iloc[i].tolist()
        cells = [str(v) for v in row]
        # Residency table: "...(degree-seeking) who applied" with a Total column.
        for j, v in enumerate(cells[:LABEL_MAX_COL + 1]):
            if re.search(r"degree[- ]seeking", v, re.I):
                action = next((a for a, rx in ACTIONS.items() if rx.search(v)), None)
                header = _find_total_col(df, i)
                if header is None:
                    value = next((to_number(x) for x in row[j + 1 : j + 1 + VALUE_WINDOW] if to_number(x) is not None), None)
                else:
                    value = to_number(row[header])
                if action and value is not None:
                    totals.setdefault(action, value)
        # 2025-26 answer key: question codes C.116 / C.117 / C.118.
        for j, v in enumerate(cells):
            code = {"C.116": "applied", "C.117": "admitted", "C.118": "enrolled"}.get(v.strip())
            if code:
                value = next((to_number(x) for x in row[j + 1 : j + 4] if to_number(x) is not None), None)
                totals.setdefault(code, value)
        # 2024-25: "Total first-time, first-year who applied" in a Total column.
        for j, v in enumerate(cells[:LABEL_MAX_COL + 1]):
            if re.fullmatch(r"Total first-time, first-year who (applied|were admitted|enrolled)", v.strip()):
                action = next(a for a, rx in ACTIONS.items() if rx.search(v))
                header = _find_total_col(df, i)
                if header is not None:
                    totals.setdefault(action, to_number(row[header]))
    return {k: v for k, v in totals.items() if v is not None}


def _find_total_col(df, row_idx):
    for r in range(row_idx - 1, max(row_idx - 6, -1), -1):
        for c, v in enumerate(df.iloc[r].tolist()):
            if isinstance(v, str) and v.strip().lower() == "total":
                return c
    return None


def summarize(records):
    out = {}
    for action in ACTIONS:
        rows = [r for r in records if r["action"] == action]
        if action == "enrolled" and any(r["status"] for r in rows):
            rows = [r for r in rows if r["status"]]  # prefer the full-/part-time detail
        else:
            rows = [r for r in rows if not r["status"]]
        for g in ("men", "women", "other"):
            out[f"{action}_{g}"] = sum(r["value"] or 0 for r in rows if r["gender"] == g)
        out[action] = out[f"{action}_men"] + out[f"{action}_women"] + out[f"{action}_other"]
        if action == "enrolled":
            out["enrolled_part_time"] = sum(r["value"] or 0 for r in rows if r["status"] == "pt")
    return out


def extract_year(path):
    df = read_section_c(path)
    rec = summarize(parse_rows(df))
    year = year_from_name(path.name)
    checks = []

    reported = reported_totals(df)
    for action, value in reported.items():
        ok = int(value) == int(rec[action])
        checks.append(("pass" if ok else "FAIL",
                       f"{action}: our sum {int(rec[action]):,} vs total reported in file {int(value):,}"))
    if not reported:
        checks.append(("info", "file reports no separate total; figures are sums of the gender rows"))

    ordered = rec["applied"] > rec["admitted"] > rec["enrolled"] > 0
    checks.append(("pass" if ordered else "FAIL", "applied > admitted > enrolled > 0"))

    pt_share = rec["enrolled_part_time"] / rec["enrolled"] if rec["enrolled"] else 0
    if pt_share > 0.05:
        checks.append(("WARN", f"{int(rec['enrolled_part_time']):,} of {int(rec['enrolled']):,} enrollees reported as part-time "
                               f"({pt_share:.0%}); other years are under 1%. The gender/status split for this year "
                               "looks mis-entered in the source file, so only the total is used."))
        rec["gender_split_reliable"] = False
    else:
        rec["gender_split_reliable"] = True

    rec.update(
        year=year,
        fall=int(year[:4]),
        admit_rate=round(rec["admitted"] / rec["applied"], 4),
        yield_rate=round(rec["enrolled"] / rec["admitted"], 4),
        source_file=path.name,
    )
    return rec, checks


def main():
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("raw")
    out_dir = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("data")
    out_dir.mkdir(parents=True, exist_ok=True)

    rows, report = [], ["# Validation report", "", f"Source: {SOURCE_PAGE}", ""]
    for path in sorted(src.glob("CDS*.xls*")):
        rec, checks = extract_year(path)
        rows.append(rec)
        report += [f"## {rec['year']} ({path.name})", ""] + [f"- **{s}**: {m}" for s, m in checks] + [""]

    cols = ["year", "fall", "applied", "admitted", "enrolled", "admit_rate", "yield_rate",
            "applied_men", "applied_women", "applied_other",
            "admitted_men", "admitted_women", "admitted_other",
            "enrolled_men", "enrolled_women", "enrolled_other",
            "enrolled_part_time", "gender_split_reliable", "source_file"]
    df = pd.DataFrame(rows)[cols].sort_values("fall")
    for c in cols:
        if c.startswith(("applied", "admitted", "enrolled")):
            df[c] = df[c].astype(int)

    df.to_csv(out_dir / "cds_admissions.csv", index=False)
    payload = {
        "title": "Vanderbilt University first-year admissions, Common Data Set Section C1",
        "source": SOURCE_PAGE,
        "notes": [
            "Applicants, admits and enrollees are first-time, first-year, degree-seeking students for the fall term.",
            "admit_rate = admitted / applied; yield_rate = enrolled / admitted.",
            "Where gender_split_reliable is false, use only the totals for that year (see validation.md).",
        ],
        "records": json.loads(df.to_json(orient="records")),
    }
    (out_dir / "cds_admissions.json").write_text(json.dumps(payload, indent=2))
    (out_dir / "validation.md").write_text("\n".join(report))

    print(df[["year", "applied", "admitted", "enrolled", "admit_rate", "yield_rate"]].to_string(index=False))
    print()
    print("\n".join(report))


if __name__ == "__main__":
    main()
