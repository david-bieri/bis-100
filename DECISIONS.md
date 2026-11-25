# bis-100 — Decision records

## ADR-001 — Raw PDFs and derived text are not committed
**Status:** Accepted (2026-11-25)
**Decision:** `corpus/raw/` and `corpus/text/` are gitignored. The manifest (URL + SHA-256) is committed and is sufficient to rebuild them.
**Rationale:** Size (tens of GB across languages) and BIS copyright: the Bank permits brief excerpts with citation, not redistribution of full texts. Aggregates and figures are publishable; the corpus itself stays private.

## ADR-002 — English is the working text; French parallel text for the early decades
**Status:** Accepted (2026-11-25, option 1b)
**Decision:** Analyse the English edition throughout. Acquire the French edition for 1931–c.1960 as a parallel text used for a translation-stability check (and to settle the drafting language from internal evidence); lexical results for those years are caveated or corrected on that basis. The migrated bis.org pages expose English only; French scans are to be sourced from the Internet Archive's copies of the retired `publ/arpdf/archive/arYYYY_fr.pdf` files or from the BIS Archives.
**Rationale:** One language keeps dictionaries and models consistent; the early-decade translation risk is real and must be measured, not assumed away.

## ADR-003 — Fetch route
**Status:** Accepted (2026-11-25)
**Decision:** bis.org is not on the network allowlist for Claude's cloud or device shells. Pilot files are downloaded in the owner's browser into `corpus/raw/<year>/`. For the full series, request that `www.bis.org` be added to the organisation allowlist, then run `fetch_pilot.py` unattended.
**Rationale:** Two blocked attempts; manual download scales to six files, not to ~500.

## ADR-004 — Pilot years
**Status:** Accepted (2026-11-25)
**Decision:** 1931 (first report, scan, FR/EN), 1961 (Gilbert era, scan), 1986 (Lamfalussy era, scan), 2005 (Knight/White era, born-digital with chapter files), 2025 (post-split AER + Annual Report).
**Rationale:** One report per URL regime and OCR condition, spanning the Adviser lineages the book traces.

## ADR-005 — Judgement calls are logged, not embedded
**Status:** Accepted (2026-11-25)
**Decision:** The chapter crosswalk lives in `corpus/crosswalk/` as editable tables; OCR choices, segmentation rules and codebook versions are recorded in `docs/corpus-notes.md`.
**Rationale:** The crosswalk is an interpretive artefact the book's critics should be able to contest; it must be visible.

## ADR-006 — Canonical file names, provenance in the manifest
**Status:** Accepted (2026-11-25)
**Decision:** Raw files are named `arYYYY_<part>_<lang>.pdf` with part ∈ {full, aer, bank}; derived files keep the stem. The server's filename, URL, SHA-256 and fetch time live in `corpus/manifest.csv`.
**Rationale:** bis.org's own names are misleading (its `aer-2005.pdf` is the full 75th Annual Report; `annual-report-2005.pdf` is a 71-page extract) and have changed once already in the site migration; a stable local name decouples the corpus from the CMS.

## ADR-007 — LLM-assisted coding: companion working paper first, promotable to the book
**Status:** Accepted (2026-11-25, option 2b)
**Decision:** Layer D (structured coding of the Introduction/Conclusion chapters) is run with Claude under a published codebook, validated against a stratified 20 % hand-coded sample with Krippendorff's α and adjudication. The method and the full coded series are reported in a companion working paper; the book cites the series as evidence through that paper. Promotion into the book's own methods appendix is decided once α and the publisher's position are known.
**Rationale:** Defers the readership/publisher risk without foreclosing the stronger use; keeps the human-coding budget at one semester.

## ADR-008 — Quantitative corpus closes with the 2026 reports
**Status:** Accepted (2026-11-25)
**Decision:** The corpus runs 1931–2026: the Annual Report 2025/26 and the Annual Economic Report 2026 (both 28 June 2026) are the last units. Later reports (2027–2030) are discussed qualitatively in the book, not added to the dataset.
**Rationale:** A fixed endpoint keeps the manifest, crosswalk and figures reproducible and citable; 2026 is the latest complete year at the time of the pilot.
