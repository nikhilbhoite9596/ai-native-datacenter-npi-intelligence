"""v1.5.2 Three-Valued Dependency Graph, Topological DP Critical Path & Lifecycle Integrity.

Key v1.5.2 guarantees:
- Three-valued activation logic: ACTIVE | INACTIVE | UNKNOWN (never silently drop unknown edges).
- O(V+E) topological dynamic-programming critical path; explicit cycle blocking flag.
- Dependency & lifecycle evidence evaluated through shared canonical `evidence_integrity.py`.
- Zero trace-ID string matching; root causes derived from real records.
- Full 9-state lifecycle transition validation flagging invalid closures, AI approvals,
  duplicate event IDs, missing evidence, and inconsistent timestamps.
"""

from __future__ import annotations

import re
from collections import deque
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.domain.enums import ActionStatus, GateStatus, SupplierStatus, VerificationStatus
from app.domain.evidence_integrity import evaluate_evidence_by_id
from app.engines.gates import evaluate_lifecycle_gates
from app.engines.mechanical import evaluate_mechanical_systems
from app.schemas.contracts import ProjectCreate

_MEAS_COND_RE = re.compile(r"^MEASUREMENT:([^:]+):([^<>]+)(<|>)([0-9.]+)$")
_AI_ACTOR_RE = re.compile(
    r"(?:^|[\s_\-])(ai_agent|ai|llm|bot|copilot|gpt|claude|gemini|auto[-_ ]?approv)(?:$|[\s_\-])",
    re.IGNORECASE,
)

ActivationState = Literal["ACTIVE", "INACTIVE", "UNKNOWN"]

WORKFLOW_STATES_9 = [
    "DETECTED",
    "INVESTIGATING",
    "ACTION_ASSIGNED",
    "IMPLEMENTED",
    "AWAITING_VERIFICATION",
    "VERIFICATION_FAILED",
    "VERIFIED",
    "AWAITING_HUMAN_APPROVAL",
    "APPROVED_CLOSURE",
]
_STATE_RANK = {name: i for i, name in enumerate(WORKFLOW_STATES_9)}


class DependencyEdge(BaseModel):
    model_config = ConfigDict(extra="forbid")

    entity_id: str
    entity_type: str
    engineering_domain: str
    source_id: str
    target_id: str
    relationship: str
    activation_condition: str
    activation_state: ActivationState
    active: bool
    evidence_references: list[str] = Field(default_factory=list)
    evidence_statuses: dict[str, str] = Field(default_factory=dict)
    evidence_missing: bool = False
    severity: str
    explanation: str
    applicable_gates: list[str] = Field(default_factory=list)
    provenance: str


class RootCauseImpact(BaseModel):
    model_config = ConfigDict(extra="forbid")

    root_id: str
    domain: str
    summary: str
    activation_state: ActivationState
    active: bool
    direct_downstream: list[str] = Field(default_factory=list)
    downstream_nodes: list[str]
    impacted_gates: list[str]
    blast_radius_count: int
    consequence_chain: str
    confidence: str = "DETERMINISTIC"
    provenance: str = "project.dependency_rules"


class CrossDomainDependenciesResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str
    evaluated_at: datetime
    edge_count: int
    active_edge_count: int = 0
    inactive_edge_count: int = 0
    unknown_edge_count: int = 0
    active_root_cause_count: int
    circular_dependencies: list[list[str]] = Field(default_factory=list)
    critical_path_blocked_by_cycle: bool = False
    shared_dependencies: list[str] = Field(default_factory=list)
    orphaned_nodes: list[str] = Field(default_factory=list)
    critical_path: list[str] = Field(default_factory=list)
    edges: list[DependencyEdge]
    root_causes: list[RootCauseImpact]
    advisory_only: bool = True


class LifecycleTraceStep(BaseModel):
    model_config = ConfigDict(extra="forbid")

    step_number: int
    stage: str
    status: str  # event state or MISSING
    event_id: str | None = None
    event_type: str | None = None
    timestamp: str | None = None
    source_record: str | None = None
    actor: str | None = None
    evidence_references: list[str] = Field(default_factory=list)
    evidence_statuses: dict[str, str] = Field(default_factory=dict)
    previous_state: str | None = None
    new_state: str | None = None
    responsible_owner: str | None = None
    summary: str
    references: list[str] = Field(default_factory=list)


class IssueLifecycleTrace(BaseModel):
    model_config = ConfigDict(extra="forbid")

    trace_id: str
    title: str
    domains: list[str]
    root_cause_entities: list[str] = Field(default_factory=list)
    current_state: str
    current_gate_status: GateStatus
    blast_radius_count: int
    missing_stage_count: int = 0
    validation_alerts: list[str] = Field(default_factory=list)
    valid_lifecycle: bool = True
    steps: list[LifecycleTraceStep]


class LifecycleTracesResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str
    evaluated_at: datetime
    trace_count: int
    traces: list[IssueLifecycleTrace]
    advisory_only: bool = True


def _eval_condition_3val(
    cond: str,
    project: ProjectCreate,
    mech_map: dict[str, str],
) -> ActivationState:
    """Three-valued condition evaluation: ACTIVE | INACTIVE | UNKNOWN."""
    c = (cond or "").strip()
    if not c:
        return "UNKNOWN"
    if c == "ALWAYS_STRUCTURAL" or c.upper() == "TRUE":
        return "ACTIVE"
    if c.upper() == "FALSE":
        return "INACTIVE"

    m = _MEAS_COND_RE.match(c)
    if m:
        asset_id, param, op, threshold_str = m.groups()
        threshold = float(threshold_str)
        found = False
        for e in reversed(project.evidence):
            if e.asset_id == asset_id:
                for meas in reversed(e.measurements):
                    if meas.parameter == param:
                        found = True
                        cond_true = meas.value < threshold if op == "<" else meas.value > threshold
                        return "ACTIVE" if cond_true else "INACTIVE"
        return "UNKNOWN" if not found else "INACTIVE"

    if c.startswith("DEFICIENCY_OPEN:"):
        aid = c.split(":", 1)[1].strip()
        if not aid or not any(a.asset_id == aid for a in project.assets):
            return "UNKNOWN"
        return "ACTIVE" if any(d.asset_id == aid and d.status != ActionStatus.CLOSED for d in project.deficiencies) else "INACTIVE"

    if c.startswith("MECH_FLUSH_NOT_VERIFIED:"):
        mid = c.split(":", 1)[1].strip()
        if mid not in mech_map:
            return "UNKNOWN"
        return "ACTIVE" if mech_map[mid] != VerificationStatus.VERIFIED.value else "INACTIVE"

    if c.startswith("SUPPLIER_HOLD:"):
        sid = c.split(":", 1)[1].strip()
        matching = [s for s in project.suppliers if s.supplier_id == sid]
        if not matching:
            return "UNKNOWN"
        s = matching[0]
        return (
            "ACTIVE"
            if (s.qualification_status == SupplierStatus.QUALITY_HOLD or s.capa_overdue_count > 0)
            else "INACTIVE"
        )

    # Unsupported / malformed expressions fail explicitly to UNKNOWN.
    return "UNKNOWN"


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


def _find_cycles(nodes: set[str], adjacency: dict[str, list[str]]) -> list[list[str]]:
    cycles: list[list[str]] = []
    visiting: set[str] = set()
    visited: set[str] = set()
    stack: list[str] = []

    def dfs(u: str) -> None:
        visiting.add(u)
        stack.append(u)
        for v in adjacency.get(u, []):
            if v in visiting:
                idx = stack.index(v)
                cycles.append([*stack[idx:], v])
            elif v not in visited:
                dfs(v)
        stack.pop()
        visiting.remove(u)
        visited.add(u)

    for n in sorted(nodes):
        if n not in visited:
            dfs(n)
    return cycles


def _topological_dp_critical_path(
    nodes: set[str],
    adjacency: dict[str, list[str]],
) -> tuple[list[str], bool]:
    """O(V + E) topological DP longest path; returns ([], True) if cycle exists."""
    indeg: dict[str, int] = dict.fromkeys(nodes, 0)
    for u in nodes:
        for v in adjacency.get(u, []):
            indeg[v] = indeg.get(v, 0) + 1

    queue: deque[str] = deque(sorted(n for n, d in indeg.items() if d == 0))
    topo: list[str] = []
    while queue:
        u = queue.popleft()
        topo.append(u)
        for v in adjacency.get(u, []):
            indeg[v] -= 1
            if indeg[v] == 0:
                queue.append(v)

    if len(topo) != len(nodes):
        return [], True

    dist: dict[str, int] = dict.fromkeys(nodes, 0)
    prev: dict[str, str | None] = dict.fromkeys(nodes)
    for u in topo:
        for v in adjacency.get(u, []):
            if dist[u] + 1 > dist[v]:
                dist[v] = dist[u] + 1
                prev[v] = u

    if not nodes:
        return [], False
    end = max(sorted(nodes), key=lambda n: dist[n])
    if dist[end] == 0:
        return [], False

    path: list[str] = []
    cur: str | None = end
    while cur is not None:
        path.append(cur)
        cur = prev[cur]
    path.reverse()
    return path, False


