# DataCenter IQ — 14-Day MVP Implementation Plan

| Days | Phase | Concrete Vertical-Slice Deliverable | Exit Verification |
| :--- | :--- | :--- | :--- |
| **Day 1–2** | **Phase 0: Foundation** | Architecture, ADRs, schemas, PostgreSQL/SQLite DB layer, FastAPI `/api/v1`, DC-001 synthetic seed, fail-closed governance, CI | All Phase 0 unit + API integration tests green |
| **Day 3–4** | **Phase 1: NPI Readiness** | NPI readiness scoring engine, BOM/config change impact, open-item tracker, NPI endpoints | Deterministic NPI scores & config-conflict detection tested |
| **Day 5–6** | **Phase 2: Supplier & Evidence** | Supplier qualification/NCR engine, file upload + SHA-256 hashing, requirement-to-evidence mapping | Missing, outdated, and conflicting docs flagged via API |
| **Day 7–8** | **Phase 3: Electrical & Thermal** | Deterministic electrical (load, N+1 headroom, THD) & thermal (heat load, CDU flow/ΔT, ASHRAE envelope) engines | Parametric NumPy/SciPy unit tests + boundary failure tests |
| **Day 9** | **Phase 4: Commissioning** | L1–L5 Cx plan engine, FPT/IST records, punch-list/deficiency closure & handover gate | End-to-end L4→L5 commissioning block & clearance tested |
| **Day 10–11** | **Phase 5: AI Orchestration** | Orchestrator + domain analysts + Independent Engineering Critic via OpenAI Agents SDK (with offline mock mode) | Agents cite verified evidence IDs; Critic catches unsupported claims |
| **Day 12** | **Phase 6: Governance & Evals** | Prompt-injection & adversarial eval suite, unauthorized approval tests, full audit trail | 0 unauthorized overrides; reproducible eval report |
| **Day 13–14** | **Phase 7: Productization** | React + TypeScript + Plotly enterprise dashboards integrated with FastAPI + Docker Compose demo | Full DC-001 walkthrough verified end-to-end |

## Major Technical Risks & Mitigations
1. **Scope creep across 8 modules in 14 days:** Mitigated by keeping each module focused on deterministic rules + `DC-001` vertical slices rather than sprawling CRUD forms.
2. **LLM hallucination or prompt injection in uploaded evidence:** Mitigated by keeping all pass/fail math in deterministic Python, sandboxing evidence text, and running the Independent Engineering Critic + adversarial evals in Phase 6.
3. **Frontend/backend contract drift:** Mitigated by generating TypeScript types directly from FastAPI's OpenAPI `/openapi.json` schema in Phase 7.
