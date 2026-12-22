# DataCenter IQ (`ai-native-datacenter-npi-intelligence`)

**AI-Native Data Center NPI & Infrastructure Intelligence** — a deterministic-first engineering readiness and commissioning governance platform for hyperscale data center hardware programs.

> **Core Architectural Principle:** AI assists engineers in interpreting evidence and prioritizing risks. It never invents evidence, replaces deterministic acceptance criteria, or autonomously authorizes safety-critical equipment transitions.

## Milestone 1: Deterministic Readiness Foundation

Milestone 1 establishes the core domain contracts, governance invariants, and an end-to-end synthetic commissioning evaluation workflow (`DC-001` / `UPS-001`) with **zero LLM dependencies**:

- **Typed Domain Contracts (`core/schemas.py`)**: Strict Pydantic v2 schemas for `Project`, `Asset`, `Requirement`, `EvidenceArtifact`, `Measurement`, `Finding`, `Action`, `Approval`, and `ReadinessReport`, including L1–L5 Commissioning (`Cx`) levels, SHA-256 provenance, and UTC timestamp/unit enforcement.
- **Deterministic Readiness Engine (`engineering/readiness_engine.py`)**: Evaluates asset requirements against registered evidence for missing packages, incomplete test execution, spec revision mismatches, expired instrument calibration, and out-of-spec measurements.
- **Governance Invariants (`governance/gate_policy.py`)**: Enforces evidence provenance on every finding, prevents missing documentation from passing, blocks unauthorized roles (including `AI_AGENT`), and requires explicit human authority for controlled gate transitions.
- **Synthetic Program Fixture (`data/dc001_ups_sample.json`)**: Fictional `DC-001` Austin Building-01 UPS commissioning dataset explicitly flagged as synthetic.

## Quick Start

```bash
python3 -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -e ".[dev]"

# Run the DC-001 UPS-001 deterministic readiness demo
python3 examples/run_dc001_readiness.py

# Run unit & governance invariant tests
pytest -v
```

## Repository Layout

```text
ai-native-datacenter-npi-intelligence/
├── docs/
│   ├── PRODUCT_CHARTER.md
│   └── DOMAIN_MODEL.md
├── core/
│   └── schemas.py
├── engineering/
│   └── readiness_engine.py
├── governance/
│   └── gate_policy.py
├── data/
│   └── dc001_ups_sample.json
├── examples/
│   └── run_dc001_readiness.py
├── tests/
│   └── test_readiness_gate.py
└── .github/workflows/ci.yml
```

## Non-Goals & Safety Boundaries

- Does **not** directly control electrical, cooling, or facility equipment.
- Does **not** issue regulatory certifications or autonomously approve energization/commissioning gates.
- Does **not** treat missing documentation as successful validation.
- Uses exclusively synthetic data in this public portfolio repository.
