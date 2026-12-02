#!/usr/bin/env python3
"""Segment BIS Annual Report PDFs into a paragraph table using the crosswalk as anchor.

For each (year, part) in corpus/crosswalk/*.csv: locate every chapter title in the
body (first page after the table of contents where the title appears as a heading),
assign pages to chapters in order, and split each page into paragraphs from
PyMuPDF text blocks. Writes corpus/text/paragraphs.csv (one row per paragraph) and
corpus/text/chapters.csv (one row per chapter with page spans) and prints a QA table.

Usage: python segment.py --root corpus [--years 2005 1961]

Full-corpus mode (--auto): page spans come from corpus/crosswalk/chapters_auto.csv (written by
toc_chapters.py), so no anchor search is needed and every file is covered, both editions and
both volumes of the two-part years (2008-17 full + bank extract; 2018-26 AER + Annual Report).
Writes one paragraph table per file, corpus/text/paragraphs/<file stem>.csv, and
corpus/text/chapters_full.csv (one row per chapter with words, prose words and paragraphs).
Pages before the first chapter (title, contents) are not emitted.

Usage: python segment.py --root corpus --auto [--jobs 4] [--files ar1955_full_en.pdf ...]
"""
import argparse
import csv
import re
from pathlib import Path

import pymupdf

from textlayer import page_blocks_fixed

SPACED = re.compile(r"(?<=\b[A-Za-z]) (?=[A-Za-z]\b)")  # letter-spaced scan headings (applied repeatedly in norm)
DOTS = re.compile(r"(\s?\.){3,}\s*\d*\s*$")               # TOC leader dots


def letters(s: str) -> str:
    """Lower-case letters and digits only: immune to letter-spacing and line breaks."""
    return re.sub(r"[^a-z0-9]", "", s.lower())


def norm(s: str) -> str:
    return letters(s)


def heading_key(title: str) -> str:
    """Distinctive part of a chapter title: drop numbering, keep up to 6 words, strip spacing."""
    t = re.sub(r"^(part\s+[ivx]+|[ivx]+\.?[ivx]*\.?|chapter\s+\w+)\s*[-–:.]?\s*", "", title.strip().lower())
    return letters(" ".join(t.split()[:6]))


def page_headings(page, big_pt=13.0, head_lines=16):
    """Candidate headings on a page.
    Born-digital: text of spans set at >= big_pt (chapter titles are the big spans).
    Scans: the UPPER-CASE letters among the top lines, so a letter-spaced title broken over
    several lines still matches while lower-case running text cannot."""
    cands = []
    d = page.get_text("dict")
    for b in d["blocks"]:
        for l in b.get("lines", []):
            for sp in l["spans"]:
                if sp["size"] >= big_pt and sp["text"].strip():
                    cands.append(letters(sp["text"]))
    top = " ".join(page.get_text("text").splitlines()[:head_lines])
    cands.append(re.sub(r"[^A-Z0-9]", "", top).lower())
    return cands


def find_anchor(doc, key, start, bookmarks=None):
    """First page >= start whose headings contain `key`; None if not found.
    Detector order: PDF bookmarks (born-digital, exact), big-font spans, upper-case top lines (scans)."""
    if not key:
        return None
    for lvl, title, pg in (bookmarks or []):
        if lvl <= 2 and pg - 1 >= start and key in letters(title):
            return pg - 1
    for i in range(start, doc.page_count):
        if any(key in h for h in page_headings(doc[i])):
            return i
    return None


