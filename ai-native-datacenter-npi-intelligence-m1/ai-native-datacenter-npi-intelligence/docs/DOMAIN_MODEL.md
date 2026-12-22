# DataCenter IQ — Domain Model

## Asset & Traceability Hierarchy

Every engineering finding and corrective action traces back through a strict hierarchy to its physical asset, requirement, test execution, and SHA-256-hashed evidence artifact:

```text
Organization
  └── Program (e.g., DC-001)
       └── Site (e.g., Austin)
            └── Facility (e.g., Building-01)
                 └── System (e.g., Electrical)
                      └── Subsystem (e.g., UPS)
                           └── Asset (e.g., UPS-001)
                                ├── Requirement (e.g., UPS-R-001)
                                ├── EvidenceArtifact (SHA-256 + Cx Level + Spec Rev)
                                │    └── Measurement (value, unit, UTC timestamp, limits)
                                ├── Finding (deterministic, advisory-only)
                                ├── Action (assigned owner role + due window)
                                └── Approval (authenticated human decision)
```

## Commissioning (Cx) Levels

| Level | Code | Description |
| :--- | :--- | :--- |
| Level 1 | `L1_FAT` | Factory Acceptance / Witness Testing |
| Level 2 | `L2_RECEIPT` | Site Receipt, Inspection & Red-Tag Verification |
| Level 3 | `L3_PRE_FUNC` | Pre-Functional Checks & Energization Readiness |
| Level 4 | `L4_FPT` | Functional Performance Testing |
| Level 5 | `L5_IST` | Integrated Systems Testing (Full Facility Failover) |

## Data Integrity Rules

- Every `Measurement` requires a non-empty `unit`, timezone-aware UTC `recorded_at`, and `asset_id`.
- Every `EvidenceArtifact` requires a 64-character lowercase SHA-256 digest (`sha256`).
- Every non-missing `Finding` must cite at least one `evidence_id` and its `sha256` hash.
