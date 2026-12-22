import React, { useEffect, useState } from "react";

interface AssetScore {
  asset_id: string;
  asset_name: string;
  npi_readiness_score: number;
  gate_status: string;
}

interface NPIReadiness {
  project_id: string;
  overall_npi_score: number;
  overall_gate_status: string;
  config_conflict_count: number;
  open_critical_items: number;
  asset_scores: AssetScore[];
}

export default function App() {
  const [npi, setNpi] = useState<NPIReadiness | null>(null);

  useEffect(() => {
    fetch("/api/v1/projects/DC-001/npi/readiness")
      .then((r) => r.json())
      .then(setNpi)
      .catch(console.error);
  }, []);

  if (!npi) return <div style={{ padding: 24 }}>Loading DataCenter IQ...</div>;

  return (
    <main style={{ fontFamily: "Inter, sans-serif", padding: 24, maxWidth: 1100, margin: "0 auto" }}>
      <h1>DataCenter IQ — {npi.project_id}</h1>
      <p>
        Overall Gate: <strong>{npi.overall_gate_status}</strong> | NPI Score:{" "}
        <strong>{npi.overall_npi_score}/100</strong> | Conflicts: {npi.config_conflict_count} |
        Open Critical: {npi.open_critical_items}
      </p>
      <table style={{ width: "100%", borderCollapse: "collapse" }}>
        <thead>
          <tr>
            <th align="left">Asset</th>
            <th align="left">Name</th>
            <th align="right">NPI Score</th>
            <th align="left">Gate Status</th>
          </tr>
        </thead>
        <tbody>
          {npi.asset_scores.map((a) => (
            <tr key={a.asset_id}>
              <td>{a.asset_id}</td>
              <td>{a.asset_name}</td>
              <td align="right">{a.npi_readiness_score}</td>
              <td>{a.gate_status}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </main>
  );
}
