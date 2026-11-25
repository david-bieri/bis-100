# bis-100 — Progress

## Current status

**Phase 0 (pilot) in progress.** Repo scaffolded and pushed 2026-11-25. Six pilot PDFs acquired; manifest, OCR triage, crosswalk v0.1 and segmentation prototype done (paragraph table: 17,958 blocks, 4,331 prose). Remaining: 1931 FR check (blocked), gate decision by the owner.

## Phase 0 — Pilot (1931, 1961, 1986, 2005, 2025)

- [x] Research plan written (`docs/plan.md`)
- [x] URL regimes verified for all four eras
- [x] `fetch_pilot.py` and `ocr_triage.py` written
- [x] Pilot PDFs in `corpus/raw/<year>/` (owner's browser; bis.org blocked from Claude's shells)
- [x] Manifest with SHA-256 and page counts (`corpus/manifest.csv`)
- [x] OCR triage run: all six "usable as is" (`corpus/triage/files.csv`)
- [ ] Drafting-language check 1931 (EN vs FR) — moved to Phase 1 (French sourcing)
- [x] Segmentation prototype: all 33 chapters anchored across the six files (`segment.py`; bookmarks → fonts → upper-case scan heuristic); prose/fragment tagging
- [x] First crosswalk draft from the five tables of contents (`corpus/crosswalk/crosswalk_pilot.csv`)
- [x] Gate passed 2026-11-25: OCR usable; crosswalk workable (titles must match print); language scope set by ADR-002

## Decisions taken 2026-11-25

1. Language: English working text + French parallel text for 1931–c.1960 (ADR-002, option 1b).
2. LLM coding: companion working paper, promotable to the book (ADR-007, option 2b).
3. End date: corpus closes with the 2026 reports (ADR-008).

## Phase 1 — Acquire (started)

- [x] `build_manifest.py` scrapes `about/annual-report` + `publications/aer`, follows each page to its PDF, flags gaps/duplicates/odd slugs
- [x] `fetch_list.ps1` downloads `download_list.csv` on the owner's machine with a %PDF magic-byte check
- [ ] Run both; review `listing_report.txt` (expected: 1957–58 absent from listing, 2001 duplicated, 1932/1952 odd slugs)
- [ ] Locate French editions 1931–c.1960 (Internet Archive copies of `publ/arpdf/archive/arYYYY_fr.pdf`, else BIS Archives)
- [ ] Full OCR triage and segmentation over the series

## Blocked

- Full-series download still needs `www.bis.org` on the org allowlist, or an owner-side script (ADR-003). Non-English scans: location unknown after the site migration.

## Next phases

See `docs/plan.md` §7.
