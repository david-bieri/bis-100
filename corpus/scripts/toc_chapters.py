#!/usr/bin/env python3
"""Derive the chapter list of every BIS Annual Report PDF in the corpus, with PDF page spans.

Two sources, tried in order:
  bookmark   born-digital files (1997-): the PDF outline. The shallowest outline level with
             at least three entries is taken as the chapter level (2019, 2022-24 Annual Reports
             wrap everything in one root bookmark, so their chapters sit at level 2).
  toc        scans (1931-1996): the printed table of contents ("TABLE OF CONTENTS" /
             "TABLE DES MATIERES"). Entries are lines that open with a Roman numeral or a
             known unnumbered heading (Introduction, Conclusion, Annexes, ...) and close with a
             printed page number. Printed pages are mapped to PDF pages with the file's page
             offset, read from the running page numbers ("- 23 -") at the top or bottom of
             body pages. Each anchor is then checked against the page text (the chapter
             title's letters, spacing ignored, within +/-2 pages); a failed check falls back to
             a heading search from the previous anchor.

Every chapter gets first_page/last_page (PDF, 1-based), the printed page, the method and a
`check` column: ok (title found on the anchor page), shifted (found within +/-2 pages and moved
there), offset-only (page from the offset, title not found), search (title found by heading
search), or missing. `kind` separates report text from back matter:
  body | annex  (annexes, balance sheet, financial statements, organisation charts, lists)

Files listed in <root>/crosswalk/exclude.csv are skipped.
Writes <root>/crosswalk/chapters_auto.csv and prints a per-file summary.
Usage:  python toc_chapters.py --root corpus [--files ar1955_full_en.pdf ...]
"""
import argparse
import collections
import csv
import re
from pathlib import Path

import pymupdf

pymupdf.TOOLS.mupdf_display_errors(False)

NAME = re.compile(r"ar(\d{4})_([a-z]+)_([a-z]{2})\.pdf$")
ROMAN = r"(?:[IVXL]{1,6}|VIM|VII I|Vlll|Vll|Vl|lI|II I)"
ENTRY = re.compile(rf"^\s*(?:(?:Part|PART|Partie|PARTIE)\s*)?({ROMAN})\s*[.,:;\-—–]\s*(.*)$")
PART = re.compile(r"^\s*(?:Part|PART|Partie|PARTIE)\s*([IVX1l]{1,4}|i{1,3})\s*[.,:;\-—–]\s*(\S.*)$")
STOP = re.compile(r"^\s*(list of (graphs|charts|tables)|graphs|charts|tables|liste des graphiques|graphiques|tableaux)\b", re.I)
UNNUMBERED = re.compile(
    r"^\s*(Introduct\w*|Introductory|Letter of transmittal|Lettre de transmission|Conclusions?|"
    r"Concluding remarks|Annex(?:es)?|ANNEX(?:ES)?|A\s*N\s*N\s*E\s*X\s*E\s*S|Annexe?s?|"
    r"Balance [Ss]heet|Bilan|Organisation|Board of Directors|Conseil d'administration|"
    r"Activities of the Bank|Activit[ée]s de la Banque|Financial statements|Etats financiers|"
    r"Report of the auditors|Rapport des commissaires|Glossary|List of graphs|Liste des graphiques)\b(.*)$"
)
TOC_HEAD = re.compile(r"t\s*a\s*b\s*l\s*e\s*(o\s*f\s*c\s*o\s*n\s*t\s*e\s*n\s*t\s*s|d\s*e\s*s\s*m\s*a\s*t\s*i\s*[eè]\s*r\s*e\s*s)", re.I)
PAGE_TOKEN = re.compile(r"^[\s.•·„',:;\-—–_]*([0-9ilIoOßJ]{1,3})[\s.•·„',:;\-—–_]*$")
TRAILING_PAGE = re.compile(r"^(.*?[^\d\-—–])[\s.•·„',:;_]{1,}([0-9]{1,3})\s*$")
BACK = re.compile(r"annex|balance sheet|bilan|financial statement|etats financiers|états financiers|"
                  r"auditor|commissaires|profit and loss|organisation chart|board of directors|"
                  r"conseil d.administration|glossary|abbreviations|list of graphs|liste des|"
                  r"members of the|management of the bank|direction de la banque|"
                  r"governance and organisation|financial results|annual report \d{4}/\d{2}$", re.I)
