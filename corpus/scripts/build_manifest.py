#!/usr/bin/env python3
"""Build the manifest of the BIS Annual Report corpus.

Two modes:

  --inventory   (default; no network) list EVERY PDF now under <out>/raw, one row per file,
                with bytes, SHA-256, page count, PDF producer/creation date, the source URL
                (and fallback URL) taken from the fetch lists that brought it in, and a
                title-page identity check (is it the BIS report of that year?). Writes
                manifest.csv and manifest.json (the canonical manifest named in README,
                CLAUDE.md and DECISIONS), plus manifest_full.csv/.json as identical copies.
                Files set aside under raw/ (*.pdf.excluded) are listed too, status "excluded".
                Page counts and the identity check need PyMuPDF; without it they are carried
                over from the previous manifest for any file whose SHA-256 is unchanged, so
                the script also runs in a shell without PyMuPDF (e.g. Git Bash).

  --scrape      read bis.org's listings (needs a machine that can reach www.bis.org) and
                write manifest_scrape.csv, download_list.csv and listing_report.txt.

Usage:  python build_manifest.py --out corpus                    # inventory
        python build_manifest.py --out corpus --scrape [--head]  # listing scrape

Scrape fixes (2026-12-02): no page-count "extract" rule (early reports are short but whole);
pre-2018 roles follow the server file name (aer-YYYY.pdf = whole report 1997-2017,
annual-report-YYYY.pdf = activities extract from 1997, whole scan before); only PDFs on
www.bis.org are taken (2018's page leaked an ECB working paper); each entry's date is read
next to its own link instead of being paired by position.

Standard library only (plus optional PyMuPDF for --inventory).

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
import hashlib
import html
import json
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


DATE = re.compile(r"\b(\d{1,2} (?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\w* \d{4})\b")


def date_near(page_html, href):
    """The date printed with an entry: the nearest "dd Mon yyyy" within 600 characters of its link.
    (The old code paired the n-th date on the page with the n-th entry, which drifted.)"""
    best = ""
    for m in re.finditer(re.escape(href), page_html):
        lo, hi = max(0, m.start() - 600), m.end() + 600
        cands = [(abs(d.start() - m.start()), d.group(1)) for d in DATE.finditer(page_html, lo, hi)]
        if cands:
            best = min(cands)[1]
            break
    return best


def parse_listing(page_html):
    """Entries from a listing page: dicts with page_url, title and the date printed with the entry."""
    p = Links()
    p.feed(page_html)
    entries, seen = [], set()
    for href, text in p.links:
        if "/publications/" in href and not href.endswith(".pdf"):
            url = absolute(href)
            if url in seen or not text:
                continue
            seen.add(url)
            entries.append({"page_url": url, "title": text, "date": date_near(page_html, href)})
    return entries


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
            if not url.startswith(BASE + "/"):
                continue  # a link off bis.org (2018 page: an ECB working paper) is not the report
            m = re.search(r"PDF\s*\((\d+)\s*Pages?\)", text, re.I)
            pages = int(m.group(1)) if m else out.get(url, {}).get("pages")
            out[url] = {"pages": pages, "label": text}
    return out


def local_name(year, part, lang="en"):
    return f"raw/{year}/ar{year}_{part}_{lang}.pdf"


def part_for(year, series, url):
    """File role from the year and the server file name (never from the page count)."""
    name = url.rsplit("/", 1)[-1].lower()
    if year and year >= 2018:
        return "aer" if series == "aer" or name.startswith("aer-") or "/aer-" in url else "bank"
    if name.startswith("aer-") or re.search(r"/ar\d{4}e\.pdf$", url):
        return "full"          # 1997-2017: aer-YYYY.pdf is the whole report
    if year and year >= 1997 and name.startswith("annual-report-"):
        return "bank"          # 1997-2017: annual-report-YYYY.pdf is the activities extract
    return "full"              # scans to 1996: the one file is the whole report


def scrape(args):
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    report = []

    rows = []
    for listing, series in ((LISTING_AR, "ar"), (LISTING_AER, "aer")):
        print(f"listing {listing}", file=sys.stderr)
        entries = parse_listing(get(listing))
        if args.limit:
            entries = entries[: args.limit]
        report.append(f"{series}: {len(entries)} entries on {listing}")
        for e in entries:
            date = e["date"]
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
                part = part_for(year, series, url)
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
    full_years = {r["year"] for r in rows if r["part"] in ("full", "aer")}
    for y in sorted({r["year"] for r in rows if r["year"]}):
        if y not in full_years:
            report.append(f"NO WHOLE REPORT LISTED {y}: only an extract; try aer-{y}.pdf or the Wayback archive")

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
    with open(out / "manifest_scrape.csv", "w", newline="", encoding="utf-8") as f:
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
          f"manifest_scrape.csv, download_list.csv, listing_report.txt in {out}", file=sys.stderr)


# ------------------------------------------------------------------ inventory of files on disk
NAME = re.compile(r"ar(\d{4})_([a-z]+)_([a-z]{2})\.pdf$")
ORD_WORDS = ("first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth "
             "thirteenth fourteenth fifteenth sixteenth seventeenth eighteenth nineteenth").split()
ORD_FR = ("premier deuxieme troisieme quatrieme cinquieme sixieme septieme huitieme neuvieme dixieme "
          "onzieme douzieme treizieme quatorzieme quinzieme seizieme dixseptieme dixhuitieme "
          "dixneuvieme").split()
TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60}
TENS_FR = {"vingt": 20, "trente": 30, "quarante": 40, "cinquante": 50, "soixante": 60}


def ordinal(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def ordinal_in(text):
    """Report number printed on the title pages ("Twenty-third Annual Report", "58th Annual
    Report", "Vingt-troisième rapport annuel"), letters-only so letter-spaced titles match."""
    import unicodedata
    flat = " ".join(text.split())
    m = re.search(r"(?<![\d])(\d{1,3})\s?(?:st|nd|rd|th)\s+Annual\s+(?:Economic\s+)?Report", flat, re.I)
    if m:
        return int(m.group(1))
    m = re.search(r"(?<!\d)(\d{1,3})(?:st|nd|rd|th)Annual(?:Economic)?Report", re.sub(r"\s+", "", text), re.I)
    if m:  # letter-spaced title page: "6 6 t h A N N U A L R E P O R T"
        return int(m.group(1))
    t = unicodedata.normalize("NFKD", text.lower())
    t = re.sub(r"[^a-z]", "", t.encode("ascii", "ignore").decode())
    m = re.search(r"([a-z]{4,24})(?:annualreport|rapportannuel)", t)
    if not m:
        return None
    w = m.group(1)
    for k, v in {"twentieth": 20, "thirtieth": 30, "fortieth": 40, "fiftieth": 50, "sixtieth": 60,
                 "vingtieme": 20, "trentieme": 30, "quarantieme": 40, "cinquantieme": 50,
                 "soixantieme": 60}.items():
        if w.endswith(k):
            return v
    for words, tens in ((ORD_WORDS, TENS), (ORD_FR, TENS_FR)):
        for k, v in sorted(tens.items(), key=lambda kv: -len(kv[0])):
            i = w.rfind(k)
            if i >= 0:
                rest = w[i + len(k):].replace("et", "", 1)
                if rest in ("tieth", "ieme", "tieme"):
                    return v
                for n, word in sorted(enumerate(words, 1), key=lambda nw: -len(nw[1])):
                    if rest.endswith(word) or (word == "premier" and rest.endswith("unieme")):
                        return v + n
        for n, word in sorted(enumerate(words, 1), key=lambda nw: -len(nw[1])):
            if w.endswith(word):
                return n
        if w.endswith(("twentieth", "vingtieme")):
            return 20
    return None


# fetched from the fallback URL of its list (corpus-notes 2026-12-02)
KNOWN_FALLBACK = {"raw/2008/ar2008_full_en.pdf",
                  "raw/2018/ar2018_bank_en.pdf"}  # bis.org blocked the 2026-12-02 refetch


def fetch_sources(root: Path):
    """local file -> (url, fallback_url, fetch list). Later lists override earlier ones, in the
    order the corpus was built. The 2008-17 activities extracts were fetched under their
    _full_ name (download_list.csv) and renamed _bank_ on 2026-12-02."""
    order = ["manifest.csv", "download_list.csv", "download_gaps.csv", "download_gaps_wayback.csv",
             "download_gaps_2008_2017.csv", "download_french_1932_1960.csv",
             "download_fix_2018.csv"]
    src = {}
    for name in order:
        f = root / name
        if not f.exists():
            continue
        for r in csv.DictReader(open(f, encoding="utf-8")):
            path = (r.get("local_path") or r.get("file") or "").replace("\\", "/")
            url = r.get("url") or r.get("source_url") or ""
            if not path or not url:
                continue
            m = NAME.search(path)
            if name == "download_list.csv" and m and 2008 <= int(m.group(1)) <= 2017 and m.group(2) == "full":
                path = path.replace("_full_", "_bank_")
            src[path] = (url, r.get("fallback_url", ""), name)
    return src


def pdf_facts(path: Path):
    """pages, producer, creation date and the first pages' text; {} without PyMuPDF."""
    try:
        import pymupdf
    except ImportError:
        try:
            import fitz as pymupdf
        except ImportError:
            return {}
    with pymupdf.open(path, filetype="pdf") as doc:
        head = " ".join(doc[i].get_text() for i in range(min(8, doc.page_count)))
        md = doc.metadata or {}
        clean = lambda v: re.sub(r"[\x00-\x1f\x7f]", "", v or "").strip()
        return {"pages": doc.page_count, "pdf_producer": clean(md.get("producer")),
                "pdf_created": clean(md.get("creationDate")), "head": head}


def inventory(args):
    root = Path(args.out)
    src = fetch_sources(root)
    excluded = {}
    ex = root / "crosswalk" / "exclude.csv"
    if ex.exists():
        excluded = {r["file"]: r["reason"] for r in csv.DictReader(open(ex, encoding="utf-8"))}
    # previous inventory, by SHA-256: lets a run without PyMuPDF keep pages and title check
    prev = {}
    for name in ("manifest_full.csv", "manifest.csv"):  # the fuller inventory wins
        f = root / name
        if f.exists():
            for r in csv.DictReader(open(f, encoding="utf-8")):
                if r.get("sha256") and r.get("pages"):
                    prev.setdefault(r["sha256"], r)
    rows = []
    raw = root / "raw"
    files = sorted(set(raw.rglob("*.pdf")) | set(raw.rglob("*.pdf.excluded")))
    for pdf in files:
        rel = pdf.relative_to(root).as_posix()
        set_aside = pdf.name.endswith(".excluded")
        m = NAME.search(pdf.name)
        year, part, lang = (int(m.group(1)), m.group(2), m.group(3)) if m else (None, "", "")
        if set_aside and year is None:
            y = re.search(r"(?<!\d)(19[3-9]\d|20[0-2]\d)(?!\d)", rel)
            year = int(y.group(1)) if y else None
        data = pdf.read_bytes()
        sha = hashlib.sha256(data).hexdigest()
        facts = pdf_facts(pdf)
        head = facts.pop("head", "")
        old = prev.get(sha, {}) if not facts else {}
        if old:
            pg = old.get("pages", "")
            facts = {"pages": int(pg) if str(pg).isdigit() else pg, "pdf_producer": old.get("pdf_producer", ""),
                     "pdf_created": old.get("pdf_created", "")}
        url, fallback, listname = src.get(rel, ("", "", ""))
        if rel in KNOWN_FALLBACK and fallback:
            url, fallback = fallback, url
        n = ordinal_in(head) if head else None
        bis = bool(re.search(r"international\s*settlements|r[èe]glements\s*internationaux",
                             re.sub(r"(?<=\w) (?=\w)", "", head), re.I)) if head else None
        if set_aside:
            check = old.get("title_check", "") if old else ""
            if not check and head:
                check = "NOT BIS" if not bis else "set aside"
        elif not head:
            check = old.get("title_check", "") if old else ""
        elif not bis:
            check = "NOT BIS"
        elif year and year >= 2018:
            check = "ok" if re.search(rf"{year}|{year - 1}/\d\d", head) else "check year"
        elif n is None:
            check = "ordinal not read"
        else:
            check = "ok" if n == year - 1930 else f"ordinal {n} != {year - 1930}"
        status = ("excluded" if set_aside or pdf.name in excluded
                  else "ok" if check in ("ok", "ordinal not read", "") else "check")
        note = excluded.get(pdf.name, "")
        if set_aside and not note:
            note = "set aside under raw/ (not a BIS report); safe to delete"
        rows.append({
            "year": year, "ordinal": ordinal(year - 1930) if year and not set_aside else "", "part": part, "lang": lang,
            "file": rel, "bytes": len(data), "pages": facts.get("pages", ""),
            "sha256": sha,
            "pdf_producer": facts.get("pdf_producer", ""), "pdf_created": facts.get("pdf_created", ""),
            "source_url": url, "fallback_url": fallback,
            "source_kind": ("wayback" if "web.archive.org" in url else "bis.org" if url else "unknown"),
            "fetch_list": listname, "title_check": check, "status": status,
            "note": note,
        })
    cols = list(rows[0].keys())
    for stem in ("manifest", "manifest_full"):
        with open(root / f"{stem}.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=cols)
            w.writeheader()
            w.writerows(rows)
        (root / f"{stem}.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
    years_en = {r["year"] for r in rows if r["lang"] == "en" and r["part"] in ("full", "aer") and r["status"] == "ok"}
    miss = [y for y in range(1931, max(years_en) + 1) if y not in years_en]
    print(f"{len(rows)} files; English whole-report years {len(years_en)} (missing: {miss or 'none'}); "
          f"no source URL: {sum(1 for r in rows if not r['source_url'])}; "
          f"flagged: {[r['file'] for r in rows if r['status'] != 'ok']}", file=sys.stderr)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, help="corpus root (holds raw/ and the fetch lists)")
    ap.add_argument("--scrape", action="store_true", help="read bis.org listings instead of the disk")
    ap.add_argument("--inventory", action="store_true", help="(default) list every PDF on disk")
    ap.add_argument("--head", action="store_true")
    ap.add_argument("--delay", type=float, default=1.5)
    ap.add_argument("--limit", type=int, default=0, help="debug: only the first N entries")
    args = ap.parse_args()
    if args.scrape:
        scrape(args)
    else:
        inventory(args)


if __name__ == "__main__":
    main()
