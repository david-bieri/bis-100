# bis-100 — Session notes

## 2026-11-25 (later) — Pilot pipeline end to end

**Done:** six pilot PDFs acquired (owner's browser; bis.org migrated its archive — slugs now scraped from `about/annual-report`), canonical naming (ADR-006), manifest with SHA-256, OCR triage (all usable; 2005 digitisation batch), crosswalk v0.1, `segment.py` with bookmarks → fonts → scan heuristic, paragraph table with prose/fragment tags, first category word shares. Repo pushed to `david-bieri/bis-100`.

**Blocked:** 1931 French edition not exposed on the migrated site (drafting-language check). Full-series fetch needs `www.bis.org` allowlisted or an owner-side download loop driven by the scraped slug list.

**Gate decision for the owner (PROGRESS.md):** OCR usable — yes; crosswalk workable — yes, with the title-must-match-print rule; language scope — pending the FR check.

**Next session:** (1) owner's gate call and the three pending decisions; (2) `build_manifest.py` that scrapes the listing page for all 96 slugs; (3) harvest born-digital bookmark outlines into the crosswalk for 1997–2026; (4) prose-only and page-share versions of the layer-A shares; (5) start the Intro/Conclusion codebook (layer D) on the five pilot pairs.

## 2026-11-25 — Repo created; pilot scaffolded

**Done:** research plan (`docs/plan.md`), whiteboard of the plan (link in the Claude project), repo scaffold, `fetch_pilot.py` (URL regimes verified), `ocr_triage.py`, gap log started.

**Blocked:** bis.org unreachable from both Claude shells. Owner to download six pilot PDFs into `corpus/raw/<year>/` (URLs in README) or get the host allowlisted.

**Next session:** stage pilot PDFs → manifest → triage → 1931 EN/FR check → segmentation prototype on 2005 and 1961 → first crosswalk draft → gate decision.

**Skill candidates (logged in bieri-ai manifests under research):** `cand-research-serial-corpus`, `cand-research-llm-content-coding`, `cand-research-diachronic-text-analysis`; all `seen: 1`, `next_expected: bis-100`.