OCR_DIGIT = str.maketrans({"i": "1", "l": "1", "I": "1", "o": "0", "O": "0", "ß": "3", "J": "5"})


VOCAB = set("""a an and the of in on for to with from by at as or its their this that is are
was were be been into over under after before during between against without within
introduction introductory conclusion conclusions annex annexes balance sheet profit loss
account accounts bank banks banking central international settlements settlement monetary
money credit capital markets market foreign trade exchange exchanges rates rate gold
production reserves reserve prices price production world economic economy economies
developments development policy policies problems problem current activities activity
financial finance european payments union agreement fund funds dollar sterling system
domestic recovery inflation interest movements movement survey situation output demand
countries country industrial western eastern europe united states kingdom crisis
deposits investments net profits share trustee agency functions short term long term
general business position war post sidelights economy review regulation supervision
institutions agencies cooperation co operation operation operations mark franc
balances growth stability instability equilibrium adjustment tendencies trends
recent year years period changes change policy issues scope commodity commodities
monetary reserves liquidity board directors management organisation""".split())


def despace(t: str) -> str:
    """Rejoin letter-spaced OCR runs ("F o r e i g n T r a d e" -> "Foreign Trade")."""
    def seg(run: str) -> str:
        s = run.replace(" ", "")
        low = s.lower()
        best = [(0, [])] + [None] * len(s)
        for i in range(1, len(s) + 1):
            for j in range(max(0, i - 16), i):
                if best[j] is None:
                    continue
                w = low[j:i]
                cost = best[j][0] + (1 if w in VOCAB else (len(w) * 3 if len(w) > 1 else 6))
                if best[i] is None or cost < best[i][0]:
                    best[i] = (cost, best[j][1] + [s[j:i]])
        return " ".join(best[-1][1])
    toks = t.split()
    if len(toks) >= 4 and sum(len(x) for x in toks) / len(toks) < 3.6 and re.search(r"[a-z]", t):
        # mixed letter-spacing ("The For mati on and Use"): re-segment each alphabetic stretch
        return re.sub(r"[A-Za-z][A-Za-z ]+[A-Za-z]", lambda m: seg(m.group(0)), t)
    return re.sub(r"(?:\b\w\b ){2,}\b\w\b", lambda m: seg(m.group(0)), t)


def grow_vocab(pdfs, limit=12):
    """Add the words of a few born-digital reports to VOCAB, so despace() knows the house vocabulary."""
    n = 0
    for p in pdfs:
        if n >= limit:
            break
        with pymupdf.open(p) as doc:
            if len(doc.get_toc()) < 3:
                continue
            for page in doc:
                VOCAB.update(w.lower() for w in re.findall(r"[A-Za-z]{2,}", page.get_text()))
        n += 1


