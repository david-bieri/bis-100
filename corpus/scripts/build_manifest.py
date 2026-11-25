#!/usr/bin/env python3
"""Build the full-series manifest for the BIS Annual Report corpus by scraping bis.org.

Standard library only. Run it on a machine that can reach www.bis.org.

Sources:
  https://www.bis.org/about/annual-report   -> one entry per report year (1931-), page links
  https://www.bis.org/publications/aer      -> Annual Economic Reports 2018-, page links
Each entry page is fetched and its PDF link(s) and "PDF (N Pages)" label are read.

Outputs (in --out):
  manifest_full.csv   one row per PDF: year, ordinal, part, lang, title, date, page_url, pdf_url,
                      pages_listed, head_ok, content_type, content_length, local_name, status
  download_list.csv   local_path,url  for the rows to fetch (status == "fetch")
  listing_report.txt  gaps, duplicates and odd slugs found in the listing

Usage:  python build_manifest.py --out corpus [--head] [--delay 1.5] [--limit N]
  --head     HEAD-check every PDF URL (slower; recommended before a bulk download)
"""
import argparse
import csv
import html
import re
import sys
import time
import urllib.error
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

UA = "bis-corpus-manifest/0.1 (academic research)"
BASE = "https://www.bis.org"
LISTING_AR = f"{BASE}/about/annual-report"
LISTING_AER = f"{BASE}/publications/aer"


def get(url, timeout=60):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def head(url):
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            ct = r.headers.get("Content-Type", "")
            return ("pdf" in ct.lower()), ct, r.headers.get("Content-Length", "")
    except urllib.error.HTTPError as e:
        return False, f"HTTP {e.code}", ""
    except Exception as e:  # noqa: BLE001
        return False, repr(e)[:60], ""


class Links(HTMLParser):
    """Collect (href, text) pairs."""
    def __init__(self):
        super().__init__()
        self.links, self._href, self._buf = [], None, []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self._href = dict(attrs).get("href")
            self._buf = []

    def handle_data(self, data):
        if self._href is not None:
            self._buf.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self._href is not None:
            self.links.append((self._href, html.unescape(" ".join("".join(self._buf).split()))))
            self._href = None


def absolute(href):
    return href if href.startswith("http") else BASE + href


def parse_listing(page_html):
    """Entries from a listing page: dicts with page_url, title, and the date text near the link."""
    p = Links()
    p.feed(page_html)
    entries, seen = [], set()
    for href, text in p.links:
        if "/publications/" in href and not href.endswith(".pdf"):
            url = absolute(href)
            if url in seen or not text:
                continue
            seen.add(url)
            entries.append({"page_url": url, "title": text})
    # dates: look for "dd Mon yyyy" strings in page order and pair them to entries by proximity
    dates = re.findall(r"\b(\d{1,2} (?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) \d{4})\b", page_html)
    return entries, dates


def entry_year(title, page_url, date):
    m = re.search(r"(19[3-9]\d|20[0-2]\d)", title)
    if m:
        return int(m.group(1))
    m = re.search(r"(\d{4})$", date or "")
    if m:
        return int(m.group(1))
    m = re.search(r"(19[3-9]\d|20[0-2]\d)", page_url)
    return int(m.group(1)) if m else None


def ordinal_of(title):
    m = re.search(r"(\d{1,3})(st|nd|rd|th)\b", title)
    return m.group(0) if m else ""


def pdf_links(page_html):
    p = Links()
    p.feed(page_html)
    out = {}
    for href, text in p.links:
        if href.lower().endswith(".pdf"):
            url = absolute(href)
            m = re.search(r"PDF\s*\((\d+)\s*Pages?\)", text, re.I)
            pages = int(m.group(1)) if m else out.get(url, {}).get("pages")
            out[url] = {"pages": pages, "label": text}
    return out