def evaluate_cross_domain_dependencies(
    project: ProjectCreate,
    evaluation_time: datetime | None = None,
    *,
    artifact_dir: Path | None = None,
) -> CrossDomainDependenciesResponse:
    """Evaluate configurable dependency rules with 3-valued logic and topological DP critical path."""
    eval_time = (
        evaluation_time.astimezone(UTC)
        if evaluation_time is not None
        else datetime.now(UTC)
    )
    gates = evaluate_lifecycle_gates(project, eval_time)
    gate_ids = {g.gate_id for g in gates.gates}
    mech = evaluate_mechanical_systems(project, eval_time) if project.mechanical_equipment else None
    mech_map = {m.equipment_id: m.flushing_cleaning_status.value for m in mech.equipment} if mech else {}

    known_entities = (
        {a.asset_id for a in project.assets}
        | {s.supplier_id for s in project.suppliers}
        | {m.equipment_id for m in (mech.equipment if mech else [])}
        | gate_ids
        | {"L1_FAT", "L2_RECEIPT", "L3_PRE_FUNC", "L4_FPT", "L5_IST"}
    )

    edges: list[DependencyEdge] = []
    active_adj: dict[str, list[str]] = {}
    active_nodes: set[str] = set()
    all_nodes: set[str] = set()
    in_deg_active: dict[str, int] = {}
    orphans: set[str] = set()

    for rule in project.dependency_rules:
        src = str(rule.get("source_entity", ""))
        tgt = str(rule.get("target_entity", ""))
        cond = str(rule.get("activation_condition", ""))
        evd_refs = [str(x) for x in rule.get("evidence_references", [])]
        evd_statuses = {
            eid: evaluate_evidence_by_id(project, eid, artifact_dir=artifact_dir).status
            for eid in evd_refs
        }
        evd_missing = any(st == "MISSING_ARTIFACT" for st in evd_statuses.values())
        act_state = _eval_condition_3val(cond, project, mech_map)
        is_active = act_state == "ACTIVE"

        edge = DependencyEdge(
            entity_id=str(rule.get("entity_id", f"EDGE-{src}-{tgt}")),
            entity_type=str(rule.get("entity_type", "DEPENDENCY_EDGE")),
            engineering_domain=str(rule.get("engineering_domain", "UNKNOWN")),
            source_id=src,
            target_id=tgt,
            relationship=str(rule.get("relationship_type", "DEPENDS_ON")),
            activation_condition=cond,
            activation_state=act_state,
            active=is_active,
            evidence_references=evd_refs,
            evidence_statuses=evd_statuses,
            evidence_missing=evd_missing,
            severity=str(rule.get("severity", "MAJOR")),
            explanation=str(rule.get("consequence", "")),
            applicable_gates=[str(g) for g in rule.get("applicable_gates", [])],
            provenance=str(rule.get("provenance", "project.dependency_rules")),
        )
        edges.append(edge)
        all_nodes.add(src)
        all_nodes.add(tgt)
        if src not in known_entities:
            orphans.add(src)
        if tgt not in known_entities:
            orphans.add(tgt)

        if is_active:
            active_adj.setdefault(src, []).append(tgt)
            active_nodes.add(src)
            active_nodes.add(tgt)
            in_deg_active[tgt] = in_deg_active.get(tgt, 0) + 1
            in_deg_active.setdefault(src, 0)

    active_edges = [e for e in edges if e.activation_state == "ACTIVE"]
    inactive_edges = [e for e in edges if e.activation_state == "INACTIVE"]
    unknown_edges = [e for e in edges if e.activation_state == "UNKNOWN"]
    non_structural_active = [e for e in active_edges if e.activation_condition != "ALWAYS_STRUCTURAL"]

    cycles = _find_cycles(all_nodes, active_adj)
    critical_path, blocked_by_cycle = _topological_dp_critical_path(active_nodes, active_adj)
    shared = sorted(n for n, deg in in_deg_active.items() if deg >= 2)

    candidate_roots: dict[str, DependencyEdge] = {}
    for e in non_structural_active:
        candidate_roots.setdefault(e.source_id, e)
    for e in edges:
        if e.activation_condition != "ALWAYS_STRUCTURAL" and e.source_id not in candidate_roots:
            candidate_roots[e.source_id] = e

    root_causes: list[RootCauseImpact] = []
    for root_id, sample_edge in candidate_roots.items():
        root_active_edges = [e for e in non_structural_active if e.source_id == root_id]
        root_unknown_edges = [e for e in unknown_edges if e.source_id == root_id]
        if root_active_edges:
            r_state: ActivationState = "ACTIVE"
        elif root_unknown_edges:
            r_state = "UNKNOWN"
        else:
            r_state = "INACTIVE"
        is_root_active = r_state == "ACTIVE"
        direct_down = sorted(set(active_adj.get(root_id, []))) if is_root_active else []
        downstream = _bfs_downstream(root_id, active_adj) if is_root_active else []
        impacted_gates = sorted(
            {g for e in root_active_edges for g in e.applicable_gates}
            | {n for n in downstream if n in gate_ids}
        )
        root_causes.append(
            RootCauseImpact(
                root_id=root_id,
                domain=sample_edge.engineering_domain,
                summary=sample_edge.explanation,
                activation_state=r_state,
                active=is_root_active,
                direct_downstream=direct_down,
                downstream_nodes=downstream,
                impacted_gates=impacted_gates,
                blast_radius_count=(len(downstream) + len(impacted_gates)) if is_root_active else 0,
                consequence_chain=(
                    sample_edge.explanation
                    if is_root_active
                    else (
                        f"Unknown condition on {root_id}: requires valid source data."
                        if r_state == "UNKNOWN"
                        else f"Resolved: {root_id} condition is no longer active."
                    )
                ),
                confidence="DETERMINISTIC" if r_state != "UNKNOWN" else "UNVERIFIED",
                provenance=sample_edge.provenance,
            )
        )

    return CrossDomainDependenciesResponse(
        project_id=project.project_id,
        evaluated_at=eval_time,
        edge_count=len(edges),
        active_edge_count=len(active_edges),
        inactive_edge_count=len(inactive_edges),
        unknown_edge_count=len(unknown_edges),
        active_root_cause_count=sum(1 for r in root_causes if r.active),
        circular_dependencies=cycles,
        critical_path_blocked_by_cycle=blocked_by_cycle,
        shared_dependencies=shared,
        orphaned_nodes=sorted(orphans),
        critical_path=critical_path,
        edges=edges,
        root_causes=root_causes,
        advisory_only=True,
    )