def page_paragraphs(page):
    """Join PyMuPDF blocks into paragraphs; drop running headers/footers and page numbers."""
    out = []
    h = page.rect.height
    blocks, _ = page_blocks_fixed(page)   # letter-spaced OCR repaired (textlayer.py)
    for b in blocks:
        x0, y0, x1, y1, text, *_ = b
        text = " ".join(text.split())
        if not text:
            continue
        if (y0 < 0.06 * h or y1 > 0.95 * h) and len(text) < 80:   # header / footer band
            continue
        if re.fullmatch(r"[—–\-\s]*\d{1,3}[—–\-\s]*", text):          # bare page number
            continue
        text = re.sub(r"(\w)- (\w)", r"\1\2", text)                      # de-hyphenate
        # a block that stops mid-sentence and a next block that opens in lower case are one
        # paragraph (letter-spaced scan pages come out of MuPDF in many small blocks)
        if out and re.search(r"[A-Za-zÀ-ÿ,;\-]$", out[-1]) and re.match(r"[a-zà-ÿ(]", text):
            out[-1] = re.sub(r"(\w)-$", r"\1", out[-1]) + ("" if out[-1].endswith("-") else " ") + text
            continue
        out.append(text)
    return out


def block_kind(text: str) -> str:
    """prose: a sentence-bearing paragraph; fragment: table cell, chart label, caption, number run."""
    words = text.split()
    alpha = sum(ch.isalpha() for ch in text) / max(len(text), 1)
    if len(words) >= 15 and alpha > 0.65 and re.search(r"[.;:!?]", text):
        return "prose"
    return "fragment"


def segment(pdf: Path, chapters, toc_pages=6):
    with pymupdf.open(pdf) as doc:
        pages = [p.get_text("text") for p in doc]
        anchors = []
        start = toc_pages
        bookmarks = doc.get_toc()
        for n, ch in enumerate(chapters):
            key = heading_key(ch["chapter_title"].split(";")[0])
            idx = find_anchor(doc, key, start, bookmarks)
            if idx is None and n == 0 and letters(ch["chapter_title"]).startswith("introduction"):
                idx = toc_pages   # unlabelled Introduction: starts right after the front matter
            anchors.append(idx)
            if idx is not None:
                start = idx + 1
        # fill: chapter i spans [anchor_i, anchor_{i+1})
        spans = []
        found = [(i, a) for i, a in enumerate(anchors) if a is not None]
        for k, (i, a) in enumerate(found):
            end = found[k + 1][1] if k + 1 < len(found) else len(pages)
            spans.append((i, a, end))
        rows = []
        for i, a, end in spans:
            ch = chapters[i]
            for pno in range(a, end):
                for j, para in enumerate(page_paragraphs(doc[pno])):
                    rows.append({
                        "year": ch["year"], "part": ch["part"], "chapter_no": ch["chapter_no"],
                        "chapter_title": ch["chapter_title"], "category": ch["category"],
                        "page": pno + 1, "para": j + 1, "words": len(para.split()),
                        "kind": block_kind(para), "text": para,
                    })
        chap_rows = [{"year": chapters[i]["year"], "part": chapters[i]["part"],
                      "chapter_no": chapters[i]["chapter_no"], "chapter_title": chapters[i]["chapter_title"],
                      "category": chapters[i]["category"],
                      "first_page": (a + 1) if a is not None else "", "found": a is not None}
                     for i, a in enumerate(anchors)]
        return rows, chap_rows


def segment_auto(job):
    """Paragraph rows for one file, chapters given with explicit PDF page spans."""
    pdf, chapters = job
    rows, chap_rows = [], []
    with pymupdf.open(pdf) as doc:
        for ch in chapters:
            if not ch["first_page"]:
                chap_rows.append({**{k: ch[k] for k in CH_KEYS}, "paragraphs": 0, "words": 0, "prose_words": 0})
                continue
            a, b = int(ch["first_page"]) - 1, int(ch["last_page"])
            n = w = pw = 0
            for pno in range(a, b):
                for j, para in enumerate(page_paragraphs(doc[pno])):
                    k = block_kind(para)
                    nw = len(para.split())
                    rows.append({
                        "year": ch["year"], "part": ch["part"], "lang": ch["lang"], "seq": ch["seq"],
                        "chapter_no": ch["chapter_no"], "chapter_title": ch["chapter_title"],
                        "chapter_kind": ch["kind"], "page": pno + 1, "para": j + 1,
                        "words": nw, "kind": k, "text": para,
                    })
                    n += 1
                    w += nw
                    pw += nw if k == "prose" else 0
            chap_rows.append({**{k: ch[k] for k in CH_KEYS}, "paragraphs": n, "words": w, "prose_words": pw})
    return pdf, rows, chap_rows