def local_name(year, part, lang="en"):
    return f"raw/{year}/ar{year}_{part}_{lang}.pdf"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--head", action="store_true")
    ap.add_argument("--delay", type=float, default=1.5)
    ap.add_argument("--limit", type=int, default=0, help="debug: only the first N entries")
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    report = []

    rows = []
    for listing, series in ((LISTING_AR, "ar"), (LISTING_AER, "aer")):
        print(f"listing {listing}", file=sys.stderr)
        entries, dates = parse_listing(get(listing))
        if args.limit:
            entries = entries[: args.limit]
        report.append(f"{series}: {len(entries)} entries on {listing}")
        for i, e in enumerate(entries):
            date = dates[i] if i < len(dates) else ""
            year = entry_year(e["title"], e["page_url"], date)
            time.sleep(args.delay)
            try:
                pdfs = pdf_links(get(e["page_url"]))
            except Exception as ex:  # noqa: BLE001
                report.append(f"FETCH FAIL {e['page_url']}: {ex!r}")
                continue
            if not pdfs:
                report.append(f"NO PDF on {e['page_url']}")
            for url, meta in pdfs.items():
                # part: pre-2018 one volume ('full'); 2018+ 'aer' or 'bank'
                if year and year >= 2018:
                    part = "aer" if series == "aer" or "/aer-" in url else "bank"
                else:
                    part = "full" if series == "ar" else "aer"
                rows.append({
                    "year": year, "ordinal": ordinal_of(e["title"]), "part": part, "lang": "en",
                    "title": e["title"], "date": date, "page_url": e["page_url"], "pdf_url": url,
                    "pages_listed": meta["pages"] or "", "head_ok": "", "content_type": "",
                    "content_length": "", "local_name": local_name(year, part), "status": "fetch",
                })
            print(f"  {year} {e['title'][:50]:50s} {len(pdfs)} pdf", file=sys.stderr)

    # pre-2018: the 'publications/annual-report-YYYY.pdf' served from an AER listing is the same
    # file family; de-duplicate by pdf_url, prefer the row whose part/series agree with the year
    uniq = {}
    for r in rows:
        uniq.setdefault(r["pdf_url"], r)
    rows = list(uniq.values())

    # listing QA
    years = sorted({r["year"] for r in rows if r["year"] and r["part"] in ("full", "bank")})
    missing = [y for y in range(1931, max(years) + 1) if y not in years]
    report.append(f"year coverage (full/bank): {years[0]}–{years[-1]}, missing: {missing or 'none'}")
    by_year = {}
    for r in rows:
        by_year.setdefault((r["year"], r["part"]), []).append(r["pdf_url"])
    for k, v in sorted(by_year.items()):
        if len(v) > 1:
            report.append(f"DUPLICATE {k}: {v}")
    for r in rows:
        if r["year"] and str(r["year"]) not in r["page_url"]:
            report.append(f"ODD SLUG {r['year']} {r['part']}: {r['page_url']}")
        if r["year"] and r["year"] < 2018 and "/annual-report-" in r["pdf_url"] and r["pages_listed"] and int(r["pages_listed"]) < 100:
            r["part"] = "bank"          # the modern 'activities extract' of a pre-2018 report
            r["local_name"] = local_name(r["year"], "bank")
            r["status"] = "skip-extract"
            report.append(f"EXTRACT (not full report) {r['year']}: {r['pdf_url']} ({r['pages_listed']} pp)")

    if args.head:
        for r in rows:
            if r["status"] != "fetch":
                continue
            ok, ct, cl = head(r["pdf_url"])
            r.update(head_ok=ok, content_type=ct, content_length=cl)
            if not ok:
                r["status"] = "head-fail"
            time.sleep(args.delay)

    rows.sort(key=lambda r: (r["year"] or 0, r["part"]))
    with open(out / "manifest_full.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    with open(out / "download_list.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["local_path", "url"])
        for r in rows:
            if r["status"] == "fetch":
                w.writerow([r["local_name"], r["pdf_url"]])
    (out / "listing_report.txt").write_text("\n".join(report) + "\n", encoding="utf-8")
    print("\n".join(report), file=sys.stderr)
    print(f"\n{sum(1 for r in rows if r['status']=='fetch')} files to fetch; "
          f"manifest_full.csv, download_list.csv, listing_report.txt in {out}", file=sys.stderr)


if __name__ == "__main__":
    main()