def _derive_root_entities_from_records(
    evs: list[dict[str, Any]],
    project: ProjectCreate,
) -> tuple[list[str], list[str]]:
    """Derive root-cause entities strictly from real records (zero trace-ID string matching)."""
    explicit: set[str] = set()
    evd_map = {e.evidence_id: e.asset_id for e in project.evidence}
    def_map = {d.deficiency_id: d.asset_id for d in project.deficiencies}
    cx_map = {str(x.get("execution_id", "")): str(x.get("asset_id", "")) for x in project.commissioning_executions}
    calc_map = {str(c.get("calculation_id", "")): str(c.get("asset_id", "")) for c in project.calculation_executions}
    asset_domains = {a.asset_id: a.domain.value for a in project.assets}

    for ev in evs:
        for rc in ev.get("root_cause_entities", []) or []:
            explicit.add(str(rc))
        src = str(ev.get("source_record", ""))
        if src in def_map:
            explicit.add(def_map[src])
        elif src in evd_map:
            explicit.add(evd_map[src])
        elif cx_map.get(src):
            explicit.add(cx_map[src])
        elif calc_map.get(src):
            explicit.add(calc_map[src])

    domains = sorted({asset_domains[eid] for eid in explicit if eid in asset_domains})
    return sorted(explicit), domains or ["CROSS_DOMAIN"]


