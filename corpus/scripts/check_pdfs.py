#!/usr/bin/env python3
"""Check a downloaded serial corpus: which units are missing, which files are not real PDFs,
and whether page counts are plausible.

Two modes, usable together:

  --list download_list.csv   check every local_path in a fetch list (relative to --root):
                             present?, %PDF magic?, pages, bytes, expected_pages if given
  --units 1931-2026          report units (e.g. years) with no file matching --glob

Page counts come from PyMuPDF when installed, else from a /Type /Page count in the raw bytes
(close enough for triage). Size is never used to decide "extract vs full": a short early
volume is often complete. Flag outliers against neighbours instead (--neighbour-ratio).

Example:
  python scripts/check_pdfs.py --root corpus --list corpus/download_list.csv \
      --units 1931-2026 --glob "raw/{u}/*.pdf" --out corpus/pdf_check.csv
"""
import argparse, csv, glob, os, re, sys

try:
    import fitz  # PyMuPDF
    fitz.TOOLS.mupdf_display_errors(False)
except Exception:  # pragma: no cover
    fitz = None

PAGE_RE = re.compile(rb"/Type\s*/Page[^s]")


def page_count(path):
    if fitz is not None:
        try:
            with fitz.open(path) as doc:
                return doc.page_count
        except Exception:
            pass
    with open(path, "rb") as fh:
        return len(PAGE_RE.findall(fh.read()))


def is_pdf(path):
    with open(path, "rb") as fh:
        return fh.read(5) == b"%PDF-"


def parse_units(spec):
    units = []
    for part in spec.split(","):
        if "-" in part:
            a, b = part.split("-")
            units += [str(u) for u in range(int(a), int(b) + 1)]
        elif part:
            units.append(part)
    return units


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=".")
    ap.add_argument("--list", help="fetch list CSV with local_path[,expected_pages]")
    ap.add_argument("--units", help="e.g. 1931-2026 or 1931-1960,1997")
    ap.add_argument("--glob", default="raw/{u}/*.pdf", help="pattern per unit, {u} = unit")
    ap.add_argument("--neighbour-ratio", type=float, default=0.5,
                    help="flag a file whose pages are below this share of the previous unit's")
    ap.add_argument("--out", help="write the per-file table here as CSV")
    a = ap.parse_args()

    rows, problems = [], 0

    if a.list:
        with open(a.list, newline="", encoding="utf-8-sig") as fh:
            for r in csv.DictReader(fh):
                p = os.path.join(a.root, r["local_path"])
                rec = {"path": r["local_path"], "present": os.path.exists(p), "pdf": "", "pages": "",
                       "bytes": "", "expected_pages": r.get("expected_pages", ""), "flag": ""}
                if rec["present"]:
                    rec["bytes"] = os.path.getsize(p)
                    rec["pdf"] = is_pdf(p)
                    rec["pages"] = page_count(p) if rec["pdf"] else ""
                    if not rec["pdf"]:
                        rec["flag"] = "NOT-PDF"
                    elif rec["expected_pages"] and int(rec["expected_pages"]) != rec["pages"]:
                        rec["flag"] = "PAGES-DIFFER"
                else:
                    rec["flag"] = "MISSING"
                problems += bool(rec["flag"])
                rows.append(rec)

    if a.units:
        prev_pages, missing = None, []
        for u in parse_units(a.units):
            files = sorted(glob.glob(os.path.join(a.root, a.glob.format(u=u))))
            if not files:
                missing.append(u)
                continue
            pages = max(page_count(f) for f in files if is_pdf(f)) if any(is_pdf(f) for f in files) else 0
            if prev_pages and pages < a.neighbour_ratio * prev_pages:
                print(f"CHECK {u}: {pages} pp vs {prev_pages} pp the unit before - open it before calling it an extract")
                problems += 1
            prev_pages = pages or prev_pages
        print(f"units: {len(parse_units(a.units)) - len(missing)} present, {len(missing)} missing"
              + (f": {', '.join(missing)}" if missing else ""))
        problems += len(missing)

    for r in rows:
        if r["flag"]:
            print(f"{r['flag']:<13} {r['path']}  pages={r['pages']} bytes={r['bytes']}")
    if a.out and rows:
        with open(a.out, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]))
            w.writeheader(); w.writerows(rows)
    print(f"done: {len(rows)} listed files checked, {problems} problems")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
