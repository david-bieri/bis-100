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
- [ ] Drafting-language check 1931 (EN vs FR) — FR edition not exposed on the new site; locate first
- [x] Segmentation prototype: all 33 chapters anchored across the six files (`segment.py`; bookmarks → fonts → upper-case scan heuristic); prose/fragment tagging
- [x] First crosswalk draft from the five tables of contents (`corpus/crosswalk/crosswalk_pilot.csv`)
- [ ] Gate decision: OCR usable? crosswalk workable? language scope?

## Decisions pending from the owner

1. English only, or EN + FR for the 1931–1960s originals?
2. LLM-assisted coding in the book, or in a companion working paper?
3. Corpus end date: through AER 2026, or a fixed cut?

## Blocked

- Full-series download still needs `www.bis.org` on the org allowlist, or an owner-side script (ADR-003). Non-English scans: location unknown after the site migration.

## Next phases

See `docs/plan.md` §7.
