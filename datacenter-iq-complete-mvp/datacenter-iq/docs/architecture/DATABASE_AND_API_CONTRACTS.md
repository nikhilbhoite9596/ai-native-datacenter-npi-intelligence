# DataCenter IQ — Database Design & API Contracts

## 1. Core Entity Hierarchy

```text
projects (DC-001)
 ├── suppliers (SUP-001..003)
 ├── assets (UPS-001, SWG-001, CDU-001, RCK-001)
 │    ├── requirements (versioned acceptance criteria + Cx level)
 │    ├── evidence_artifacts (SHA-256, spec revision, calibration expiry)
 │    │    └── measurements (parameter, value, unit, UTC timestamp)
 │    ├── deficiencies (commissioning punch-list items)
 │    └── approvals (authenticated human gate decisions)
 ├── risks (severity, likelihood, residual score, mitigation)
 └── audit_events (append-only immutable trail)
```

## 2. Phase 0 Versioned REST API (`/api/v1`)

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `GET` | `/api/v1/health` | Service liveness, DB connectivity, and synthetic-mode flag |
| `GET` | `/api/v1/projects` | List registered data center programs |
| `POST` | `/api/v1/projects` | Register a new project (with assets/requirements) |
| `GET` | `/api/v1/projects/{project_id}` | Full project overview with counts |
| `GET` | `/api/v1/projects/{project_id}/assets` | List facility assets & target Cx levels |
| `GET` | `/api/v1/projects/{project_id}/suppliers` | List suppliers, qualification status & open NCRs |
| `GET` | `/api/v1/projects/{project_id}/requirements` | List versioned engineering requirements |
| `GET` | `/api/v1/projects/{project_id}/evidence` | List evidence artifacts with SHA-256 provenance |
| `GET` | `/api/v1/projects/{project_id}/risks` | List prioritized engineering risk register |
| `GET` | `/api/v1/projects/{project_id}/readiness` | Run deterministic fail-closed readiness across all assets |
| `POST` | `/api/v1/projects/{project_id}/assets/{asset_id}/approvals` | Submit human approval; enforces fail-closed gate policy & logs audit |
| `GET` | `/api/v1/projects/{project_id}/audit-events` | Retrieve immutable audit log for the project |
