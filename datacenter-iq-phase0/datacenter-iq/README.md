# DataCenter IQ

**AI-Native Data Center NPI & Infrastructure Intelligence** — a modular-monolith engineering platform combining deterministic calculations, structured commissioning workflows, evidence traceability, risk management, fail-closed governance, and orchestrated AI analysis.

## Phase 0 Foundation (Implemented & Verified)

- **Architecture & ADRs (`docs/`)**: System architecture, database/API contracts, ADR-001 (modular monolith & fail-closed governance), and the 14-day MVP execution plan.
- **Typed Domain Contracts (`backend/app/domain/`, `backend/app/schemas/`)**: Strict Pydantic v2 schemas with explicit `VerificationStatus` (`VERIFIED`, `NOT_VERIFIED`, `FAILED`, `BLOCKED`, `PENDING`, `NOT_APPLICABLE`), L1–L5 commissioning levels, UTC timestamp enforcement, and SHA-256 evidence digests.
- **Database Layer (`backend/app/db/`)**: PostgreSQL-ready SQLAlchemy 2.0 ORM models (`models.py`), canonical DDL (`schema.sql`), and a zero-config SQLite repository (`repository.py`) for immediate local development and CI tests.
- **Deterministic Readiness & Fail-Closed Governance (`backend/app/engines/`, `backend/app/governance/`)**: Detects missing evidence, incomplete commissioning runs, spec revision mismatches, expired calibration, out-of-spec measurements, and conflicting evidence revisions—never silently passing missing requirements and never allowing autonomous AI approvals.
- **Versioned FastAPI Service (`backend/app/main.py`, `backend/app/api/v1/routes.py`)**: Full `/api/v1/` endpoints for projects, assets, suppliers, requirements, evidence, risks, readiness evaluation, human approvals, and immutable audit events.
- **Comprehensive Synthetic Dataset (`data/synthetic/dc001/dc001_seed.json`)**: Fictional `DC-001` program with all 7 intentional failure modes (missing evidence, failed thermal validation, supplier NCR, electrical headroom constraint, thermal risk, commissioning deficiency, and conflicting hardware revisions).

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