def letters(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def roman_fix(r: str) -> str:
    r = r.replace(" ", "").replace("l", "I").replace("M", "II")  # VIM -> VIII (OCR)
    return "I" if r == "1" else r


def as_page(tok: str):
    t = tok.translate(OCR_DIGIT)
    return int(t) if t.isdigit() else None


# ---------------------------------------------------------------- page offset (scans)
def printed_number(page):
    """Running page number printed at the top or bottom band of a page, or None."""
    h = page.rect.height
    for x0, y0, x1, y1, text, *_ in page.get_text("blocks"):
        if y0 < 0.12 * h or y1 > 0.90 * h:
            t = " ".join(text.split())
            m = re.fullmatch(r"[\s\-—–•·.]*(\d{1,3})[\s\-—–•·.]*", t)
            if m:
                return int(m.group(1))
    return None


def page_offset(doc):
    """Mode of (pdf_page - printed_page) over pages with a running number."""
    c = collections.Counter()
    for i in range(doc.page_count):
        n = printed_number(doc[i])
        if n is not None and n > 0:
            c[(i + 1) - n] += 1
    if not c:
        return None, 0
    off, votes = c.most_common(1)[0]
    return off, votes


# ---------------------------------------------------------------- printed TOC (scans)
def toc_pages(doc, max_scan=12):
    start = None
    for i in range(min(max_scan, doc.page_count)):
        if TOC_HEAD.search(doc[i].get_text()[:600]):
            start = i
            break
    if start is None:
        return []
    pages = [start]
    # continuation pages: a TOC page carries many "(p. NN)" refs or a "Page" column head
    for j in range(start + 1, min(start + 6, doc.page_count)):
        t = doc[j].get_text()
        refs = len(re.findall(r"\(p\.\s*\w+\)", t))
        head = t.strip()[:40].lower()
        entries = sum(1 for l in t.splitlines() if ENTRY.match(l) or UNNUMBERED.match(l))
        if refs >= 3 or head.startswith("page") or (entries >= 2 and len(t) < 2500):
            pages.append(j)
        else:
            break
    return pages


CONNECTOR = re.compile(r"(\b(and|of|the|in|on|for|to|with|et|de|des|du|la|le|les|en)|[,:;\-—–&])\s*$", re.I)


def clean_title(t: str) -> str:
    t = re.sub(r"(\s?[.•„·])(\s?[.•„·])+", " ", t)
    t = re.sub(r"\s+", " ", t).strip(" .:;,—-•'")
    return despace(t)


def norm_line(l: str) -> str:
    """Undo letter-spacing in a TOC line: "I I I . I n t e r n a t i o n a l" -> "III. International"."""
    l = re.sub(r"^((?:[IVXL] ){1,5}[IVXL])\s*([.,])", lambda m: m.group(1).replace(" ", "") + m.group(2), l)
    return despace(l)


def parse_toc(doc, pages):
    """Return [(chapter_no, title, printed_page, is_part)] from the printed table of contents.

    Numbered mode (Roman-numeral chapters present): an entry is a line opening with a numeral,
    "Part N" or a known unnumbered heading; its page is the first page number that follows
    before the next entry (for wartime reports whose chapter line carries no number, that is
    the page of its first section). Summary lines "(p. NN)" and section lines are skipped.
    Parsing stops after the first annex-type entry or at a list of graphs/tables.
    Flat mode (1945-46: no numerals): every line closed by a page number is an entry."""
    lines = []
    for p in pages:
        lines += [l.strip() for l in doc[p].get_text().splitlines()]
    lines = [norm_line(l) for l in lines]
    lines = [l for l in lines if l and not TOC_HEAD.search(l) and l.lower() not in ("page", "pages")]
    numbered = sum(1 for l in lines if ENTRY.match(l) or PART.match(l)) >= 3
    entries, cur = [], None

    def close(page):
        nonlocal cur
        if cur is not None:
            if cur["page"] is None:
                cur["page"] = page
            entries.append(cur)
            cur = None

    if not numbered:
        buf = ""
        for l in lines:
            if len(re.findall(r"[A-Za-z]", l)) < 3 and not PAGE_TOKEN.match(l):
                continue
            if l.startswith("(") or "(p." in l or "(pp." in l or re.match(r"^[a-z]", l):
                buf = ""
                continue
            pm = PAGE_TOKEN.match(l)
            tm = TRAILING_PAGE.match(l)
            if pm and buf:
                entries.append({"no": "", "title": buf, "page": as_page(pm.group(1)), "part": False})
                buf = ""
            elif tm and len(tm.group(1).strip(" .")) > 3:
                entries.append({"no": "", "title": (buf + " " + tm.group(1)).strip(), "page": int(tm.group(2)), "part": False})
                buf = ""
            elif not pm:
                buf = (buf + " " + l).strip() if buf and CONNECTOR.search(buf) else l
            if entries and BACK.search(entries[-1]["title"]):
                break
    else:
        open_title = False  # still collecting the current entry's title
        for l in lines:
            if STOP.match(l) and entries:
                break
            if "(p." in l or "(pp." in l or "(fil" in l:
                m = u = None
                if cur is not None:
                    open_title = False
                continue
            m = PART.match(l)
            part = bool(m)
            m = m or ENTRY.match(l)
            u = UNNUMBERED.match(l) if not m else None
            if m or u:
                if cur is not None:
                    close(None)
                if entries and BACK.search(entries[-1]["title"]):
                    break
                no = ("Part " if part else "") + (roman_fix(m.group(1).upper().replace("1", "I")) if m else "")
                title = (m.group(2) if m else (u.group(1) + u.group(2))).strip()
                tm = TRAILING_PAGE.match(title)
                if tm and len(tm.group(1).strip(" .")) > 3:
                    cur = {"no": no, "title": tm.group(1), "page": int(tm.group(2)), "part": part}
                    close(None)
                    open_title = False
                else:
                    cur = {"no": no, "title": title, "page": None, "part": part}
                    open_title = True
                continue
            if cur is None:
                continue
            pm = PAGE_TOKEN.match(l)
            if pm:
                if cur["page"] is None:
                    cur["page"] = as_page(pm.group(1))
                open_title = False
                continue
            if l.startswith("(") or "(p." in l or "(pp." in l:
                open_title = False
                continue
            tm = TRAILING_PAGE.match(l)
            sub = re.match(r"^[\W]*(\(?[a-z0-9]\)|\d+\.)", l)
            if open_title and not sub and not tm and cur["page"] is None:
                cur["title"] += " " + l                 # wrapped title line ("Targets and Operating")
                continue
            if open_title and not sub and (CONNECTOR.search(cur["title"]) or re.match(r"^[a-z]", l)):
                if tm:
                    cur["title"] += " " + tm.group(1)
                    cur["page"] = cur["page"] or int(tm.group(2))
                    open_title = False
                else:
                    cur["title"] += " " + l
                continue
            open_title = False
            if tm and cur["page"] is None:          # first section line: its page opens the chapter
                cur["page"] = int(tm.group(2))
        if cur is not None:
            close(None)
    if not numbered:
        # 1945-46 list sections too; chapters are set in Title Case, sections in sentence case
        def title_case(t):
            words = [w for w in re.findall(r"[A-Za-z][A-Za-z'.-]+", t)[1:] if len(w) > 3]
            return not words or sum(w[0].isupper() for w in words) / len(words) >= 0.5
        entries = [e for e in entries if title_case(e["title"]) or BACK.search(e["title"])]
    out = []
    for e in entries:
        t = clean_title(e["title"])
        if STOP.match(t):
            continue
        out.append((e["no"], t if letters(t) else "", e["page"], e.get("part", False)))
    return out


def title_on_page(doc, idx, title):
    if idx is None or idx < 0 or idx >= doc.page_count:
        return False
    key = letters(re.sub(r"^(introductory|introduction)\b.*", "introduct", title, flags=re.I))[:24]
    if len(key) < 5:
        return False
    head = letters(" ".join(doc[idx].get_text().splitlines()[:25]))
    return key in head


def is_list_page(page) -> bool:
    """A contents / list-of-graphs page: opens with "Page" or is mostly lines ending in page numbers."""
    lines = [l.strip() for l in page.get_text().splitlines() if l.strip()]
    if not lines:
        return False
    if lines[0].lower() in ("page", "pages") or TOC_HEAD.search(" ".join(lines[:3])):
        return True
    nums = sum(1 for l in lines if re.fullmatch(r"[\d\s.]{1,6}", l) or re.search(r"\.\s*\.\s*\d{1,3}$", l))
    return nums >= 8 and nums / len(lines) > 0.25


def top_heading(doc, idx):
    """First substantial line at the top of a page: used to name a chapter the TOC left untitled."""
    for l in doc[idx].get_text().splitlines()[:8]:
        l = despace(l.strip())
        if len(letters(l)) > 6 and not re.fullmatch(r"[\s\-—–\d]+", l):
            return l.strip(" .")
    return ""


def heading_search(doc, title, lo, hi):
    """First page in [lo, hi) whose top lines carry the title (24 letters, then 12 for annexes)."""
    full = letters(title)
    keys = [full[:24]] + ([full[:12]] if BACK.search(title) and len(full) > 12 else [])
    for key in keys:
        if len(key) < 6:
            continue
        for i in range(max(lo, 0), min(hi, doc.page_count)):
            top = " ".join(doc[i].get_text().splitlines()[:16])
            if key in letters(top):
                return i
    return None


def chapters_from_toc(doc):
    pages = toc_pages(doc)
    if not pages:
        # 1931: a letter with no contents page. One body block from the first page, then the annexes.
        ann = heading_search(doc, "Annexes", 2, doc.page_count) or heading_search(doc, "Annexe", 2, doc.page_count)
        rows = [{"no": "", "title": "Report (no table of contents)", "printed": "", "idx": 0, "check": "no-toc"}]
        if ann is not None:
            rows.append({"no": "", "title": "Annexes", "printed": "", "idx": ann, "check": "search"})
        return rows, "no-toc: whole report as one block", None
    entries = parse_toc(doc, pages)
    off, votes = page_offset(doc)
    body_start = pages[-1] + 1
    rows = []
    # printed pages must rise through the TOC; a page lower than its predecessor is an OCR slip
    clean, hi_seen = [], 0
    for no, title, printed, is_part in entries:
        nonmono = printed is not None and printed < hi_seen and not BACK.search(title)
        if printed is not None and not nonmono:
            hi_seen = max(hi_seen, printed)
        clean.append((no, title, printed, is_part, nonmono))
    entries = clean
    # pass 1: anchors from printed pages + offset, verified against the page text
    for no, title, printed, is_part, nonmono in entries:
        if printed is None and letters(title).startswith(("introduct", "letteroftransmittal")) and not rows:
            printed = 1  # unpaged Introduction opens the body
        idx, check = None, "missing"
        if printed is not None and off is not None:
            guess = printed + off - 1
            if title and guess >= body_start and title_on_page(doc, guess, title):
                idx, check = guess, "ok"
            else:
                for d in (1, -1, 2, -2):
                    if title and guess + d >= body_start and title_on_page(doc, guess + d, title):
                        idx, check = guess + d, "shifted"
                        break
                if idx is None and body_start <= guess < doc.page_count and not nonmono:
                    idx, check = guess, "offset-only"
                    while idx < body_start + 12 and is_list_page(doc[idx]) and idx - guess < 4:
                        idx += 1  # front-matter lists ran on past the contents pages
                    if idx != guess:
                        check = "offset-past-lists"
        rows.append({"no": no, "title": title, "printed": printed if printed is not None else "",
                     "idx": idx, "check": check, "part": is_part})
    # pass 2: entries without an anchor: heading search between the neighbouring anchors
    for k, r in enumerate(rows):
        if r["idx"] is not None:
            continue
        lo = max([x["idx"] for x in rows[:k] if x["idx"] is not None] + [body_start - 1]) + 1
        hi = min([x["idx"] for x in rows[k + 1:] if x["idx"] is not None] + [doc.page_count])
        s = heading_search(doc, r["title"], lo, hi) if r["title"] else None
        if s is not None:
            r["idx"], r["check"] = s, "search"
        elif k == 0 and lo < hi:
            r["idx"], r["check"] = lo, "gap-fill"
    # items listed under an ANNEXES heading belong to that one back-matter block
    for k, r in enumerate(rows):
        if letters(r["title"]).startswith("annex") and r["idx"] is not None:
            rows = rows[:k + 1]
            break
    rows = [r for r in rows if r["title"] or r["idx"] is not None]
    # untitled TOC entries (OCR lost the title): name them from the anchor page
    for r in rows:
        if not r["title"] and r["idx"] is not None:
            r["title"], r["check"] = top_heading(doc, r["idx"]), r["check"] + "+title-from-page"
    # order check: anchors must not run backwards
    prev = -1
    for r in rows:
        if r["idx"] is not None:
            if r["idx"] < prev:
                r["check"] += "-backwards"
            prev = max(prev, r["idx"])
    # a "Part II" header that opens on the same page as its first chapter carries no text
    rows = [r for k, r in enumerate(rows)
            if not (r.get("part") and k + 1 < len(rows) and r["idx"] is not None
                    and rows[k + 1]["idx"] == r["idx"])]
    return rows, f"toc p.{pages[0] + 1}-{pages[-1] + 1}, offset {off} ({votes} pages)", off


# ---------------------------------------------------------------- bookmarks (born-digital)
def chapters_from_bookmarks(doc):
    """Chapters from the PDF outline. Unresolved entries (page -1, e.g. 2011 chapters II and IV)
    take the first page of their children, moved back a page if the title sits there. A long
    non-annex entry (> 40 pages) with at least two children is replaced by its children, so the
    activities narrative of the extracts is not one block."""
    toc = doc.get_toc(simple=True)
    if len(toc) < 3:
        return [], "no-bookmarks"
    n = len(toc)
    eff = []
    for i, (lvl, title, pg) in enumerate(toc):
        if pg < 1:
            kids = []
            for j in range(i + 1, n):
                if toc[j][0] <= lvl:
                    break
                if toc[j][2] >= 1:
                    kids.append(toc[j][2])
            pg = min(kids) if kids else -1
            if pg > 1 and title_on_page(doc, pg - 2, title):
                pg -= 1
        eff.append(pg)
    by_level = collections.Counter(l for l, *_ in toc)
    level = next((l for l in sorted(by_level) if by_level[l] >= 3), None)
    if level is None:
        return [], "no-bookmarks"

    def children(i):
        lvl = toc[i][0]
        out = []
        for j in range(i + 1, n):
            if toc[j][0] <= lvl:
                break
            if toc[j][0] == lvl + 1 and eff[j] >= 1:
                out.append(j)
        return out

    def ancestors(i):
        out, lvl = [], toc[i][0]
        for j in range(i - 1, -1, -1):
            if toc[j][0] < lvl:
                out.append(j)
                lvl = toc[j][0]
        return out[::-1]   # outermost first

    picked = [i for i in range(n) if toc[i][0] == level and eff[i] >= 1]
    # several roots (2018 extract: "Annual Report" and "Financial statements"): entries under an
    # annex-type root collapse into that root, and a root that opens before its first child keeps
    # its opening pages (title, foreword, contents) as their own block
    roots = [i for i in range(n) if toc[i][0] == 1 and eff[i] >= 1]
    if level > 1 and len(roots) >= 2 and any(kind_of(" ".join(toc[i][1].split())) == "annex" for i in roots):
        new = []
        for i in picked:
            anc = [a for a in ancestors(i) if eff[a] >= 1]
            top_annex = next((a for a in anc if kind_of(" ".join(toc[a][1].split())) == "annex"), None)
            j = top_annex if top_annex is not None else i
            if top_annex is None and anc and eff[anc[0]] < eff[i] and anc[0] not in new:
                new.append(anc[0])
            if j not in new:
                new.append(j)
        picked = new
    for _ in range(2):  # expand long blocks, at most two levels down
        starts = sorted(eff[i] for i in picked)
        new = []
        for i in picked:
            nxt = [p for p in starts if p > eff[i]]
            span = (nxt[0] if nxt else doc.page_count + 1) - eff[i]
            kids = children(i)
            t = " ".join(toc[i][1].split())
            numbered = re.match(r"^((Chapter\s+)?[IVX]{1,5}|\d{1,2})\s*[.:–-]?\s+\S", t)
            title_block = re.search(r"annual report", t, re.I) and span > 3
            if not numbered and len(kids) >= 2 and ((span > 40 and kind_of(t) == "body") or title_block):
                if eff[kids[0]] > eff[i]:
                    new.append(i)          # keep the parent's opening pages as their own block
                new += kids
            else:
                new.append(i)
        picked = new
    rows = []
    for i in picked:
        t = " ".join(toc[i][1].split())
        m = re.match(r"^((?:Chapter\s+)?[IVX]{1,5}|\d{1,2})\s*[.:–-]?\s+(.*)$", t)
        no, t2 = (m.group(1), m.group(2)) if m and len(m.group(2)) > 3 else ("", t)
        rows.append({"no": no, "title": t2, "printed": "", "idx": eff[i] - 1,
                     "check": "ok" if toc[i][2] >= 1 else "ok-child-page"})
    rows.sort(key=lambda r: r["idx"])
    for k, r in enumerate(list(rows)):
        if kind_of(r["title"]) != "front":
            continue
        end = rows[k + 1]["idx"] if k + 1 < len(rows) else doc.page_count
        for pno in range(r["idx"] + 1, end):
            head = " ".join(doc[pno].get_text().split()[:6])
            m = re.match(r"^(Foreword( by the [A-Z][\w ]*?(General Manager|Chair(man)?|President))?|Introduction|Overview)\b", head)
            if m and not any(x["idx"] == pno for x in rows):
                rows.append({"no": "", "title": m.group(0), "printed": "", "idx": pno, "check": "ok-heading"})
                break
    rows.sort(key=lambda r: r["idx"])
    first_body = next((r["idx"] for r in rows if kind_of(r["title"]) == "body"), 0)
    rows = [r for r in rows if not (kind_of(r["title"]) == "front" and r["idx"] > first_body)]
    seen, uniq = set(), []
    for r in rows:
        k = (r["idx"], letters(r["title"]))
        if k not in seen:
            seen.add(k)
            uniq.append(r)
    return uniq, f"bookmarks level {level} ({len(uniq)} of {len(toc)})"


FRONT = re.compile(r"^(table of )?contents?$|^graphs?$|^tables$|^list of graphs|^conventions|abbreviations|"
                   r"^\d+(st|nd|rd|th) annual report|^annual (economic )?report( \d{4}(/\d{2,4})?)?$|"
                   r"^bis annual report|^annual report \d{4}/\d{2}", re.I)
ANNEX = re.compile(r"financial statements|etats financiers|états financiers|balance sheet|^bilan|auditor|"
                   r"commissaires|profit and loss|board of directors|conseil d.administration|senior officials|"
                   r"^(bis )?management( of the bis)?$|member central banks|graphical summary|statistical annex|"
                   r"^annex|^annexes|organisation chart|changes in the board|endnotes|notes to graphs|"
                   r"^references$|^appendix|acknowledgements", re.I)


def kind_of(title):
    """front (contents, lists, title pages) | annex (statements, lists of officials) | body."""
    t = title.strip()
    if FRONT.search(t):
        return "front"
    if ANNEX.search(t):
        return "annex"
    return "body"


def process(pdf: Path):
    m = NAME.search(pdf.name)
    year, part, lang = m.group(1), m.group(2), m.group(3)
    with pymupdf.open(pdf) as doc:
        rows, how = chapters_from_bookmarks(doc)
        method = "bookmark"
        if not rows:
            rows, how, _ = chapters_from_toc(doc)
            method = "toc"
        # spans: chapter i runs to the page before the next located chapter
        located = sorted({r["idx"] for r in rows if r["idx"] is not None})
        out = []
        for n, r in enumerate(rows, 1):
            first = r["idx"]
            if first is None:
                last = None
            else:
                nxt = [x for x in located if x > first]
                last = (nxt[0] - 1) if nxt else doc.page_count - 1
            out.append({
                "year": year, "part": part, "lang": lang, "file": pdf.name, "seq": n,
                "chapter_no": r["no"], "chapter_title": r["title"],
                "kind": "annex" if (re.search(r"organisation of the bis as at", r["title"], re.I)
                                    and first is not None and last - first < 2) else kind_of(r["title"]),
                "printed_page": r["printed"],
                "first_page": "" if first is None else first + 1,
                "last_page": "" if last is None else last + 1,
                "pages": "" if first is None else last - first + 1,
                "method": method, "check": r["check"],
            })
        return out, how, doc.page_count


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--files", nargs="*")
    args = ap.parse_args()
    root = Path(args.root)
    pdfs = sorted((root / "raw").rglob("*.pdf"))
    if args.files:
        pdfs = [p for p in pdfs if p.name in args.files]
    excl = root / "crosswalk" / "exclude.csv"
    if excl.exists():
        skip = {r["file"]: r["reason"] for r in csv.DictReader(open(excl, encoding="utf-8"))}
        for p in [p for p in pdfs if p.name in skip]:
            print(f"{p.name:22s} SKIPPED: {skip[p.name]}")
        pdfs = [p for p in pdfs if p.name not in skip]
    grow_vocab([p for p in sorted((root / "raw").rglob("*_full_en.pdf")) if p.name >= "ar1997"])
    allrows = []
    for pdf in pdfs:
        rows, how, n = process(pdf)
        allrows += rows
        checks = collections.Counter(r["check"] for r in rows)
        print(f"{pdf.name:22s} {n:4d}pp {len(rows):3d} ch  {how:42s} {dict(checks)}")
    out = root / "crosswalk" / "chapters_auto.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(allrows[0].keys()))
        w.writeheader()
        w.writerows(allrows)


if __name__ == "__main__":
    main()