CH_KEYS = ["year", "part", "lang", "file", "seq", "chapter_no", "chapter_title", "kind",
           "first_page", "last_page", "pages", "method", "check"]


def main_auto(args):
    from concurrent.futures import ProcessPoolExecutor
    root = Path(args.root)
    chapters = list(csv.DictReader(open(root / "crosswalk" / "chapters_auto.csv", encoding="utf-8")))
    by_file = {}
    for c in chapters:
        if args.files and c["file"] not in args.files:
            continue
        by_file.setdefault(c["file"], []).append(c)
    jobs = [(root / "raw" / cs[0]["year"] / f, cs) for f, cs in sorted(by_file.items())]
    out = root / "text" / "paragraphs"
    out.mkdir(parents=True, exist_ok=True)
    all_chaps = []
    with ProcessPoolExecutor(max_workers=max(1, args.jobs)) as ex:
        for pdf, rows, chap_rows in ex.map(segment_auto, jobs):
            all_chaps += chap_rows
            if rows:
                with open(out / (pdf.stem + ".csv"), "w", newline="", encoding="utf-8") as fh:
                    w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
                    w.writeheader()
                    w.writerows(rows)
            body = sum(c["words"] for c in chap_rows if c["kind"] == "body")
            prose = sum(c["prose_words"] for c in chap_rows if c["kind"] == "body")
            print(f"{pdf.name:22s} {len(chap_rows):3d} ch {len(rows):6d} paras  body {body:7d} w  prose {prose:7d} w")
    with open(root / "text" / "chapters_full.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(all_chaps[0].keys()))
        w.writeheader()
        w.writerows(all_chaps)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--years", nargs="*", type=int)
    ap.add_argument("--auto", action="store_true", help="full corpus from crosswalk/chapters_auto.csv")
    ap.add_argument("--files", nargs="*")
    ap.add_argument("--jobs", type=int, default=1)
    args = ap.parse_args()
    if args.auto:
        return main_auto(args)
    root = Path(args.root)
    cw = []
    for f in sorted((root / "crosswalk").glob("crosswalk_*.csv")):
        cw += list(csv.DictReader(open(f, encoding="utf-8")))
    groups = {}
    for r in cw:
        if args.years and int(r["year"]) not in args.years:
            continue
        groups.setdefault((r["year"], r["part"]), []).append(r)

    all_paras, all_chaps = [], []
    for (year, part), chapters in groups.items():
        pdfs = list((root / "raw" / year).glob(f"ar{year}_{part}_*.pdf"))
        if not pdfs:
            continue
        rows, chap_rows = segment(pdfs[0], chapters)
        all_paras += rows
        all_chaps += chap_rows
        print(f"== {year} {part}: {len(rows)} paragraphs, {sum(r['words'] for r in rows)} words")
        for c in chap_rows:
            words = sum(r["words"] for r in rows if r["chapter_title"] == c["chapter_title"])
            print(f"   {'ok ' if c['found'] else 'MISSING'} p.{str(c['first_page']):>4} {words:>6} w  {c['chapter_no']:>8} {c['chapter_title'][:60]}")

    out = root / "text"
    out.mkdir(exist_ok=True)
    for name, data in (("paragraphs.csv", all_paras), ("chapters.csv", all_chaps)):
        if data:
            with open(out / name, "w", newline="", encoding="utf-8") as fh:
                w = csv.DictWriter(fh, fieldnames=list(data[0].keys()))
                w.writeheader()
                w.writerows(data)


if __name__ == "__main__":
    main()