def evaluate_lifecycle_traces(
    project: ProjectCreate,
    evaluation_time: datetime | None = None,
    *,
    artifact_dir: Path | None = None,
) -> LifecycleTracesResponse:
    """Build and strictly validate 9-state event-driven lifecycle traces."""
    eval_time = (
        evaluation_time.astimezone(UTC)
        if evaluation_time is not None
        else datetime.now(UTC)
    )
    deps = evaluate_cross_domain_dependencies(project, eval_time, artifact_dir=artifact_dir)
    blast_by_root = {r.root_id: r.blast_radius_count for r in deps.root_causes}
    active_by_root = {r.root_id: r.active for r in deps.root_causes}
    cx_ids = {str(x.get("execution_id", "")) for x in project.commissioning_executions}

    events_by_trace: dict[str, list[dict[str, Any]]] = {}
    for ev in project.lifecycle_events:
        tid = str(ev.get("trace_id", "UNKNOWN"))
        events_by_trace.setdefault(tid, []).append(ev)

    traces: list[IssueLifecycleTrace] = []
    for trace_id, evs in events_by_trace.items():
        alerts: list[str] = []
        seen_ids: set[str] = set()
        prev_ts: str | None = None
        prev_rank = -1
        for ev in evs:
            eid = str(ev.get("event_id", ""))
            if eid in seen_ids:
                alerts.append(f"Duplicate event_id '{eid}' detected.")
            seen_ids.add(eid)
            ts = str(ev.get("timestamp", ""))
            if prev_ts is not None and ts < prev_ts:
                alerts.append(f"Inconsistent timestamp order at '{eid}': {ts} < {prev_ts}.")
            prev_ts = ts

            st = str(ev.get("new_state", ""))
            actor = str(ev.get("actor", ""))
            src_rec = str(ev.get("source_record", ""))
            if st in _STATE_RANK:
                rank = _STATE_RANK[st]
                if rank < prev_rank:
                    alerts.append(f"Out-of-order transition at '{eid}': {st} after rank {prev_rank}.")
                prev_rank = rank
            if st == "APPROVED_CLOSURE" and _AI_ACTOR_RE.search(actor):
                alerts.append(f"AI actor '{actor}' is prohibited from executing APPROVED_CLOSURE ({eid}).")
            if st in ("VERIFIED", "VERIFICATION_FAILED") and src_rec not in cx_ids and not src_rec.startswith("CX-"):
                alerts.append(f"Verification event '{eid}' lacks a registered commissioning execution record.")
            if st == "VERIFIED" and not ev.get("evidence_references"):
                alerts.append(f"Verification event '{eid}' missing required evidence references.")

        by_state: dict[str, dict[str, Any]] = {}
        evs_sorted = sorted(evs, key=lambda x: str(x.get("timestamp", "")))
        for ev in evs_sorted:
            st = str(ev.get("new_state", ""))
            if st in WORKFLOW_STATES_9:
                by_state[st] = ev

        if "APPROVED_CLOSURE" in by_state:
            if "VERIFIED" not in by_state:
                alerts.append("Closure attempted without VERIFIED corrective action event.")
            if "AWAITING_HUMAN_APPROVAL" not in by_state:
                alerts.append("Closure attempted without AWAITING_HUMAN_APPROVAL gate event.")

        steps: list[LifecycleTraceStep] = []
        missing_cnt = 0
        for idx, state_name in enumerate(WORKFLOW_STATES_9, start=1):
            ev = by_state.get(state_name)
            if ev is None:
                missing_cnt += 1
                steps.append(
                    LifecycleTraceStep(
                        step_number=idx,
                        stage=state_name,
                        status="MISSING",
                        summary=f"No project event recorded yet for stage '{state_name}'.",
                        references=[],
                    )
                )
            else:
                ev_refs = [str(r) for r in ev.get("evidence_references", [])]
                ev_statuses = {
                    rid: evaluate_evidence_by_id(project, rid, artifact_dir=artifact_dir).status
                    for rid in ev_refs
                }
                steps.append(
                    LifecycleTraceStep(
                        step_number=idx,
                        stage=state_name,
                        status=state_name,
                        event_id=str(ev.get("event_id", "")),
                        event_type=str(ev.get("event_type", "")),
                        timestamp=str(ev.get("timestamp", "")),
                        source_record=str(ev.get("source_record", "")),
                        actor=str(ev.get("actor", "")),
                        evidence_references=ev_refs,
                        evidence_statuses=ev_statuses,
                        previous_state=ev.get("previous_state"),
                        new_state=state_name,
                        responsible_owner=str(ev.get("responsible_owner", "")),
                        summary=str(ev.get("summary", "")),
                        references=[str(ev.get("source_record", "")), *ev_refs],
                    )
                )

        roots, domains = _derive_root_entities_from_records(evs_sorted, project)
        current_state = str(evs_sorted[-1].get("new_state", "DETECTED"))
        title = str(evs_sorted[0].get("trace_title", trace_id))
        still_blocked = any(active_by_root.get(r, False) for r in roots) or current_state != "APPROVED_CLOSURE" or bool(alerts)
        blast = sum(blast_by_root.get(r, 0) for r in roots)

        traces.append(
            IssueLifecycleTrace(
                trace_id=trace_id,
                title=title,
                domains=domains,
                root_cause_entities=roots,
                current_state=current_state,
                current_gate_status=GateStatus.CRITICAL_BLOCK if still_blocked else GateStatus.ELIGIBLE_FOR_HUMAN_APPROVAL,
                blast_radius_count=blast,
                missing_stage_count=missing_cnt,
                validation_alerts=alerts,
                valid_lifecycle=not alerts,
                steps=steps,
            )
        )

    return LifecycleTracesResponse(
        project_id=project.project_id,
        evaluated_at=eval_time,
        trace_count=len(traces),
        traces=traces,
        advisory_only=True,
    )
