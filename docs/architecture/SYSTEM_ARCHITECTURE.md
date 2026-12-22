# DataCenter IQ — System Architecture (Phase 0)

## 1. Architectural Style: Modular Monolith

DataCenter IQ is structured as a single deployable Python/FastAPI modular monolith backed by PostgreSQL (with SQLite parity for zero-config local testing) and a React + TypeScript frontend. Domain modules communicate through typed Pydantic contracts and explicit service interfaces—no microservices, no Kubernetes, and no premature vector DBs.

```text
React + TypeScript Workbench (Plotly Engineering Dashboards)
                      │  HTTPS / JSON (/api/v1)
                      ▼
FastAPI Application Layer (backend/app/api/v1/)
                      │
        ┌─────────────┴─────────────┐
        ▼                           ▼
Deterministic Core           AI Agent Layer (Phase 5)
- NPI Readiness              - NPI Intelligence Orchestrator
- Supplier & Evidence        - 6 Domain Specialist Analysts
- Electrical Calculations    - Independent Engineering Critic
- Thermal Calculations       (Advisory-only, typed I/O, tool-bound)
- Commissioning (L1-L5)             │
- Risk Engine                       │
        └─────────────┬─────────────┘
                      ▼
Fail-Closed Governance & Audit Layer (backend/app/governance/)
- Evidence provenance & SHA-256 verification
- Explicit 6-state VerificationStatus enforcement
- Role-gated human approvals & immutable AuditEvent log
                      │
                      ▼
Data & Persistence Layer (PostgreSQL via SQLAlchemy 2.0 / SQLite local)
```

## 2. Domain Boundaries (6 Lifecycle Domains + Cross-Cutting Modules)

| Module | Responsibility | Deterministic Boundary |
| :--- | :--- | :--- |
| **A. Core Domain** | Projects, Sites, Facilities, Assets, Requirements, Audit | Schema integrity, versioned IDs, UTC timestamps |
| **B. NPI Engineering** | Build readiness, BOM/config control, open items | Weighted gate scoring, revision conflict checks |
| **C. Supplier Engineering** | Qualification, submittals, NCRs, corrective actions | Hold/conditional status propagation to asset gates |
| **D. Electrical Engineering** | Power capacity, load/headroom, N+1 redundancy, switchgear | Exact kW/kVA, efficiency, THD, headroom math |
| **E. Thermal Engineering** | Cooling capacity, heat load, CDU flow/ΔT, ASHRAE envelopes | Exact thermodynamic/flow bounds, leak hold checks |
| **F. Commissioning (Cx)** | L1–L5 plans, FPT/IST records, punch lists, handover | Gate progression rules, calibration expiry checks |
| **G. Risk Management** | Risk register, severity × likelihood, mitigations, escalation | Deterministic risk score & critical-path ranking |
| **H. Evidence Intelligence** | Ingestion, classification, req mapping, conflict detection | SHA-256 hashing, missing & conflicting doc flags |

## 3. Engineering Calculation vs. AI Boundaries

- **Deterministic Python (`NumPy`/`Pandas`/`SciPy` + typed engines):** Owns every pass/fail acceptance check, electrical load/redundancy calculation, thermal balance/envelope calculation, readiness score, and gate status.
- **AI Agents (Phase 5):** Interpret deterministic findings, cross-reference uploaded evidence narratives, draft executive risk summaries, and propose root-cause hypotheses. Every agent output must pass through the **Independent Engineering Critic** (which verifies evidence IDs, flags unsupported claims, and checks numeric consistency against deterministic outputs) and remains strictly `advisory_only = True`.
