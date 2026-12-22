# DataCenter IQ

**Live Interactive Workbench (GitHub Pages):** [https://nikhilbhoite9596.github.io/ai-native-datacenter-npi-intelligence/](https://nikhilbhoite9596.github.io/ai-native-datacenter-npi-intelligence/)

**AI-Native Data Center NPI & Infrastructure Intelligence** — a modular-monolith engineering platform combining deterministic calculations, structured commissioning workflows, evidence traceability, risk management, fail-closed governance, and orchestrated AI analysis.

## Phase 0 Foundation (Implemented & Verified)

- **Architecture & ADRs (`docs/`)**: System architecture, database/API contracts, ADR-001 (modular monolith & fail-closed governance), and the 14-day MVP execution plan.
- **Typed Domain Contracts (`backend/app/domain/`, `backend/app/schemas/`)**: Strict Pydantic v2 schemas with explicit `VerificationStatus` (`VERIFIED`, `NOT_VERIFIED`, `FAILED`, `BLOCKED`, `PENDING`, `NOT_APPLICABLE`), L1–L5 commissioning levels, UTC timestamp enforcement, and SHA-256 evidence digests.
- **Database Layer (`backend/app/db/`)**: PostgreSQL-ready SQLAlchemy 2.0 ORM models (`models.py`), canonical DDL (`schema.sql`), and a zero-config SQLite repository (`repository.py`) for immediate local development and CI tests.
- **Deterministic Readiness & Fail-Closed Governance (`backend/app/engines/`, `backend/app/governance/`)**: Detects missing evidence, incomplete commissioning runs, spec revision mismatches, expired calibration, out-of-spec measurements, and conflicting evidence revisions—never silently passing missing requirements and never allowing autonomous AI approvals.
- **Versioned FastAPI Service (`backend/app/main.py`, `backend/app/api/v1/routes.py`)**: Full `/api/v1/` endpoints for projects, assets, suppliers, requirements, evidence, risks, readiness evaluation, human approvals, and immutable audit events.
- **Comprehensive Synthetic Dataset (`data/synthetic/dc001/dc001_seed.json`)**: Fictional `DC-001` program with all 7 intentional failure modes (missing evidence, failed thermal validation, supplier NCR, electrical headroom constraint, thermal risk, commissioning deficiency, and conflicting hardware revisions).

## v1.1 Deep Engineering Calculations & Eval Suite (Implemented & Verified)

- **Advanced Electrical Engine (`POST /api/v1/calculations/electrical/advanced`)**: Extends N+1 capacity checks with IEEE 519 synthetic harmonic limits (`V_THD <= 3.0%`, `I_TDD <= 5.0%`), short-circuit AIC interrupting margin (`>= 15%`), and ambient temperature busbar derating. Preserves legacy `POST /api/v1/calculations/electrical`.
- **Advanced Thermal & Liquid-Cooling Engine (`POST /api/v1/calculations/thermal/advanced`)**: Extends flow/ΔT/capacity envelope checks with selectable ASHRAE liquid-cooling classes (`W17`, `W27`, `W32`, `W45`), CDU secondary-loop ΔP vs. pump head margin (`kPa`), and hydrostatic/pneumatic leak-test pressure-decay checks. Preserves legacy `POST /api/v1/calculations/thermal`.
- **Live OpenAI Agent Mode & Hardened Critic (`backend/app/agents/orchestrator.py`)**: Uses `deterministic-grounded-local` by default when `OPENAI_API_KEY` is unset, optionally switches to `openai-grounded-live` with strict timeout and typed Pydantic parsing when configured (with automatic deterministic fallback), and scans evidence `title`, `description`, and `raw_content` for multi-line, case-varied, and role-spoofing prompt-injection payloads with zero gate overrides.
- **Automated Verification**: `ruff check app tests` (`All checks passed!`) and `pytest -v` (**135 passed**, including 122 parametrized engineering, adversarial governance, prompt-injection, OpenAI fallback, API contract, multi-project isolation, and audit reproducibility evals).

## Quick Start (Windows PowerShell)

```powershell
# Unpack into your local folder: C:\Users\nikhi\Desktop\Data Center - Process Enginner
Set-Location "C:\Users\nikhi\Desktop\Data Center - Process Enginner\datacenter-iq\backend"
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"

# Run Phase 0 unit & API integration tests
pytest -v

# Start local FastAPI server (auto-seeds DC-001 into local SQLite fallback)
uvicorn app.main:app --reload --port 8000
```

Open `http://127.0.0.1:8000/docs` for interactive OpenAPI documentation, or start PostgreSQL + Backend via Docker:

```powershell
Set-Location "C:\Users\nikhi\Desktop\Data Center - Process Enginner\datacenter-iq"
docker compose up --build
```
