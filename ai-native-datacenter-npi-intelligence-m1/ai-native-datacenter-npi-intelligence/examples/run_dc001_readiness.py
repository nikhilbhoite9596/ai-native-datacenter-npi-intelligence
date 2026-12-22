"""End-to-end Milestone 1 demo: evaluate synthetic DC-001 UPS-001 readiness."""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.schemas import Approval, ApprovalDecision, CommissioningLevel, Project
from engineering.readiness_engine import evaluate_asset_readiness, render_markdown_report
from governance.gate_policy import evaluate_gate_transition


def main() -> None:
    fixture_path = ROOT / "data" / "dc001_ups_sample.json"
    project = Project.model_validate(json.loads(fixture_path.read_text(encoding="utf-8")))

    eval_time = datetime(2026, 12, 20, 18, 0, 0, tzinfo=timezone.utc)
    report = evaluate_asset_readiness(project, asset_id="UPS-001", evaluation_time=eval_time)

    print(render_markdown_report(report))
    print("\n--- Governance Gate Check (Simulated AI Agent Attempt) ---")
    ai_attempt = Approval(
        approval_id="APR-AI-001",
        asset_id="UPS-001",
        target_cx_level=CommissioningLevel.L4_FPT,
        approver_id="orchestrator-v1",
        approver_role="AI_AGENT",
        decision=ApprovalDecision.APPROVED,
        rationale="Attempting autonomous gate progression.",
        decided_at=eval_time,
    )
    allowed, reason = evaluate_gate_transition(report, ai_attempt)
    print(f"Allowed: {allowed} | Reason: {reason}")


if __name__ == "__main__":
    main()
