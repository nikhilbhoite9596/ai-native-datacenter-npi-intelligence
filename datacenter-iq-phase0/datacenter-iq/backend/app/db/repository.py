"""Zero-config SQLite repository implementing DataCenter IQ persistence contracts."""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from app.schemas.contracts import (
    ApprovalRequest,
    ApprovalResult,
    AuditEvent,
    ProjectCreate,
    ProjectSummary,
)

SCHEMA_SQL_PATH = Path(__file__).resolve().parent / "schema.sql"


class DataRepository:
    """Thread-safe SQLite repository used for local dev and offline CI verification."""

    def __init__(self, db_path: str = ":memory:") -> None:
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(SCHEMA_SQL_PATH.read_text(encoding="utf-8"))
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    def upsert_project(self, project: ProjectCreate) -> ProjectSummary:
        now = datetime.now(timezone.utc).isoformat()
        payload = project.model_dump_json()
        self._conn.execute(
            """
            INSERT INTO projects (project_id, name, site, facility, synthetic_data_flag, payload_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(project_id) DO UPDATE SET
                name = excluded.name,
                site = excluded.site,
                facility = excluded.facility,
                synthetic_data_flag = excluded.synthetic_data_flag,
                payload_json = excluded.payload_json
            """,
            (
                project.project_id,
                project.name,
                project.site,
                project.facility,
                1 if project.synthetic_data_flag else 0,
                payload,
                now,
            ),
        )
        self._conn.commit()
        return self._to_summary(project)

    def list_projects(self) -> list[ProjectSummary]:
        rows = self._conn.execute(
            "SELECT payload_json FROM projects ORDER BY project_id"
        ).fetchall()
        return [
            self._to_summary(ProjectCreate.model_validate_json(r["payload_json"]))
            for r in rows
        ]

    def get_project(self, project_id: str) -> Optional[ProjectCreate]:
        row = self._conn.execute(
            "SELECT payload_json FROM projects WHERE project_id = ?", (project_id,)
        ).fetchone()
        if row is None:
            return None
        return ProjectCreate.model_validate_json(row["payload_json"])

    def record_approval(
        self,
        project_id: str,
        asset_id: str,
        req: ApprovalRequest,
        allowed: bool,
        reason: str,
        gate_status_at_decision: str,
    ) -> ApprovalResult:
        now = datetime.now(timezone.utc)
        approval_id = f"APR-{uuid.uuid4().hex[:8].upper()}"
        self._conn.execute(
            """
            INSERT INTO approvals (
                approval_id, project_id, asset_id, approver_id, approver_role,
                decision, allowed, reason, gate_status_at_decision, decided_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                approval_id,
                project_id,
                asset_id,
                req.approver_id,
                req.approver_role,
                req.decision.value,
                1 if allowed else 0,
                reason,
                gate_status_at_decision,
                now.isoformat(),
            ),
        )
        self.record_audit_event(
            project_id=project_id,
            actor_id=req.approver_id,
            actor_role=req.approver_role,
            event_type="GATE_APPROVAL_ATTEMPT",
            target_id=asset_id,
            outcome="ALLOWED" if allowed else "DENIED",
            details=reason,
        )
        self._conn.commit()
        from app.domain.enums import GateStatus

        return ApprovalResult(
            approval_id=approval_id,
            project_id=project_id,
            asset_id=asset_id,
            allowed=allowed,
            reason=reason,
            gate_status_at_decision=GateStatus(gate_status_at_decision),
            decided_at=now,
        )

    def record_audit_event(
        self,
        project_id: str,
        actor_id: str,
        actor_role: str,
        event_type: str,
        target_id: str,
        outcome: str,
        details: str,
    ) -> AuditEvent:
        now = datetime.now(timezone.utc)
        event_id = f"AUD-{uuid.uuid4().hex[:8].upper()}"
        self._conn.execute(
            """
            INSERT INTO audit_events (
                event_id, project_id, actor_id, actor_role, event_type,
                target_id, outcome, details, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                event_id,
                project_id,
                actor_id,
                actor_role,
                event_type,
                target_id,
                outcome,
                details,
                now.isoformat(),
            ),
        )
        self._conn.commit()
        return AuditEvent(
            event_id=event_id,
            project_id=project_id,
            actor_id=actor_id,
            actor_role=actor_role,
            event_type=event_type,
            target_id=target_id,
            outcome=outcome,
            details=details,
            created_at=now,
        )

    def list_audit_events(self, project_id: str) -> list[AuditEvent]:
        rows = self._conn.execute(
            """
            SELECT event_id, project_id, actor_id, actor_role, event_type,
                   target_id, outcome, details, created_at
            FROM audit_events
            WHERE project_id = ?
            ORDER BY created_at DESC
            """,
            (project_id,),
        ).fetchall()
        return [
            AuditEvent(
                event_id=r["event_id"],
                project_id=r["project_id"],
                actor_id=r["actor_id"],
                actor_role=r["actor_role"],
                event_type=r["event_type"],
                target_id=r["target_id"],
                outcome=r["outcome"],
                details=r["details"],
                created_at=datetime.fromisoformat(r["created_at"]),
            )
            for r in rows
        ]

    def seed_from_json(self, path: Path) -> ProjectSummary:
        raw = json.loads(path.read_text(encoding="utf-8"))
        project = ProjectCreate.model_validate(raw)
        summary = self.upsert_project(project)
        self.record_audit_event(
            project_id=project.project_id,
            actor_id="system-bootstrap",
            actor_role="SYSTEM",
            event_type="PROJECT_SEEDED",
            target_id=project.project_id,
            outcome="SUCCESS",
            details=f"Seeded synthetic dataset from {path.name}",
        )
        return summary

    @staticmethod
    def _to_summary(project: ProjectCreate) -> ProjectSummary:
        return ProjectSummary(
            project_id=project.project_id,
            name=project.name,
            site=project.site,
            facility=project.facility,
            synthetic_data_flag=project.synthetic_data_flag,
            asset_count=len(project.assets),
            supplier_count=len(project.suppliers),
            requirement_count=len(project.requirements),
            evidence_count=len(project.evidence),
            risk_count=len(project.risks),
        )
