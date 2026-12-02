#!/usr/bin/env python3
"""OCR / text-layer triage for BIS Annual Report PDFs.

For every PDF under <root>/raw, reports per page: characters in the text
layer, image coverage, a crude OCR-quality score (share of tokens that are
dictionary-like words) and the letter-spacing share (stray single letters, the
"t h e q u e s t i o n" fault of about 40 of the 2005 scans), before and after
the repair in textlayer.py; then aggregates per file. The quality score is
computed on the repaired text.

Writes <root>/triage/pages.csv and <root>/triage/files.csv and prints a
summary table. Requires PyMuPDF (pip install pymupdf).

Language is read from the file name (arYYYY_<part>_<lang>.pdf); --lang only sets
the fallback. --jobs runs files in parallel.

Usage:  python ocr_triage.py --root <corpus-root> [--jobs 4]
"""
import argparse
import csv
from concurrent.futures import ProcessPoolExecutor
import re
import statistics
from pathlib import Path

import fitz  # PyMuPDF

from textlayer import page_text_fixed

# Small built-in stoplists: enough to separate real text from OCR noise.
WORDS = {
    "en": set("""the of and to in a is that for it as was with be by on not he this are or his from
    at which but have an had they you were their one all we can her has there been if more when
    will would who so no out up into than them its about may these two only time some over also
    year bank banks central gold credit market markets rate rates exchange currency monetary
    financial reserves deposits capital balance sheet report annual interest prices economic
    countries country policy international settlements board directors general meeting
    million per cent during period increase decrease total position foreign payments""".split()),
    "fr": set("""le la les de des du un une et en est que qui pour dans par sur au aux ce cette
    ces il elle ils ont été a avec pas plus comme sont banque banques centrale or crédit marché
    taux change monnaie monétaire financier réserves dépôts capital bilan rapport annuel
    intérêt prix économique pays politique internationale règlements conseil administration
    assemblée générale millions pendant période augmentation diminution total étranger paiements""".split()),
}
TOKEN = re.compile(r"[A-Za-zÀ-ÿ]{2,}")
LETTERS = re.compile(r"[A-Za-zÀ-ÿ]+")
ONE_LETTER_WORDS = {"a", "A", "à", "y", "I", "l", "d"}  # real one-letter words / elisions


def spaced_share(text: str) -> float:
    """Share of letter tokens that are stray single letters: high on letter-spaced OCR."""
    toks = LETTERS.findall(text)
    if len(toks) < 20:
        return 0.0
    return sum(1 for t in toks if len(t) == 1 and t not in ONE_LETTER_WORDS) / len(toks)


def quality(text: str, lang: str) -> float:
    toks = TOKEN.findall(text)
    if len(toks) < 20:
        return 0.0
    vocab = WORDS.get(lang, WORDS["en"])
    hits = sum(1 for t in toks if t.lower() in vocab)
    return hits / len(toks)


def triage_file(path: Path, lang: str):
    rows = []
    with fitz.open(path) as doc:
        for i, page in enumerate(doc, start=1):
            raw = page.get_text("text")
            text, dropped = page_text_fixed(page)
            area = page.rect.width * page.rect.height or 1.0
            img_area = 0.0
            for img in page.get_images(full=True):
                try:
                    for r in page.get_image_rects(img[0]):
                        img_area += r.width * r.height
                except Exception:  # noqa: BLE001
                    pass
            rows.append({
                "file": path.name, "page": i,
                "chars": len(text),
                "img_cover": round(min(img_area / area, 1.0), 3),
                "spaced_raw": round(spaced_share(raw), 3),
                "spaced_fixed": round(spaced_share(text), 3),
                "quality_raw": round(quality(raw, lang), 3),
                "quality": round(quality(text, lang), 3),
            })
    return rows


NAME = re.compile(r"ar(\d{4})_([a-z]+)_([a-z]{2})\.pdf$")


def lang_of(pdf: Path, default: str) -> str:
    m = NAME.search(pdf.name)
    return m.group(3) if m else default


def _job(arg):
    pdf, lang = arg
    return pdf, triage_file(pdf, lang)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--lang", default="en", help="fallback when the file name carries no language")
    ap.add_argument("--jobs", type=int, default=1)
    args = ap.parse_args()
    root = Path(args.root)
    out = root / "triage"
    out.mkdir(parents=True, exist_ok=True)

    pdfs = sorted((root / "raw").rglob("*.pdf"))
    jobs = [(p, lang_of(p, args.lang)) for p in pdfs]
    with ProcessPoolExecutor(max_workers=max(1, args.jobs)) as ex:
        results = list(ex.map(_job, jobs))
    all_rows, file_rows = [], []
    for pdf, rows in results:
        all_rows.extend(rows)
        chars = [r["chars"] for r in rows]
        q = [r["quality"] for r in rows if r["chars"] > 200]
        scanned = sum(1 for r in rows if r["img_cover"] > 0.5)
        m = NAME.search(pdf.name)
        file_rows.append({
            "file": pdf.name, "year": m.group(1) if m else "", "part": m.group(2) if m else "",
            "lang": lang_of(pdf, args.lang), "pages": len(rows),
            "pages_scanned_look": scanned,
            "pages_no_text": sum(1 for c in chars if c < 50),
            "median_chars": int(statistics.median(chars)) if chars else 0,
            "median_quality": round(statistics.median(q), 3) if q else 0.0,
            "p10_quality": round(sorted(q)[max(0, len(q) // 10 - 1)], 3) if q else 0.0,
            "spaced_pages_raw": sum(1 for r in rows if r["spaced_raw"] > 0.2),
            "spaced_pages_fixed": sum(1 for r in rows if r["spaced_fixed"] > 0.2),
            "spaced_share_raw": round(statistics.mean([r["spaced_raw"] for r in rows]), 3) if rows else 0.0,
            "spaced_share_fixed": round(statistics.mean([r["spaced_fixed"] for r in rows]), 3) if rows else 0.0,
            "verdict": "",
        })
        f = file_rows[-1]
        if f["pages_no_text"] > 0.2 * f["pages"]:
            f["verdict"] = "needs OCR (text layer missing)"
        elif f["median_quality"] < 0.15:
            f["verdict"] = "re-OCR advised (noisy layer)"
        elif f["spaced_pages_fixed"] > 0.1 * f["pages"]:
            f["verdict"] = "re-OCR advised (letter-spacing survives repair)"
        elif f["spaced_pages_raw"] > 0.1 * f["pages"]:
            f["verdict"] = "usable after letter-spacing repair (textlayer.py)"
        elif f["p10_quality"] < 0.08:
            f["verdict"] = "usable; spot-correct worst pages"
        else:
            f["verdict"] = "usable as is"

    with open(out / "pages.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(all_rows[0].keys()))
        w.writeheader(); w.writerows(all_rows)
    with open(out / "files.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(file_rows[0].keys()))
        w.writeheader(); w.writerows(file_rows)

    hdr = f"{'file':22s}{'pages':>6s}{'scan':>6s}{'notxt':>6s}{'medQ':>7s}{'p10Q':>7s}{'spcRaw':>7s}{'spcFix':>7s}  verdict"
    print(hdr)
    for f in file_rows:
        print(f"{f['file']:22s}{f['pages']:>6d}{f['pages_scanned_look']:>6d}{f['pages_no_text']:>6d}"
              f"{f['median_quality']:>7.3f}{f['p10_quality']:>7.3f}{f['spaced_pages_raw']:>7d}{f['spaced_pages_fixed']:>7d}  {f['verdict']}")


if __name__ == "__main__":
    main()
