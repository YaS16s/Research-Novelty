#!/usr/bin/env python3
"""Look up SCImago (SJR) quartiles for journals from a SCImago CSV file.

Why a CSV: quartiles belong to the journal, change every year and differ per
subject category, and there is no free official API. SCImago lets anyone
download the full ranking table, so this script reads that file offline and
never guesses a quartile from memory.

Get the file:  scimagojr.com -> Journal Rankings -> pick the year (and
optionally a subject area) -> "Download data". Keep the year in the file name.

Usage
  python quartile_lookup.py --csv scimagojr_2024.csv --year 2024 \
      --journal "Drones" --journal "IEEE Access" --issn 2504-446X \
      --category "Computer Vision" --out quartiles.json

Output: JSON list, one entry per query: matched title, ISSN, type, SJR value,
best quartile, quartile in every category, and how the match was made
("issn", "exact" or "fuzzy"). Check fuzzy matches by eye.

Standard library only.
"""
import argparse
import csv
import difflib
import io
import json
import re
import sys


def alnum(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def read_rows(path):
    raw = open(path, "rb").read().decode("utf-8-sig", errors="replace")
    delim = ";" if raw.split("\n", 1)[0].count(";") >= raw.split("\n", 1)[0].count(",") else ","
    reader = csv.reader(io.StringIO(raw), delimiter=delim)
    header = [h.strip() for h in next(reader)]
    return header, [r for r in reader if r]


def find_col(header, *names, startswith=False):
    low = [h.lower() for h in header]
    for n in names:
        for i, h in enumerate(low):
            if (h.startswith(n) if startswith else h == n):
                return i
    return None


def parse_categories(s):
    return [{"category": m.group(1).strip(), "quartile": m.group(2)}
            for m in re.finditer(r"([^;()]+?)\s*\((Q[1-4])\)", s or "")]


def to_float(s):
    try:
        return float(str(s).replace(",", ".").strip())
    except ValueError:
        return None


def load(path):
    header, rows = read_rows(path)
    cols = {
        "title": find_col(header, "title"),
        "issn": find_col(header, "issn"),
        "type": find_col(header, "type"),
        "sjr": find_col(header, "sjr"),
        "best": find_col(header, "sjr best quartile"),
        "cats": find_col(header, "categories"),
        "publisher": find_col(header, "publisher"),
    }
    missing = [k for k in ("title", "issn", "best") if cols[k] is None]
    if missing:
        sys.exit(f"error: cannot find column(s) {missing} in {path}. Header seen: {header}")
    get = lambda r, k: (r[cols[k]].strip() if cols[k] is not None and cols[k] < len(r) else "")
    journals = []
    for r in rows:
        journals.append({
            "title": get(r, "title"),
            "issns": [alnum(x) for x in re.split(r"[,;\s]+", get(r, "issn")) if alnum(x)],
            "type": get(r, "type"),
            "sjr": to_float(get(r, "sjr")),
            "best_quartile": get(r, "best") or None,
            "categories": parse_categories(get(r, "cats")),
            "publisher": get(r, "publisher"),
        })
    return journals


def lookup(journals, name=None, issn=None, cutoff=0.88):
    if issn:
        n = alnum(issn)
        for j in journals:
            if n in j["issns"]:
                return j, "issn"
    if name:
        n = alnum(name)
        for j in journals:
            if alnum(j["title"]) == n:
                return j, "exact"
        titles = {alnum(j["title"]): j for j in journals}
        close = difflib.get_close_matches(n, list(titles), n=1, cutoff=cutoff)
        if close:
            return titles[close[0]], "fuzzy"
    return None, None


def main():
    ap = argparse.ArgumentParser(description="SCImago quartile lookup from a downloaded CSV.")
    ap.add_argument("--csv", required=True, help="SCImago CSV (Download data)")
    ap.add_argument("--year", help="ranking year of the file, copied into the output")
    ap.add_argument("--journal", action="append", default=[], help="journal name (repeatable)")
    ap.add_argument("--issn", action="append", default=[], help="ISSN (repeatable)")
    ap.add_argument("--category", help="also report the quartile in the category containing this text")
    ap.add_argument("--out", help="write JSON here (default: stdout)")
    a = ap.parse_args()
    if not a.journal and not a.issn:
        sys.exit("error: give at least one --journal or --issn")

    journals = load(a.csv)
    out = []
    for q in [(j, None) for j in a.journal] + [(None, i) for i in a.issn]:
        name, issn = q
        j, how = lookup(journals, name=name, issn=issn)
        entry = {"query": name or issn, "found": bool(j), "source": "SCImago", "year": a.year, "file": a.csv}
        if j:
            entry.update({
                "matched_title": j["title"], "type": j["type"], "issn": j["issns"], "sjr": j["sjr"],
                "best_quartile": j["best_quartile"], "categories": j["categories"], "match": how,
            })
            if a.category:
                hit = [c for c in j["categories"] if a.category.lower() in c["category"].lower()]
                entry["category_quartile"] = hit or None
        out.append(entry)

    text = json.dumps(out, indent=2, ensure_ascii=False)
    if a.out:
        open(a.out, "w", encoding="utf-8").write(text)
        print(f"wrote {a.out}", file=sys.stderr)
    else:
        print(text)
    for e in out:
        if e["found"]:
            print(f"  {e['query']!r} -> {e['matched_title']} | best {e['best_quartile']} | match: {e['match']}", file=sys.stderr)
        else:
            print(f"  {e['query']!r} -> NOT FOUND (do not guess; verify on scimagojr.com)", file=sys.stderr)


if __name__ == "__main__":
    main()
