"""v1.5.0 Cross-Domain Dependency Intelligence & End-to-End Lifecycle Trace Engine.

Models directed infrastructure dependencies for DC-001, distinguishes upstream root-cause
blockers from downstream cascading impacts (blast radius + impacted gates), and emits
structured 7-step lifecycle traces for flagship cross-domain issues.
"""

from __future__ import annotations

from collections import deque
from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict, Field

from app.domain.enums import ActionStatus, GateStatus, SupplierStatus, VerificationStatus
from app.engines.gates import evaluate_lifecycle_gates
from app.engines.mechanical import evaluate_mechanical_systems
from app.engines.npi import detect_config_conflicts
from app.schemas.contracts import ProjectCreate


class DependencyEdge(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_id: str
    source_domain: str
    target_id: str
    target_domain: str
    relationship: str
    explanation: str


class RootCauseImpact(BaseModel):
    model_config = ConfigDict(extra="forbid")

    root_id: str
    domain: str
    summary: str
    active: bool
    downstream_nodes: list[str]
    impacted_gates: list[str]
    blast_radius_count: int
    consequence_chain: str


class CrossDomainDependenciesResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str
    evaluated_at: datetime
    edge_count: int
    active_root_cause_count: int
    edges: list[DependencyEdge]
    root_causes: list[RootCauseImpact]
    advisory_only: bool = True


class LifecycleTraceStep(BaseModel):
    model_config = ConfigDict(extra="forbid")

    step_number: int
    stage: str
    status: str  # COMPLETE | BLOCKED | FAILED | PENDING | HUMAN_REQUIRED
    summary: str
    references: list[str] = Field(default_factory=list)


class IssueLifecycleTrace(BaseModel):
    model_config = ConfigDict(extra="forbid")

    trace_id: str
    title: str
    domains: list[str]
    current_gate_status: GateStatus
    blast_radius_count: int
    steps: list[LifecycleTraceStep]


class LifecycleTracesResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str
    evaluated_at: datetime
    trace_count: int
    traces: list[IssueLifecycleTrace]
    advisory_only: bool = True


_DC001_EDGES: list[DependencyEdge] = [
    DependencyEdge(
        source_id="SWG-001",
        source_domain="ELECTRICAL",
        target_id="UPS-001",
        target_domain="ELECTRICAL",
        relationship="POWER_FEED_N_PLUS_1",
        explanation="SWG-001 N+1 headroom (11.2% < 15%) constrains full redundant load testing on UPS-001.",
    ),
    DependencyEdge(
        source_id="UPS-001",
        source_domain="ELECTRICAL",
        target_id="L4_FPT",
        target_domain="COMMISSIONING",
        relationship="BLOCKS_TEST_EXIT",
        explanation="UPS-001 open DEF-001 BMS SCADA alarm and incomplete EVD-UPS-002 block L4 FPT exit.",
    ),
    DependencyEdge(
        source_id="L4_FPT",
        source_domain="COMMISSIONING",
        target_id="L5_IST",
        target_domain="COMMISSIONING",
        relationship="PREREQUISITE_GATE",
        explanation="L5 Integrated Systems Test cannot proceed until L4 FPT passes without critical deficiencies.",
    ),
    DependencyEdge(
        source_id="L5_IST",
        source_domain="COMMISSIONING",
        target_id="G6",
        target_domain="GOVERNANCE",
        relationship="BLOCKS_HANDOVER",
        explanation="Operational Handover (G6) is fail-closed until L5 IST and human sign-off complete.",
    ),
    DependencyEdge(
        source_id="MECH-PIP-001",
        source_domain="MECHANICAL",
        target_id="CDU-001",
        target_domain="THERMAL",
        relationship="LOOP_CLEANLINESS_PREREQ",
        explanation="Pending pipe flushing on MECH-PIP-001 blocks clean commissioning of CDU-001 secondary loop.",
    ),
    DependencyEdge(
        source_id="CDU-001",
        source_domain="THERMAL",
        target_id="RCK-001",
        target_domain="HARDWARE_NPI",
        relationship="THERMAL_CAPACITY_ENVELOPE",
        explanation="CDU-001 supply temp excursion (34.8 degC > 32.0 degC) puts 120 kW AI racks at thermal risk.",
    ),
    DependencyEdge(
        source_id="RCK-001",
        source_domain="HARDWARE_NPI",
        target_id="G4",
        target_domain="GOVERNANCE",
        relationship="BLOCKS_VALIDATION",
        explanation="120 kW rack readiness cannot clear G4 Validation Ready while cooling/BOM remain unresolved.",
    ),
    DependencyEdge(
        source_id="SUP-003",
        source_domain="SUPPLIER",
        target_id="RCK-001",
        target_domain="HARDWARE_NPI",
        relationship="QUALITY_HOLD_AND_BOM",
        explanation="RackForge (SUP-003) QUALITY_HOLD + overdue CAPA blocks RCK-001 baseline release.",
    ),
    DependencyEdge(
        source_id="SUP-003",
        source_domain="SUPPLIER",
        target_id="G2",
        target_domain="GOVERNANCE",
        relationship="BLOCKS_SUPPLIER_GATE",
        explanation="Overdue CAPA and QUALITY_HOLD directly fail-close G2 Supplier Ready.",
    ),
    DependencyEdge(
        source_id="G2",
        source_domain="GOVERNANCE",
        target_id="G6",
        target_domain="GOVERNANCE",
        relationship="BLOCKS_HANDOVER",
        explanation="Unresolved G2 Supplier Ready cascades to block G6 Operational Handover.",
    ),
    DependencyEdge(
        source_id="G4",
        source_domain="GOVERNANCE",
        target_id="G6",
        target_domain="GOVERNANCE",
        relationship="BLOCKS_HANDOVER",
        explanation="Validation failures at G4 cascade to block G6 Operational Handover.",
    ),
]


def _bfs_downstream(start: str, adjacency: dict[str, list[str]]) -> list[str]:
    visited: set[str] = set()
    queue: deque[str] = deque(adjacency.get(start, []))
    order: list[str] = []
    while queue:
        node = queue.popleft()
        if node in visited or node == start:
            continue
        visited.add(node)
        order.append(node)
        for nxt in adjacency.get(node, []):
            if nxt not in visited:
                queue.append(nxt)
    return order


def evaluate_cross_domain_dependencies(
    project: ProjectCreate,
    evaluation_time: datetime | None = None,
) -> CrossDomainDependenciesResponse:
    """Compute root-cause blockers vs. downstream cascading blast radius across DC-001."""
    eval_time = (
        evaluation_time.astimezone(UTC)
        if evaluation_time is not None
        else datetime.now(UTC)
    )
    adjacency: dict[str, list[str]] = {}
    for edge in _DC001_EDGES:
        adjacency.setdefault(edge.source_id, []).append(edge.target_id)

    mech = evaluate_mechanical_systems(project, eval_time) if project.mechanical_equipment else None
    conflicts = detect_config_conflicts(project)
    gates = evaluate_lifecycle_gates(project, eval_time)
    gate_ids = {g.gate_id for g in gates.gates}

    def _is_swg_active() -> bool:
        for e in project.evidence:
            if e.asset_id == "SWG-001":
                for m in e.measurements:
                    if m.parameter == "n_plus_1_headroom_pct" and m.value < 15.0:
                        return True
        return False

    def _is_cdu_active() -> bool:
        for e in project.evidence:
            if e.asset_id == "CDU-001":
                for m in e.measurements:
                    if m.parameter == "supply_temp_c" and m.value > 32.0:
                        return True
        return False

    pip_active = bool(
        mech
        and any(
            eq.equipment_id == "MECH-PIP-001"
            and eq.flushing_cleaning_status != VerificationStatus.VERIFIED
            for eq in mech.equipment
        )
    )
    sup3_active = any(
        s.supplier_id == "SUP-003"
        and (s.qualification_status == SupplierStatus.QUALITY_HOLD or s.capa_overdue_count > 0)
        for s in project.suppliers
    ) or bool(conflicts)
    ups_active = any(
        d.asset_id == "UPS-001" and d.status != ActionStatus.CLOSED for d in project.deficiencies
    )

    root_specs = [
        (
            "SWG-001",
            "ELECTRICAL",
            "SWG-001 N+1 capacity headroom at 11.2% (< 15% required).",
            _is_swg_active(),
            ["G4", "G5", "G6"],
            "Low switchgear headroom constrains UPS-001 L4 FPT load margin, delaying L5 IST and blocking G6 handover.",
        ),
        (
            "MECH-PIP-001",
            "MECHANICAL",
            "MECH-PIP-001 supply/return header flushing/cleaning status is PENDING.",
            pip_active,
            ["G3", "G4", "G6"],
            "Unflushed piping delays clean CDU-001 operation, cascading thermal risk to 120 kW RCK-001 racks and G6 handover.",
        ),
        (
            "CDU-001",
            "THERMAL",
            "CDU-001 supply temperature excursion (34.8 degC > 32.0 degC W32 limit).",
            _is_cdu_active(),
            ["G4", "G5", "G6"],
            "Thermal limit exceedance prevents RCK-001 full 120 kW IT load qualification, blocking G4 and G6 handover.",
        ),
        (
            "SUP-003",
            "SUPPLIER",
            "Supplier SUP-003 on QUALITY_HOLD with overdue CAPA and RCK-001 BOM revision conflict.",
            sup3_active,
            ["G1", "G2", "G4", "G6"],
            "Vendor hold and conflicting REV-1.0/REV-1.2 BOMs fail-close G2 Supplier Ready and cascade directly to G6.",
        ),
        (
            "UPS-001",
            "COMMISSIONING",
            "UPS-001 open DEF-001 BMS SCADA alarm + missing UPS-R-003 IR dossier.",
            ups_active,
            ["G3", "G5", "G6"],
            "Missing alarm propagation prevents L4 FPT sign-off, stalling L5 IST and blocking operational handover.",
        ),
    ]

    root_causes: list[RootCauseImpact] = []
    for root_id, domain, summary, active, extra_gates, consequence in root_specs:
        downstream = _bfs_downstream(root_id, adjacency)
        impacted = sorted(
            ({n for n in downstream if n in gate_ids} | set(extra_gates)) if active else set()
        )
        root_causes.append(
            RootCauseImpact(
                root_id=root_id,
                domain=domain,
                summary=summary,
                active=active,
                downstream_nodes=downstream,
                impacted_gates=impacted,
                blast_radius_count=len(downstream) + len(impacted),
                consequence_chain=consequence,
            )
        )

    return CrossDomainDependenciesResponse(
        project_id=project.project_id,
        evaluated_at=eval_time,
        edge_count=len(_DC001_EDGES),
        active_root_cause_count=sum(1 for r in root_causes if r.active),
        edges=_DC001_EDGES,
        root_causes=root_causes,
        advisory_only=True,
    )


def evaluate_lifecycle_traces(
    project: ProjectCreate,
    evaluation_time: datetime | None = None,
) -> LifecycleTracesResponse:
    """Return 7-step end-to-end issue lifecycle traces for DC-001 flagship chains."""
    eval_time = (
        evaluation_time.astimezone(UTC)
        if evaluation_time is not None
        else datetime.now(UTC)
    )
    deps = evaluate_cross_domain_dependencies(project, eval_time)
    blast_by_root = {r.root_id: r.blast_radius_count for r in deps.root_causes}

    cdu_trace = IssueLifecycleTrace(
        trace_id="TRACE-COOLING-CDU-PIP",
        title="CDU-001 / MECH-PIP-001 Cooling & Piping Chain",
        domains=["MECHANICAL", "THERMAL", "HARDWARE_NPI"],
        current_gate_status=GateStatus.CRITICAL_BLOCK,
        blast_radius_count=blast_by_root.get("MECH-PIP-001", 0) + blast_by_root.get("CDU-001", 0),
        steps=[
            LifecycleTraceStep(
                step_number=1,
                stage="Detection",
                status="COMPLETE",
                summary="Automated scan flagged CDU-001 supply temp 34.8 degC and MECH-PIP-001 flushing PENDING.",
                references=["CDU-001", "MECH-PIP-001", "RET-001"],
            ),
            LifecycleTraceStep(
                step_number=2,
                stage="Requirement Link",
                status="COMPLETE",
                summary="Mapped directly to mandatory requirement CDU-R-001 (ASHRAE W32 synthetic limit, REV-3.0).",
                references=["CDU-R-001"],
            ),
            LifecycleTraceStep(
                step_number=3,
                stage="Deterministic Calculation",
                status="FAILED",
                summary="Thermal validated engine + pump-curve operating-point check flag supply excursion & unverified thermal stabilization.",
                references=["UEA-CDU-001", "UEA-PUMP-MECH-PMP-001"],
            ),
            LifecycleTraceStep(
                step_number=4,
                stage="SHA-256 Evidence Review",
                status="BLOCKED",
                summary="EVD-CDU-001 SHA-256 verified in registry; pending signed flushing dossier & stabilized PROC-HYDRO-001.",
                references=["EVD-CDU-001", "PROC-HYDRO-001"],
            ),
            LifecycleTraceStep(
                step_number=5,
                stage="Cross-Domain Blast Radius",
                status="BLOCKED",
                summary="Cascades to 120 kW RCK-001 readiness and fail-closes gates G3, G4, G5, and G6.",
                references=["RCK-001", "G3", "G4", "G6"],
            ),
            LifecycleTraceStep(
                step_number=6,
                stage="Corrective Action / Retest",
                status="PENDING",
                summary="Complete header flushing, rebalance PICV valve curve to <= 32.0 degC, and execute retest RET-001.",
                references=["ACT-CDU-001-001", "RET-001"],
            ),
            LifecycleTraceStep(
                step_number=7,
                stage="Human-Only Approval Gate",
                status="HUMAN_REQUIRED",
                summary="Autonomous approval prohibited. Requires COMMISSIONING_LEAD sign-off once all checks verify.",
                references=["COMMISSIONING_LEAD", "G6"],
            ),
        ],
    )

    elec_trace = IssueLifecycleTrace(
        trace_id="TRACE-POWER-UPS-SWG",
        title="UPS-001 / SWG-001 / DEF-001 Electrical Power Chain",
        domains=["ELECTRICAL", "COMMISSIONING", "GOVERNANCE"],
        current_gate_status=GateStatus.CRITICAL_BLOCK,
        blast_radius_count=blast_by_root.get("SWG-001", 0) + blast_by_root.get("UPS-001", 0),
        steps=[
            LifecycleTraceStep(
                step_number=1,
                stage="Detection",
                status="COMPLETE",
                summary="Detected SWG-001 N+1 headroom at 11.2%, DEF-001 BMS alarm failure, and missing UPS-R-003 dossier.",
                references=["SWG-001", "UPS-001", "DEF-001"],
            ),
            LifecycleTraceStep(
                step_number=2,
                stage="Requirement Link",
                status="COMPLETE",
                summary="Linked to SWG-R-001 (>=15% N+1 headroom), UPS-R-002 (L4 FPT), and UPS-R-003 (IR thermography).",
                references=["SWG-R-001", "UPS-R-002", "UPS-R-003"],
            ),
            LifecycleTraceStep(
                step_number=3,
                stage="Deterministic Calculation",
                status="FAILED",
                summary="Electrical validated engine fails SWG-001 N+1 headroom and 4 unverified fault/coordination/arc-flash studies.",
                references=["UEA-SWG-001", "UEA-UPS-001"],
            ),
            LifecycleTraceStep(
                step_number=4,
                stage="SHA-256 Evidence Review",
                status="BLOCKED",
                summary="EVD-SWG-001 verified; EVD-UPS-002 marked partial/incomplete; UPS-R-003 has no artifact submitted.",
                references=["EVD-SWG-001", "EVD-UPS-002"],
            ),
            LifecycleTraceStep(
                step_number=5,
                stage="Cross-Domain Blast Radius",
                status="BLOCKED",
                summary="Constrains L4 FPT failover testing, delays L5 IST black-start, and blocks G4, G5, and G6 handover.",
                references=["L4_FPT", "L5_IST", "G4", "G5", "G6"],
            ),
            LifecycleTraceStep(
                step_number=6,
                stage="Corrective Action / Retest",
                status="PENDING",
                summary="Rebalance feeder load to >=15% headroom, close DEF-001 SCADA point, upload IR dossier & re-run L4 FPT.",
                references=["ACT-SWG-001-001", "ACT-UPS-001-001", "ACT-UPS-001-002", "ACT-UPS-001-003"],
            ),
            LifecycleTraceStep(
                step_number=7,
                stage="Human-Only Approval Gate",
                status="HUMAN_REQUIRED",
                summary="Requires licensed ELECTRICAL_PE & COMMISSIONING_LEAD sign-off; AI agents hard-blocked.",
                references=["ELECTRICAL_PE", "COMMISSIONING_LEAD", "G6"],
            ),
        ],
    )

    return LifecycleTracesResponse(
        project_id=project.project_id,
        evaluated_at=eval_time,
        trace_count=2,
        traces=[cdu_trace, elec_trace],
        advisory_only=True,
    )
