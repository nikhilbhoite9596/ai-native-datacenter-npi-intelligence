"""v1.5.2 Shared Canonical Evidence-Integrity Service.

Reused identically across engineering_contract.py, traceability.py, dependencies.py,
lifecycle traces, and supplier_evidence.py / Evidence Center.

A 64-hex string alone NEVER yields `VERIFIED`: actual artifact bytes on disk must match
the registered SHA-256 digest. When bytes are unavailable, status is strictly `UNVERIFIED`.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.schemas.contracts import EvidenceArtifact, ProjectCreate

_SHA256_RE = re.compile(r"^[a-f0-9]{64}$")

CanonicalEvidenceStatus = Literal[
    "VERIFIED",
    "HASH_MISMATCH",
    "MISSING_ARTIFACT",
    "INVALID_FORMAT",
    "REVISION_MISMATCH",
    "UNVERIFIED",
    "SUPERSEDED",
]


class EvidenceIntegrityResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evidence_id: str
    asset_id: str | None = None
    requirement_id: str | None = None
    spec_revision: str | None = None
    expected_revision: str | None = None
    registered_sha256: str = ""
    computed_sha256: str | None = None
    artifact_bytes_available: bool = False
    is_duplicate_id: bool = False
    is_superseded: bool = False
    is_complete: bool = False
    verified: bool = False
    status: CanonicalEvidenceStatus
    detail: str


def _detect_duplicates_and_superseded(
    project: ProjectCreate,
) -> tuple[set[str], set[str]]:
    counts: dict[str, int] = {}
    by_req: dict[str, list[EvidenceArtifact]] = {}
    for e in project.evidence:
        counts[e.evidence_id] = counts.get(e.evidence_id, 0) + 1
        by_req.setdefault(e.requirement_id, []).append(e)

    duplicates = {eid for eid, cnt in counts.items() if cnt > 1}
    req_expected = {r.requirement_id: r.required_spec_revision for r in project.requirements}
    superseded: set[str] = set()
    for rid, artifacts in by_req.items():
        if len(artifacts) < 2:
            continue
        expected = req_expected.get(rid)
        if expected and any(a.spec_revision == expected for a in artifacts):
            for a in artifacts:
                if a.spec_revision != expected:
                    superseded.add(a.evidence_id)
    return duplicates, superseded


def evaluate_evidence_artifact(
    evidence: EvidenceArtifact | None,
    evidence_id: str,
    *,
    expected_revision: str | None = None,
    artifact_dir: Path | None = None,
    duplicate_ids: set[str] | None = None,
    superseded_ids: set[str] | None = None,
) -> EvidenceIntegrityResult:
    """Evaluate one evidence artifact with strict fail-closed canonical statuses."""
    if evidence is None:
        return EvidenceIntegrityResult(
            evidence_id=evidence_id,
            expected_revision=expected_revision,
            status="MISSING_ARTIFACT",
            detail=f"Evidence '{evidence_id}' is not registered in project evidence registry.",
        )

    is_dup = evidence.evidence_id in (duplicate_ids or set())
    is_sup = evidence.evidence_id in (superseded_ids or set())
    sha_fmt_ok = bool(_SHA256_RE.match(evidence.sha256 or ""))

    if not sha_fmt_ok:
        return EvidenceIntegrityResult(
            evidence_id=evidence.evidence_id,
            asset_id=evidence.asset_id,
            requirement_id=evidence.requirement_id,
            spec_revision=evidence.spec_revision,
            expected_revision=expected_revision,
            registered_sha256=evidence.sha256 or "",
            is_duplicate_id=is_dup,
            is_superseded=is_sup,
            is_complete=evidence.is_complete,
            verified=False,
            status="INVALID_FORMAT",
            detail="Registered SHA-256 is not a 64-character lowercase hexadecimal digest.",
        )

    # Check disk artifact bytes if an artifact directory is supplied.
    computed_sha: str | None = None
    bytes_available = False
    if artifact_dir is not None:
        for ext in (".bin", ".json", ".pdf", ".txt"):
            candidate = artifact_dir / f"{evidence.evidence_id}{ext}"
            if candidate.exists():
                bytes_available = True
                computed_sha = hashlib.sha256(candidate.read_bytes()).hexdigest()
                break

    if bytes_available and computed_sha != evidence.sha256:
        return EvidenceIntegrityResult(
            evidence_id=evidence.evidence_id,
            asset_id=evidence.asset_id,
            requirement_id=evidence.requirement_id,
            spec_revision=evidence.spec_revision,
            expected_revision=expected_revision,
            registered_sha256=evidence.sha256,
            computed_sha256=computed_sha,
            artifact_bytes_available=True,
            is_duplicate_id=is_dup,
            is_superseded=is_sup,
            is_complete=evidence.is_complete,
            verified=False,
            status="HASH_MISMATCH",
            detail="Computed SHA-256 of artifact bytes on disk does not match registered digest.",
        )

    if is_sup:
        return EvidenceIntegrityResult(
            evidence_id=evidence.evidence_id,
            asset_id=evidence.asset_id,
            requirement_id=evidence.requirement_id,
            spec_revision=evidence.spec_revision,
            expected_revision=expected_revision,
            registered_sha256=evidence.sha256,
            computed_sha256=computed_sha,
            artifact_bytes_available=bytes_available,
            is_duplicate_id=is_dup,
            is_superseded=True,
            is_complete=evidence.is_complete,
            verified=False,
            status="SUPERSEDED",
            detail=f"Evidence '{evidence.evidence_id}' ({evidence.spec_revision}) is superseded by current revision '{expected_revision}'.",
        )

    if expected_revision is not None and evidence.spec_revision != expected_revision:
        return EvidenceIntegrityResult(
            evidence_id=evidence.evidence_id,
            asset_id=evidence.asset_id,
            requirement_id=evidence.requirement_id,
            spec_revision=evidence.spec_revision,
            expected_revision=expected_revision,
            registered_sha256=evidence.sha256,
            computed_sha256=computed_sha,
            artifact_bytes_available=bytes_available,
            is_duplicate_id=is_dup,
            is_superseded=False,
            is_complete=evidence.is_complete,
            verified=False,
            status="REVISION_MISMATCH",
            detail=f"Evidence revision '{evidence.spec_revision}' != required '{expected_revision}'.",
        )

    if not bytes_available:
        return EvidenceIntegrityResult(
            evidence_id=evidence.evidence_id,
            asset_id=evidence.asset_id,
            requirement_id=evidence.requirement_id,
            spec_revision=evidence.spec_revision,
            expected_revision=expected_revision,
            registered_sha256=evidence.sha256,
            computed_sha256=None,
            artifact_bytes_available=False,
            is_duplicate_id=is_dup,
            is_superseded=False,
            is_complete=evidence.is_complete,
            verified=False,
            status="UNVERIFIED",
            detail="Digest format valid, but artifact bytes unavailable on disk; cannot certify VERIFIED.",
        )

    return EvidenceIntegrityResult(
        evidence_id=evidence.evidence_id,
        asset_id=evidence.asset_id,
        requirement_id=evidence.requirement_id,
        spec_revision=evidence.spec_revision,
        expected_revision=expected_revision,
        registered_sha256=evidence.sha256,
        computed_sha256=computed_sha,
        artifact_bytes_available=True,
        is_duplicate_id=is_dup,
        is_superseded=False,
        is_complete=evidence.is_complete,
        verified=True,
        status="VERIFIED",
        detail="Actual artifact bytes match registered SHA-256 and document revision.",
    )


def evaluate_project_evidence_integrity(
    project: ProjectCreate,
    *,
    artifact_dir: Path | None = None,
) -> list[EvidenceIntegrityResult]:
    """Evaluate all registered project evidence artifacts using canonical rules."""
    dups, superseded = _detect_duplicates_and_superseded(project)
    req_revs = {r.requirement_id: r.required_spec_revision for r in project.requirements}
    return [
        evaluate_evidence_artifact(
            e,
            e.evidence_id,
            expected_revision=req_revs.get(e.requirement_id),
            artifact_dir=artifact_dir,
            duplicate_ids=dups,
            superseded_ids=superseded,
        )
        for e in project.evidence
    ]


def evaluate_evidence_by_id(
    project: ProjectCreate,
    evidence_id: str,
    *,
    expected_revision: str | None = None,
    artifact_dir: Path | None = None,
) -> EvidenceIntegrityResult:
    """Resolve and evaluate a single evidence ID against a project using canonical rules."""
    dups, superseded = _detect_duplicates_and_superseded(project)
    req_revs = {r.requirement_id: r.required_spec_revision for r in project.requirements}
    evd = next((e for e in project.evidence if e.evidence_id == evidence_id), None)
    exp_rev = expected_revision if expected_revision is not None else (
        req_revs.get(evd.requirement_id) if evd is not None else None
    )
    return evaluate_evidence_artifact(
        evd,
        evidence_id,
        expected_revision=exp_rev,
        artifact_dir=artifact_dir,
        duplicate_ids=dups,
        superseded_ids=superseded,
    )
