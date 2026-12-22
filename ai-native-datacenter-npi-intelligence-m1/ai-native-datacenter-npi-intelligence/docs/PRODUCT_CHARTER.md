# DataCenter IQ — Product Charter

## 1. Vision & Mission

**Product:** DataCenter IQ (`ai-native-datacenter-npi-intelligence`)

**Vision:** Connect data center hardware New Product Introduction (NPI), supplier readiness, electrical and thermal validation, L1–L5 commissioning, and operational handover into one traceable, deterministic-first engineering decision system.

**Core Question Answered:**
> *Is this hardware, system, supplier, or facility ready for the next stage—and can we prove it?*

## 2. Primary Users

- Hardware NPI & Manufacturing Engineers
- Data Center Infrastructure, Electrical, and Mechanical Engineers
- Supplier Quality & Development Teams
- Commissioning (Cx) & Validation Engineers
- Technical & Operations Program Managers (EPM / OPM)

## 3. Explicit Non-Goals (Hard Boundaries)

1. **No direct equipment control:** Read-only decision support; never commands switchgear, UPS, CDUs, or chillers.
2. **No autonomous approvals:** AI agents cannot approve L1–L5 commissioning gates or energization.
3. **No silent passes on missing evidence:** Missing required documentation always triggers `CRITICAL_BLOCK`.
4. **No LLM-fabricated calculations:** All pass/fail acceptance checks are deterministic Python logic against versioned requirements.
5. **No proprietary data:** Public repository fixtures are strictly synthetic (`synthetic_data_flag = true`).

## 4. Phased Build Philosophy

1. **Milestone 1 (Current):** Typed domain contracts, deterministic UPS-001 readiness engine, hard governance invariants, synthetic `DC-001` demo, and green CI.
2. **Phase 1–2:** Multi-asset NPI/BOM configuration tracking and supplier deliverable ingestion.
3. **Phase 3–4:** Dedicated electrical and liquid-cooling thermal validation modules + full L1–L5 Cx gate workflows.
4. **Phase 5–6:** Multi-agent evidence interpretation + independent Engineering Critic + adversarial evaluation suite.
