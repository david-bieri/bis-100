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

## Open gaps to watch

- Segmentation of scans from TOC + running headers.
- How many crosswalk categories survive the 1930s structure.
- Codebook drift between hand-coded batches.
