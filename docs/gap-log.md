# BIS corpus pilot — gap log (for the skill-builder gap test)

Mirror of the Claude project doc `bis-pilot-gap-log.md`; the project copy is canonical until the repo takes over.

Format: `date · phase · what happened · what the skill should encode`.

## Entries

- 2026-11-25 · acquire · Cloud workspace cannot reach bis.org (egress allowlist). → *Skill: institutional sites are usually off the allowlist; plan the fetch route before writing a downloader.*
- 2026-11-25 · acquire · Test command refused for putting the owner's e-mail in a User-Agent. → *Skill: generic client name in UA; ask before sending a real contact address.*
- 2026-11-25 · acquire · Folder access cannot be requested by Claude; owner adds the folder via the desktop app. → *Skill: step 1 is "confirm a connected folder exists"; name the target repo folder.*
- 2026-11-25 · acquire · Device shell is behind the same allowlist. Routes: owner downloads in browser, or org owner allowlists `www.bis.org`. → *Skill: offer both routes with a ready URL list; allowlist is the only scalable route.*
- 2026-11-25 · acquire · URL regimes reverse-engineered; first guess for 2018+ was wrong (correct: `publications/aer-YYYY.pdf`, `publications/annual-report-YYYY.pdf`). Modern listing pages serve only the activities extract for pre-2018 years. → *Skill: `references/url-patterns.md` per institution; verify one URL per regime before writing the manifest.*
- 2026-11-25 · acquire · Pre-1997 scans "scanned but searchable": OCR layer of unknown quality. → *Skill: ship per-page triage and gate re-OCR on its verdicts.*
- 2026-11-25 · structure · Workspace lacked PyMuPDF; Tesseract 5 present (eng, fra, deu). → *Skill: toolchain check as step 0.*
- 2026-11-25 · repo · Repo had to be scaffolded to the owner's house conventions (CLAUDE.md, README, PROGRESS, DECISIONS, SESSION_NOTES) before any corpus work. → *Skill: `serial-corpus` ships a repo template with these files and the corpus layout; `core:session-handover` owns SESSION_NOTES.*

- 2026-11-25 · acquire · Second URL correction: for 1997–2017 the legacy `publ/arpdf/arYYYYe.pdf` redirects to an HTML page; the full report is `publications/aer-YYYY.pdf` (2005: 233 pp) and `publications/annual-report-YYYY.pdf` is the 71-page activities extract. PowerShell's `Invoke-WebRequest` loop stopped at the first 404 without try/catch. → *Skill: HEAD-check with redirects followed, accept only final `application/pdf`; browser-side download snippets must be per-URL fault-tolerant and print ok/FAIL per file.*

- 2026-11-25 · acquire · Third URL correction: the whole `publ/arpdf/archive/` tree is gone; search engines and WebFetch still return the dead paths (stale index/cache), so "URL verified by search" is not verification. The listing page `about/annual-report` carries the real per-year slug, which for 1931 is `202609-guidelines-bis-1st-annual-report`. → *Skill: build the manifest from the institution's own listing page, never from templated or search-indexed URLs; verify with a HEAD from the same network that will download.*
- 2026-11-25 · acquire · Server filenames are semantically wrong for this corpus (`aer-2005.pdf` is the full report). Had to be asked by the owner what the naming convention was. → *Skill: state the canonical naming rule (`<series><year>_<part>_<lang>`) in step 1 and keep server names in the manifest only.*
- 2026-11-25 · structure · Scans from the 2005 digitisation batch carry good OCR; the crude dictionary-hit score (0.37–0.49 across scans and born-digital alike) could not distinguish them from clean text, so it is a floor detector, not a quality ranking. Letter-spaced headings need a collapse regex before heading detection. → *Skill: keep the triage as a gate (text-less / noisy pages), and add the heading-collapse regex to the segmentation step.*

- 2026-11-25 · structure · Scan headings are letter-spaced and broken across lines; line-wise matching and a letter-spacing regex both failed. What works: compare letters only (all spacing stripped) against the upper-case characters in the page head. → *Skill: ship this matcher; never match scan headings line by line.*
- 2026-11-25 · structure · Chapter titles recur in running text and in the list of tables; a text-only detector mis-anchored 2005 chapters I/II and V/VI. Born-digital PDFs carry bookmarks that settle this exactly — check `doc.get_toc()` first. → *Skill: detector order bookmarks → font size → scan heuristic; anchors must be monotone in page order.*
- 2026-11-25 · structure · Crosswalk titles must match the printed heading, not the TOC paraphrase ("Money and Credit" vs printed "Money, Credit and Capital Markets"); the first segmentation pass is also the crosswalk's proof-read. → *Skill: a MISSING anchor is first a crosswalk-title error, then a detector error.*
- 2026-11-25 · structure · PyMuPDF blocks over-fragment (median 5 words): tables and chart labels. Tagging prose vs fragment by length, letter share and punctuation gives ~75 % prose-word yield on full reports. → *Skill: tag, don't drop; tables are data for the institutional layer.*
- 2026-11-25 · structure · Modern Annual Report (2025) bookmarks number sections "1 –", "2 –" while the crosswalk used titles; the AER's untitled front essay ("At a crossroads…", p. 11) precedes Chapter I and is not in the crosswalk yet. → *Skill: harvest the bookmark outline into the crosswalk draft automatically for born-digital years.*

## Open gaps to watch

- Segmentation of scans from TOC + running headers.
- How many crosswalk categories survive the 1930s structure.
- Codebook drift between hand-coded batches.
- 2026-12-02 · acquire · Full run left 13 years missing. Three causes: (a) a page-count threshold flagged the short early reports (1932–36, 1946; 68–96 pp) as extracts, though page counts grow smoothly from 36 pp (1931) to 126 pp (1937); (b) for 2002–04 and 2006–07 the annual-report listing only links the activities extract; the full report sits at `publications/aer-YYYY.pdf` (verified 2002, 2004, 2007); (c) 1957–58 are absent from the new CMS, but the retired path `publ/arpdf/archive/ar1957_en.pdf` still serves the file (verified 2026-12-02). → *Skill: never classify extract vs full by page count alone; for each year check the `aer-YYYY` slug too; try retired archive paths before declaring a year lost.*
- 2026-12-02 · acquire · My `-List` parameter was `[string]$List`, and the script then assigned the CSV rows to `$list`. PowerShell variable names ignore case, so the string type turned the rows into one string and the loop did nothing ("0 downloaded, 0 failed"). Fixed: `-ListPath`, rows in `$rows`, row count printed first. → *Skill: in PowerShell never reuse a parameter name with different case; print the row count before a fetch loop.*
- 2026-12-02 · acquire · After the CMS migration the retired archive paths 404 for all years, and two years (1957–58) exist only there. A web-fetch tool returned 200 for one of them from its cache, which misled the plan. → *Skill: verify a URL from the machine that will download it; keep a Wayback `id_` fallback column in the download list from the start.*
- 2026-12-02 · verify · A per-year presence check passed 96/96 while ten years (2008–17) held only the 100-page activities extract; the scraper's "skip-extract" rule had picked the wrong file of the pair for those years. → *Skill: completeness means every part per unit, not one file per unit; read each file's first page, and flag a step change in page count across a run of years, not only single-year dips.*
