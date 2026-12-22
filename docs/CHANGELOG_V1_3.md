# DataCenter IQ — v1.3 Changelog (Enterprise UI/UX & Product Experience Redesign)

## Overview
Redesigned the public GitHub Pages frontend from a single monolithic 4-tab page into a modular, zero-build, enterprise-grade 10-domain engineering application while preserving 100% of underlying v1.2 calculation formulas, real `docs/dc001_snapshot.json` data, Nikhil Bhoite watermarks, and backend tests.

## Stages Completed
1. **UI Audit & Enterprise Design System (`docs/design/`):**
   - Created [UI_AUDIT_V1_3.md](design/UI_AUDIT_V1_3.md) and [DESIGN_SYSTEM.md](design/DESIGN_SYSTEM.md).
   - Modularized frontend into `docs/assets/tokens.css`, `docs/assets/app.css`, `docs/assets/app.js`, and semantic `docs/index.html` (preserving `scripts/export_pages_snapshot.py` inline-fallback markers).
2. **Design Tokens & Dual Theme:**
   - Dark default (`#0B1120` / `#111827`, restrained `#2563EB` blue and `#06B6D4` cyan accents, semantic green/amber/red status tokens) plus complete Light theme (`[data-theme="light"]`), Lucide icons, `Inter` + `JetBrains Mono`.
3. **Persistent Collapsible 10-Domain Sidebar & Top Utility Bar:**
   - Organized all 10 enterprise domains (`Overview`, `NPI Management`, `Supplier Engineering`, `Infrastructure`, `Commissioning`, `Risk Intelligence`, `Evidence Center`, `AI Intelligence`, `Governance`, `Administration`).
   - Badged unimplemented `Administration` views (`Configuration`, `Roles`) as `Planned` with transparent roadmap cards.
   - Added 4-Persona selector (`Executive`, `Engineering Manager`, `Engineer`, `Commissioning Engineer`), Guided/Pro toggle, Dark/Light theme toggle, Global Search (`/`), Copy Executive Summary, and `Built by Nikhil Bhoite` badge.
4. **Mission Control (5 Sections) & 10-Tab Asset Detail View:**
   - Clickable KPI summary, unified `G0–G6` gates + `L1–L5` commissioning strip + 5-stage remediation simulator, interactive `DC-001` Digital Twin SVG, searchable/sortable Critical Engineering Attention table, and Recent Engineering Activity feed.
   - Dedicated **10-tab Asset Detail View** (`Overview`, `Technical Specs`, `Requirements`, `Supplier Docs`, `Installation`, `Validation`, `Commissioning`, `Open Risks`, `Evidence (SHA-256)`, `Approval History`) for every asset and mechanical record (`MECH-*`).
5. **Engineering, NPI, Supplier, Risk & Evidence Workspaces:**
   - Preserved Electrical & Thermal calculation formulas with grouped inputs, assumptions, margins, theme-aware Plotly safe-envelope plots, presets, and Guided verdicts.
   - Dedicated Mechanical Systems registry rendering all 4 `DC-001` `MECH-*` records, Supplier Qualification/CAPA/Delivery view, searchable Risk Register + Risk Matrix, and SHA-256 Evidence Center.
6. **AI Intelligence & Separate Commissioning vs. Governance:**
   - Dedicated AI Intelligence workspace with Independent Critic, cited evidence chips, and prompt-injection test toggle (explicitly advisory-only).
   - Fully separated Commissioning (`L1–L5` gate definitions, witnesses, retests, `DEF-001`, handover checklist) and Governance (authorized human roles only, zero `AI_AGENT` in UI, confirmation dialog prior to recording decisions, immutable audit trail).
7. **Accessibility, Watermarks & Verification:**
   - Keyboard shortcuts (`1–4`, `/`, `G`, `S`, `R`, `Esc`), ARIA labels, focus-visible rings, and responsive Desktop/Laptop/Tablet/Mobile CSS.
   - All Nikhil Bhoite watermarks preserved across viewport overlay, Digital Twin SVG, all Plotly charts, top-bar badge, and footer.
   - `docs/dc001_snapshot.json` untouched & valid; inline fallback synced verbatim.
   - `ruff check app tests`: **All checks passed! (0 errors)**.
   - `pytest -q`: **161 passed, 1 warning**.
