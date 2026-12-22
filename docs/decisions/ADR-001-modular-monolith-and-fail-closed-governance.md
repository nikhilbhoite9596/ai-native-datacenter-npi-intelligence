# ADR-001: Modular Monolith & Fail-Closed Governance

- **Status:** Accepted (Phase 0)
- **Date:** 2026-12-21

## Context
DataCenter IQ must deliver a credible, end-to-end MVP in 14 days while upholding safety-critical engineering governance (traceability, fail-closed gates, zero silent passes on missing evidence, and human-controlled approvals).

## Decisions
1. **Modular Monolith over Microservices:** Single FastAPI backend with isolated domain packages (`engines/`, `governance/`, `agents/`, `db/`). Eliminates distributed-system latency and deployment overhead during the 14-day sprint.
2. **PostgreSQL Primary + SQLite Local/CI Parity:** Canonical relational schema is defined in SQLAlchemy 2.0 (`backend/app/db/models.py`) and standard SQL DDL (`backend/app/db/schema.sql`) for PostgreSQL 16 via Docker Compose, paired with a stdlib SQLite repository adapter (`backend/app/db/repository.py`) so tests run instantaneously in any offline environment.
3. **Strict 6-State Verification Model:** Every requirement resolves explicitly to `VERIFIED`, `NOT_VERIFIED`, `FAILED`, `BLOCKED`, `PENDING`, or `NOT_APPLICABLE`. Missing evidence maps to `BLOCKED` and triggers `CRITICAL_BLOCK`.
4. **Conflicting Evidence Detection:** Multiple artifacts for the same requirement with differing `spec_revision` values automatically trigger `CONFLICTING_EVIDENCE_REVISIONS` (`CRITICAL_BLOCK`).
5. **Advisory-Only AI Boundary:** All findings carry `advisory_only=True`. Role `AI_AGENT` is permanently rejected by `governance/policy.py` for gate approvals.
