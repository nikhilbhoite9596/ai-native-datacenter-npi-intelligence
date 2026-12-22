/* DataCenter IQ v1.4.0 — Modular Enterprise Client Workbench
 * Dual-Mode Runtime: LIVE_API (FastAPI connected) | STATIC_DEMO (GitHub Pages snapshot)
 * Preserves exact v1.4.0 validated backend calculation parity & all Nikhil Bhoite watermarks.
 */
(function () {
  "use strict";

  const APP_VERSION = "1.5.2";
  const ASHRAE_LIMITS = { W17: 17.0, W27: 27.0, W32: 32.0, W45: 45.0 };
  const IEEE_519_VTHD = { "<=1kV": 8.0, "1kV-69kV": 5.0, "69kV-161kV": 2.5 };
  const ENCLOSURE_FACTORS = { OPEN: 1.0, NEMA_1: 1.0, NEMA_3R: 0.96, NEMA_12: 0.92, NEMA_4X: 0.90 };
  const AUTHORIZED_APPROVAL_ROLES = new Set([
    "COMMISSIONING_LEAD",
    "INFRASTRUCTURE_DIRECTOR",
    "ELECTRICAL_PE",
    "PROGRAM_MANAGER",
  ]);
  const AUTHORIZED_WAIVER_ROLES = new Set(["COMMISSIONING_LEAD", "INFRASTRUCTURE_DIRECTOR"]);
  const FRIENDLY_NAMES = {
    "SWG-001": "Main Power Switchgear",
    "UPS-001": "Backup Battery Power",
    "CDU-001": "Liquid Cooling Pump Unit",
    "RCK-001": "AI Server Rack (120 kW)",
  };
  const ASSET_ORDER = ["UPS-001", "SWG-001", "CDU-001", "RCK-001"];

  const NAV_DOMAINS = [
    { id: "g-overview", label: "1. Overview", items: [
      { id: "exec-dashboard", label: "Executive Dashboard", icon: "layout-dashboard" },
      { id: "mission-control", label: "Mission Control", icon: "radar" },
    ]},
    { id: "g-npi", label: "2. NPI Management", items: [
      { id: "npi-projects", label: "Projects", icon: "folder-kanban" },
      { id: "npi-requirements", label: "Requirements", icon: "list-checks" },
      { id: "npi-assets", label: "Asset Readiness", icon: "cpu" },
    ]},
    { id: "g-sup", label: "3. Supplier Engineering", items: [
      { id: "sup-qual", label: "Supplier Qualification", icon: "shield-check" },
      { id: "sup-quality", label: "Supplier Quality", icon: "award" },
      { id: "sup-capa", label: "NCR / CAPA", icon: "clipboard-x" },
    ]},
    { id: "g-inf", label: "4. Infrastructure", items: [
      { id: "inf-electrical", label: "Electrical Engineering", icon: "zap" },
      { id: "inf-mechanical", label: "Mechanical Engineering", icon: "cog" },
      { id: "inf-thermal", label: "Thermal Engineering", icon: "thermometer" },
    ]},
    { id: "g-cx", label: "5. Commissioning", items: [
      { id: "cx-plans", label: "Commissioning Plans", icon: "git-branch" },
      { id: "cx-testing", label: "Testing", icon: "flask-conical" },
      { id: "cx-deficiencies", label: "Deficiencies", icon: "alert-triangle" },
      { id: "cx-handover", label: "Handover", icon: "check-circle-2" },
    ]},
    { id: "g-risk", label: "6. Risk Intelligence", items: [
      { id: "risk-register", label: "Risk Register", icon: "shield-alert" },
      { id: "risk-analytics", label: "Risk Analytics", icon: "activity" },
    ]},
    { id: "g-evd", label: "7. Evidence Center", items: [
      { id: "evd-docs", label: "Documents", icon: "file-text" },
      { id: "evd-trace", label: "Evidence Traceability", icon: "fingerprint" },
    ]},
    { id: "g-ai", label: "8. AI Intelligence", items: [
      { id: "ai-workspace", label: "Agent Workspace", icon: "bot" },
      { id: "ai-findings", label: "Specialist Findings", icon: "sparkles" },
      { id: "ai-critic", label: "Independent Critic", icon: "scale" },
    ]},
    { id: "g-gov", label: "9. Governance", items: [
      { id: "gov-approvals", label: "Approvals", icon: "stamp" },
      { id: "gov-waivers", label: "Waivers", icon: "file-warning" },
      { id: "gov-audit", label: "Audit Trail", icon: "history" },
    ]},
    { id: "g-adm", label: "10. Administration", items: [
      { id: "adm-config", label: "Configuration", icon: "settings", planned: true },
      { id: "adm-roles", label: "Roles", icon: "users", planned: true },
    ]},
  ];

  const ASSET_DETAIL_TABS = [
    "Overview", "Technical Specs", "Requirements", "Supplier Docs", "Installation",
    "Validation", "Commissioning", "Open Risks", "Evidence (SHA-256)", "Approval History",
  ];

  const state = {
    runtimeMode: "STATIC_DEMO", // LIVE_API | STATIC_DEMO
    apiBase: (window.DCIQ_API_BASE || readStorage("dciq_api_base", "")).replace(/\/$/, ""),
    snapshot: null,
    manifest: null,
    healthInfo: null,
    view: "mission-control",
    detailAssetId: null,
    detailTab: "Overview",
    mode: readStorage("dciq_ux_mode", "guided"),
    theme: readStorage("dciq_theme", "dark"),
    persona: readStorage("dciq_persona", "executive"),
    sidebarCollapsed: false,
    collapsedGroups: new Set(),
    quickStartDismissed: false,
    remed: { "UPS-001": false, "SWG-001": false, "CDU-001": false, "RCK-001": false },
    injectionPreview: false,
    selectedAgent: "Evidence Reviewer",
    tableFilters: {
      attention: "", attentionSev: "ALL", sortKey: "severity", sortAsc: true,
      risk: "", evidence: "", trace: "",
      supQ: "", supStatus: "ALL", supSort: "supplier_id", supAsc: true,
    },
    selectedTraceId: "TRACE-COOLING-CDU-PIP",
    pump: {
      h0: 360, a: 0.000045, hs: 40, k: 0.00006, qReq: 1500,
      bepMin: 1400, bepMax: 1900, npsha: 4.5, npshr: 3.0,
      glycolPct: 0, glycolCurve: false, lastApiResult: null,
    },
    auditLog: [],
    pendingGovAction: null,
    tourIdx: -1,
    // Fail-closed v1.4 validated electrical inputs (4 study flags default FALSE)
    el: {
      mod: 5, load: 1200, vthd: 2.0, itdd: 3.5, fault: 70, aic: 100, amb: 40,
      pcc: "MV-BUS-A", vclass: "1kV-69kV", iscIl: 30, alt: 150, encl: "NEMA_1", mfg: 1.0,
      maint: false, spof: false,
      studyShortTime: false, studyPeak: false, studyCoord: false, studyArc: false,
      lastApiResult: null,
    },
    // Fail-closed v1.4 validated thermal inputs (temp_stabilized defaults FALSE)
    th: {
      ashrae: "W32", medium: "HYDROSTATIC", load: 1000, sup: 27.5, dt: 10.0,
      nomCdu: 1500, redCdu: 1250, cfgFlow: 1550,
      loopDp: 110, filterDp: 20, foulingDp: 15, pumpHead: 200,
      procId: "PROC-HYDRO-001", tempStab: false, gaugeAcc: 0.25,
      pInit: 400, pFin: 399.0, hold: 120,
      lastApiResult: null,
    },
  };

  function readStorage(key, fallback) {
    try { return localStorage.getItem(key) || fallback; } catch (_e) { return fallback; }
  }
  function writeStorage(key, val) {
    try { localStorage.setItem(key, val); } catch (_e) { /* noop */ }
  }
  function esc(s) {
    return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }
  function icon(name) { return `<i data-lucide="${esc(name)}"></i>`; }
  function refreshIcons() { if (window.lucide && typeof window.lucide.createIcons === "function") window.lucide.createIcons(); }
  function cssVar(name) { return getComputedStyle(document.documentElement).getPropertyValue(name).trim(); }
  function apiUrl(path) { return `${state.apiBase}${path}`; }
  function gateLabel(gate) {
    if (state.mode === "guided") {
      return gate === "ELIGIBLE_FOR_HUMAN_APPROVAL" ? "READY — Awaiting Human Sign-Off" : "STOP — Not Safe to Launch";
    }
    return gate;
  }
  function pillClass(status) {
    if (["VERIFIED", "QUALIFIED", "ELIGIBLE_FOR_HUMAN_APPROVAL", "ALLOWED", "COVERED", "SIGNED", "CLOSED"].includes(status)) return "pill-ok";
    if (["CONDITIONAL", "WARNING", "MAJOR", "PENDING", "INCOMPLETE", "REVIEW_REQUIRED", "PLANNED", "REQUIRED"].includes(status)) return "pill-warn";
    if (["CRITICAL_BLOCK", "FAILED", "QUALITY_HOLD", "DISQUALIFIED", "CRITICAL", "DENIED", "MISSING", "CONFLICTING_REVISION", "BLOCKED", "OPEN"].includes(status)) return "pill-danger";
    return "pill-info";
  }

  function computePumpOperatingPointLocal() {
    const p = state.pump;
    const headDelta = p.h0 - p.hs;
    const denom = p.a + p.k;
    const valid = headDelta > 0 && denom > 0;
    const qOp = valid ? Math.sqrt(headDelta / denom) : 0;
    const hOp = valid ? p.hs + p.k * qOp * qOp : p.h0;
    const npshMargin = p.npsha - p.npshr;
    const flowOk = valid && qOp >= p.qReq;
    const bepOk = valid && qOp >= p.bepMin && qOp <= p.bepMax;
    const npshOk = npshMargin >= 0.5;
    const glycolOk = p.glycolPct === 0 || p.glycolCurve;
    const checks = [
      { lbl: "Operating Flow", val: `${qOp.toFixed(0)} L/min`, lim: `Req ≥${p.qReq} L/min`, ok: flowOk },
      { lbl: "BEP Window", val: `${qOp.toFixed(0)} L/min`, lim: `[${p.bepMin}, ${p.bepMax}]`, ok: bepOk },
      { lbl: "NPSH Margin", val: `${npshMargin.toFixed(2)} m`, lim: "≥0.50 m", ok: npshOk },
      { lbl: "Glycol Curve", val: `${p.glycolPct.toFixed(0)}%`, lim: glycolOk ? (p.glycolPct === 0 ? "Water OK" : "Adjusted") : "Missing Curve", ok: glycolOk },
    ];
    return { qOp, hOp, valid, npshMargin, flowOk, bepOk, npshOk, glycolOk, checks, mathOk: checks.every((c) => c.ok), provenance: "js-parity-fallback-v1.5" };
  }

  async function runPumpViaApi() {
    if (state.runtimeMode !== "LIVE_API") return;
    const p = state.pump;
    try {
      const resp = await fetch(apiUrl("/api/v1/calculations/mechanical/pump-operating-point"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          equipment_id: "MECH-PMP-001", asset_id: "CDU-001",
          pump_shutoff_head_kpa: p.h0, pump_curve_coeff_a: p.a,
          static_head_kpa: p.hs, system_resistance_coeff_k: p.k,
          required_flow_lpm: p.qReq, bep_min_lpm: p.bepMin, bep_max_lpm: p.bepMax,
          npsh_available_m: p.npsha, npsh_required_m: p.npshr,
          glycol_pct: p.glycolPct, glycol_adjusted_curve_provided: p.glycolCurve,
        }),
      });
      if (resp.ok) {
        state.pump.lastApiResult = await resp.json();
        const ok = state.pump.lastApiResult.human_approval.calculation_mathematically_acceptable;
        showToast(`Live API Pump Solver: ${ok ? "MATH PASS" : "CHECK FAILED"} (eng_approved=false)`);
        render();
      }
    } catch (_err) {
      showToast("Live API pump call failed — showing parity fallback.");
    }
  }

  /* ---------------- Exact v1.4 Validated Formulas (Parity with Backend) ---------------- */
  function ieee519TddLimit(vclass, iscIl) {
    if (vclass === "69kV-161kV") {
      if (iscIl < 20) return 2.5;
      if (iscIl < 50) return 4.0;
      if (iscIl < 100) return 6.0;
      if (iscIl < 1000) return 7.5;
      return 10.0;
    }
    if (iscIl < 20) return 5.0;
    if (iscIl < 50) return 8.0;
    if (iscIl < 100) return 12.0;
    if (iscIl < 1000) return 15.0;
    return 20.0;
  }
  function waterCp(tMean) {
    const dt = tMean - 32.0;
    return 4.178 + 0.000028 * (dt * dt);
  }
  function waterDensity(tMean) {
    return 1.0003 - 0.00005 * tMean - 0.0000039 * (tMean * tMean);
  }

  function computeElectricalLocal() {
    const e = state.el;
    const activeMods = e.maint && e.mod > 2 ? e.mod - 2 : e.mod - 1;
    const postFailKw = activeMods * 500;
    const marginPct = ((postFailKw - e.load) / postFailKw) * 100;
    const loadingPct = (e.load / postFailKw) * 100;
    const kva = e.load / 0.95;
    const lineAmps = (e.load * 1000) / (Math.sqrt(3) * 480 * 0.95);
    const vLim = IEEE_519_VTHD[e.vclass] ?? 5.0;
    const iLim = ieee519TddLimit(e.vclass, e.iscIl);
    const faultSuitable = e.aic >= e.fault;
    const faultReservePct = ((e.aic - e.fault) / e.aic) * 100;
    const studiesOk = e.studyShortTime && e.studyPeak && e.studyCoord && e.studyArc;
    const fTemp = Math.max(0, 1 - Math.max(0, e.amb - 40) * 0.01);
    const fAlt = Math.max(0, 1 - (Math.max(0, e.alt - 1000) / 100) * 0.01);
    const fEncl = ENCLOSURE_FACTORS[e.encl] ?? 1.0;
    const fTot = Math.max(0, fTemp * fAlt * fEncl * e.mfg);
    const deratedA = 2000 * fTot;
    const n1Ok = marginPct >= 15 && loadingPct <= 100 && !e.spof;
    const checks = [
      { lbl: "N+1 & Path", val: `${marginPct.toFixed(1)}%`, lim: e.spof ? "SPOF Flagged" : `≥15% · ${kva.toFixed(0)} kVA`, ok: n1Ok },
      { lbl: "Voltage THD", val: `${e.vthd.toFixed(1)}%`, lim: `≤${vLim.toFixed(1)}% (${e.vclass})`, ok: e.vthd <= vLim },
      { lbl: "Current TDD", val: `${e.itdd.toFixed(1)}%`, lim: `≤${iLim.toFixed(1)}% (Isc/IL ${e.iscIl})`, ok: e.itdd <= iLim },
      { lbl: "AIC & 4 Studies", val: `${(e.aic - e.fault).toFixed(0)} kA`, lim: studiesOk ? `AIC OK (${faultReservePct.toFixed(0)}% res)` : "Studies Incomplete", ok: faultSuitable && studiesOk },
      { lbl: "Busbar Derated", val: `${lineAmps.toFixed(0)} A`, lim: `≤${deratedA.toFixed(0)} A (f=${fTot.toFixed(2)})`, ok: lineAmps <= deratedA },
    ];
    return {
      engine_version: "1.4.0-validated",
      calculation_provenance: "js-parity-fallback-v1.4",
      vLim, iLim, lineAmps, deratedA, fTot, marginPct, faultReservePct, studiesOk, checks,
      allOk: checks.every((c) => c.ok),
    };
  }

  function computeThermalLocal() {
    const t = state.th;
    const maxTemp = ASHRAE_LIMITS[t.ashrae];
    const tMean = t.sup + t.dt / 2;
    const cp = waterCp(tMean);
    const rho = waterDensity(tMean);
    const reqLpm = (t.load / (cp * t.dt) / rho) * 60;
    const redMarginPct = ((t.redCdu - t.load) / t.redCdu) * 100;
    const totalDp = t.loopDp + t.filterDp + t.foulingDp;
    const headMarginKpa = t.pumpHead - totalDp;
    const headMarginPct = (headMarginKpa / t.pumpHead) * 100;
    const decayKpa = t.pInit - t.pFin;
    const decayRate = decayKpa / (t.hold / 60);
    const okTemp = t.sup <= maxTemp;
    const okFlow = t.cfgFlow >= reqLpm;
    const okCap = t.redCdu >= t.load && redMarginPct >= 15;
    const okHead = headMarginPct >= 15;
    const okLeak = t.tempStab && t.gaugeAcc <= 2.0 && decayKpa >= 0 && decayKpa <= 2.0 && decayRate <= 1.0;
    const checks = [
      { lbl: `${t.ashrae} Supply`, val: `${t.sup.toFixed(1)}°C`, lim: `≤${maxTemp}°C`, ok: okTemp },
      { lbl: "Flow Balance", val: `${t.cfgFlow.toFixed(0)} LPM`, lim: `Req ${reqLpm.toFixed(0)} (Cp=${cp.toFixed(3)})`, ok: okFlow },
      { lbl: "N+1 CDU Margin", val: `${redMarginPct.toFixed(1)}%`, lim: `Avail ${t.redCdu} kW`, ok: okCap },
      { lbl: "Pressure-Head Margin", val: `${headMarginPct.toFixed(1)}%`, lim: `${totalDp.toFixed(0)}/${t.pumpHead} kPa`, ok: okHead },
      { lbl: "Leak Procedure", val: `${decayKpa.toFixed(1)} kPa`, lim: t.tempStab ? `${decayRate.toFixed(2)} kPa/hr` : "Temp Unstabilized", ok: okLeak },
    ];
    return {
      engine_version: "1.4.0-validated",
      calculation_provenance: "js-parity-fallback-v1.4",
      maxTemp, maxSafeLoad: t.redCdu * 0.85, tMean, cp, rho, reqLpm, totalDp, headMarginPct, decayKpa, decayRate,
      okTemp, okCap, checks, allOk: checks.every((c) => c.ok),
    };
  }

  /* ---------------- Runtime & Live Backend Calls ---------------- */
  async function runElectricalViaApi() {
    if (state.runtimeMode !== "LIVE_API") return;
    const e = state.el;
    try {
      const resp = await fetch(apiUrl("/api/v1/calculations/electrical/validated"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          asset_id: "SWG-001", total_modules: e.mod, module_capacity_kw: 500,
          required_capacity_kw: e.load, maintenance_operating_condition: e.maint,
          single_point_of_failure_risk: e.spof, pcc_location: e.pcc,
          voltage_class: e.vclass, isc_il_ratio: e.iscIl,
          voltage_thd_pct: e.vthd, current_tdd_pct: e.itdd,
          available_fault_current_ka: e.fault, switchgear_aic_rating_ka: e.aic,
          short_time_withstand_verified: e.studyShortTime, peak_withstand_verified: e.studyPeak,
          coordination_study_verified: e.studyCoord, arc_flash_study_verified: e.studyArc,
          ambient_temp_c: e.amb, busbar_rated_amps: 2000, altitude_m: e.alt,
          enclosure_type: e.encl, manufacturer_curve_factor: e.mfg,
        }),
      });
      if (resp.ok) {
        state.el.lastApiResult = await resp.json();
        showToast(`Live API Electrical: ${state.el.lastApiResult.status} (${state.el.lastApiResult.engine_version})`);
        render();
      }
    } catch (_err) {
      showToast("Live API call failed — showing parity fallback.");
    }
  }

  async function runThermalViaApi() {
    if (state.runtimeMode !== "LIVE_API") return;
    const t = state.th;
    try {
      const resp = await fetch(apiUrl("/api/v1/calculations/thermal/validated"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          asset_id: "CDU-001", ashrae_class: t.ashrae, supply_temp_c: t.sup, delta_t_c: t.dt,
          connected_load_kw: t.load * 1.1, design_peak_load_kw: t.load, actual_operating_load_kw: t.load * 0.85,
          nominal_cdu_capacity_kw: t.nomCdu, available_redundant_capacity_kw: t.redCdu,
          configured_flow_lpm: t.cfgFlow, loop_dp_kpa: t.loopDp, filter_dp_kpa: t.filterDp,
          fouling_allowance_kpa: t.foulingDp, pump_head_at_required_flow_kpa: t.pumpHead,
          test_procedure_id: t.procId, test_medium: t.medium, temp_stabilized: t.tempStab,
          instrument_accuracy_kpa: t.gaugeAcc, leak_test_initial_pressure_kpa: t.pInit,
          leak_test_final_pressure_kpa: t.pFin, hold_duration_min: t.hold,
        }),
      });
      if (resp.ok) {
        state.th.lastApiResult = await resp.json();
        showToast(`Live API Thermal: ${state.th.lastApiResult.status} (${state.th.lastApiResult.engine_version})`);
        render();
      }
    } catch (_err) {
      showToast("Live API call failed — showing parity fallback.");
    }
  }

  async function submitEvidenceLive() {
    const id = document.getElementById("evd-in-id").value.trim();
    const title = document.getElementById("evd-in-title").value.trim();
    const assetId = document.getElementById("evd-in-asset").value;
    const reqId = document.getElementById("evd-in-req").value.trim();
    const rev = document.getElementById("evd-in-rev").value.trim();
    const content = document.getElementById("evd-in-content").value.trim();
    if (!id || !title || !content) { showToast("Fill ID, title, and content."); return; }
    const resp = await fetch(apiUrl("/api/v1/projects/DC-001/evidence"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        evidence_id: id, title, asset_id: assetId, requirement_id: reqId,
        cx_level: "L3_PRE_FUNC", spec_revision: rev, supplier_id: "SUP-001",
        raw_content: content, is_complete: true,
      }),
    });
    if (resp.ok) {
      const art = await resp.json();
      state.snapshot.project.evidence.push(art);
      await refreshLiveAudit();
      showToast(`Evidence ${art.evidence_id} stored (SHA-256)`);
      render();
    } else {
      showToast("Evidence rejected by backend validation.");
    }
  }

  async function refreshLiveAudit() {
    if (state.runtimeMode !== "LIVE_API") return;
    try {
      const r = await fetch(apiUrl("/api/v1/projects/DC-001/audit-events"));
      if (r.ok) {
        const rows = await r.json();
        state.auditLog = rows.map((e) => ({
          time: String(e.created_at).slice(11, 19),
          asset: e.target_id, role: e.actor_role, decision: e.event_type,
          outcome: e.outcome, reason: e.details,
        }));
      }
    } catch (_e) { /* keep current */ }
  }

  /* ---------------- Snapshot & Remediation Derivations ---------------- */
  function getAssetLive(assetId) {
    const fixed = Boolean(state.remed[assetId]);
    const base = state.snapshot.npi_readiness.asset_scores.find((a) => a.asset_id === assetId);
    const after = state.snapshot.remediation_model?.asset_scores_after?.[assetId];
    const chosen = fixed && after ? after : base;
    return { asset_id: assetId, fixed, score: chosen ? chosen.npi_readiness_score : 0, gate: chosen ? chosen.gate_status : "CRITICAL_BLOCK", base };
  }
  function getOverallLive() {
    const states = ASSET_ORDER.map((id) => getAssetLive(id));
    const avgScore = Math.round((states.reduce((s, a) => s + a.score, 0) / states.length) * 10) / 10;
    const blocked = states.filter((a) => a.gate !== "ELIGIBLE_FOR_HUMAN_APPROVAL").length;
    const conflicts = state.remed["RCK-001"] ? 0 : state.snapshot.npi_readiness.config_conflict_count;
    const openCrit = state.snapshot.open_items.filter((i) => i.severity === "CRITICAL" && !state.remed[i.asset_id]).length;
    const gate = blocked === 0 ? "ELIGIBLE_FOR_HUMAN_APPROVAL" : "CRITICAL_BLOCK";
    return { states, avgScore, blocked, conflicts, openCrit, gate, anySimulated: Object.values(state.remed).some(Boolean) };
  }

  function getThemePlotlyBase(extraMargin) {
    return {
      paper_bgcolor: "transparent", plot_bgcolor: "transparent",
      font: { color: cssVar("--chart-text") || "#CBD5E1", family: "Inter, sans-serif", size: 11.5 },
      margin: extraMargin || { t: 28, l: 48, r: 22, b: 56 },
      gridColor: cssVar("--chart-grid") || "rgba(148,163,184,0.14)",
      annotations: [{
        text: "© Nikhil Bhoite · DataCenter IQ",
        xref: "paper", yref: "paper", x: 0.99, y: 0,
        xanchor: "right", yanchor: "bottom", showarrow: false,
        font: { family: "JetBrains Mono", size: 9, color: cssVar("--chart-wm") || "rgba(148,163,184,0.48)" },
        yshift: -38,
      }],
    };
  }

  function showToast(msg) {
    const el = document.getElementById("toast");
    if (!el) return;
    el.textContent = msg; el.classList.add("show");
    clearTimeout(showToast._t);
    showToast._t = setTimeout(() => el.classList.remove("show"), 2600);
  }
  function closeConfirmModal() { document.getElementById("confirm-modal").classList.remove("open"); state.pendingGovAction = null; }

  async function confirmGovernanceExecution() {
    if (!state.pendingGovAction) return;
    const { asset, role, decision, rationale } = state.pendingGovAction;
    closeConfirmModal();

    if (state.runtimeMode === "LIVE_API") {
      try {
        const resp = await fetch(apiUrl(`/api/v1/projects/DC-001/assets/${asset}/approvals`), {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ approver_id: `ui-${role.toLowerCase()}`, approver_role: role, decision, rationale }),
        });
        if (resp.ok) {
          const res = await resp.json();
          await refreshLiveAudit();
          showToast(`Server persisted: ${res.allowed ? "ALLOWED" : "DENIED"}`);
          render();
          return;
        }
      } catch (_e) { /* fall back to local simulation */ }
    }

    const gate = getAssetLive(asset).gate;
    let outcome = "DENIED";
    let reason = "";
    if (rationale.length < 10) reason = "Denied: rationale must be at least 10 characters.";
    else if (!AUTHORIZED_APPROVAL_ROLES.has(role)) reason = `Denied: role '${role}' is not authorized.`;
    else if (decision === "REJECTED") { outcome = "REJECTED"; reason = `Rejected by ${role} at ${gate}.`; }
    else if (gate === "CRITICAL_BLOCK" && decision === "APPROVED") reason = "Denied: CRITICAL_BLOCK asset cannot be Approved directly.";
    else if (gate === "CRITICAL_BLOCK" && !AUTHORIZED_WAIVER_ROLES.has(role)) reason = `Denied: role '${role}' cannot issue waivers on CRITICAL_BLOCK.`;
    else { outcome = "ALLOWED"; reason = `Session-simulated ${decision} by ${role}.`; }
    state.auditLog.unshift({ time: new Date().toISOString().slice(11, 19), asset, role, decision, outcome, reason });
    showToast(`Local simulation: ${outcome}`);
    render();
  }

  /* ---------------- Sidebar & Runtime Badges ---------------- */
  function updateRuntimeStamps() {
    const badge = document.getElementById("runtime-badge");
    const foot = document.getElementById("footer-mode-stamp");
    const snapTs = state.snapshot ? state.snapshot.generated_at.slice(0, 19).replace("T", " ") + " UTC" : "—";
      const sha = state.manifest?.commit_sha_short || state.healthInfo?.commit_sha || "";
      const shaTxt = sha ? ` · ${sha}` : "";
      if (state.runtimeMode === "LIVE_API") {
      badge.textContent = `LIVE API v${APP_VERSION}${shaTxt}`;
      badge.className = "pill pill-ok runtime-badge";
      foot.textContent = `v${APP_VERSION}${shaTxt} · Live API · Snapshot ${snapTs}`;
    } else {
      badge.textContent = `STATIC SNAPSHOT v${APP_VERSION}${shaTxt}`;
      badge.className = "pill pill-warn runtime-badge";
      foot.textContent = `v${APP_VERSION}${shaTxt} · Static Snapshot · ${snapTs}`;
    }
  }

  function renderSidebar() {
    const live = getOverallLive();
    document.getElementById("sidebar-nav").innerHTML = NAV_DOMAINS.map((grp) => {
      const collapsed = state.collapsedGroups.has(grp.id);
      return `
        <div class="nav-group ${collapsed ? "group-collapsed" : ""}">
          <button class="nav-group-label" onclick="DCIQ.toggleGroup('${grp.id}')" aria-expanded="${!collapsed}">
            <span>${esc(grp.label)}</span>
            <span class="nav-group-caret">${collapsed ? "▸" : "▾"}</span>
          </button>
          <div class="nav-group-items">
            ${grp.items.map((it) => {
              const active = state.view === it.id && !state.detailAssetId;
              let badge = "";
              if (it.planned) badge = `<span class="nav-badge planned">Planned</span>`;
              else if (it.id === "cx-deficiencies" && live.openCrit > 0) badge = `<span class="nav-badge danger">${state.snapshot.commissioning.total_open_deficiencies}</span>`;
              else if (it.id === "sup-capa") badge = `<span class="nav-badge danger">${state.snapshot.suppliers_evidence.suppliers.reduce((s, x) => s + x.capa_overdue_count, 0)}</span>`;
              return `<button class="nav-item ${active ? "active" : ""}" onclick="DCIQ.navigate('${it.id}')" title="${esc(it.label)}">${icon(it.icon)}<span class="nav-label">${esc(it.label)}</span>${badge}</button>`;
            }).join("")}
          </div>
        </div>`;
    }).join("");
    const pill = document.getElementById("topbar-gate-pill");
    pill.textContent = gateLabel(live.gate);
    pill.className = "pill " + pillClass(live.gate);
    updateRuntimeStamps();
  }

  function pageHead(crumb, title, sub, rightHtml) {
    return `<div class="page-header"><div><div class="breadcrumb">${esc(crumb)}</div><h1 class="page-title">${esc(title)}</h1><p class="page-sub">${esc(sub)}</p></div><div style="display:flex; gap:8px; align-items:center; flex-wrap:wrap;">${rightHtml || ""}</div></div>`;
  }

  /* ---------------- DISTINCT EXECUTIVE DASHBOARD ---------------- */
  function renderExecutiveDashboard() {
    const live = getOverallLive();
    const crit = state.snapshot.open_items.filter((i) => i.severity === "CRITICAL").length;
    const major = state.snapshot.open_items.length - crit;
    return `
      ${pageHead(
        "Overview / Executive Dashboard",
        "DC-001 Program Executive Brief",
        `Strategic health, schedule exposure, and decisions required before energization · v${APP_VERSION}`,
        `<button class="btn-ghost" onclick="DCIQ.navigate('mission-control')">Open Engineering Mission Control →</button><span class="pill ${pillClass(live.gate)}">${esc(gateLabel(live.gate))}</span>`
      )}
      <section class="grid-4">
        <div class="kpi-card ${live.blocked ? "danger" : "ok"}" onclick="DCIQ.navigate('mission-control')">
          <div class="kpi-label">Program Health</div>
          <div class="kpi-value">${live.blocked ? "RED" : "GREEN"}</div>
          <div class="kpi-meta">${live.blocked}/4 critical systems gated</div>
        </div>
        <div class="kpi-card warn" onclick="DCIQ.navigate('cx-deficiencies')">
          <div class="kpi-label">Est. Schedule Impact</div>
          <div class="kpi-value">${live.blocked ? "2–4 wks" : "0 wks"}</div>
          <div class="kpi-meta">Driven by SUP-003 hold &amp; L4 re-test</div>
        </div>
        <div class="kpi-card danger" onclick="DCIQ.navigate('sup-capa')">
          <div class="kpi-label">Supplier Exposure</div>
          <div class="kpi-value">1 Hold</div>
          <div class="kpi-meta">SUP-003 · 4 NCRs · 1 overdue CAPA</div>
        </div>
        <div class="kpi-card info" onclick="DCIQ.navigate('npi-assets')">
          <div class="kpi-label">Readiness Score</div>
          <div class="kpi-value">${live.avgScore.toFixed(1)}%</div>
          <div class="kpi-meta">${crit} Critical + ${major} Major items</div>
        </div>
      </section>

      <section class="grid-2">
        <div class="card">
          <div class="card-head"><h2 class="card-title">${icon("compass")} Top 3 Executive Decisions Required</h2><span class="pill pill-danger">Action Needed</span></div>
          <div class="kv-row"><span><strong>1. Authorize RCK-001 BOM Baseline Freeze</strong><br><span class="card-sub">Supersede REV-1.0 and hold RackForge shipments until overdue CAPA closes.</span></span><button class="btn-ghost btn-sm" onclick="DCIQ.openAssetDetail('RCK-001')">Inspect</button></div>
          <div class="kv-row"><span><strong>2. Approve Feeder Rebalance Plan (SWG-001)</strong><br><span class="card-sub">Restore N+1 headroom from 11.2% to ≥15% prior to AI hall expansion.</span></span><button class="btn-ghost btn-sm" onclick="DCIQ.openAssetDetail('SWG-001')">Inspect</button></div>
          <div class="kv-row"><span><strong>3. Hold Energization Sign-Off Pending L4 Closure</strong><br><span class="card-sub">Resolve DEF-001 BMS alarm &amp; CDU-001 34.8°C supply temperature excursion.</span></span><button class="btn-ghost btn-sm" onclick="DCIQ.navigate('gov-approvals')">Governance</button></div>
        </div>
        <div class="card">
          <div class="card-head"><h2 class="card-title">${icon("trending-up")} Readiness Trajectory (Current vs. Remediated)</h2></div>
          <div id="plot-exec-traj" style="height:240px;"></div>
        </div>
      </section>
    `;
  }

  /* ---------------- MISSION CONTROL ---------------- */
  function renderMissionControl() {
    const live = getOverallLive();
    const gates = state.snapshot.lifecycle_gates.gates;
    const isGuided = state.mode === "guided";
    const attentionRows = state.snapshot.open_items
      .filter((i) => {
        const q = state.tableFilters.attention.trim().toLowerCase();
        return (state.tableFilters.attentionSev === "ALL" || i.severity === state.tableFilters.attentionSev) &&
          (!q || `${i.item_id} ${i.asset_id} ${i.description} ${i.owner_role}`.toLowerCase().includes(q));
      })
      .sort((a, b) => String(a[state.tableFilters.sortKey] ?? "").localeCompare(String(b[state.tableFilters.sortKey] ?? "")) * (state.tableFilters.sortAsc ? 1 : -1));
    const critCnt = attentionRows.filter((i) => i.severity === "CRITICAL").length;
    const majCnt = attentionRows.length - critCnt;
    const l3Ok = state.remed["UPS-001"] && state.remed["RCK-001"] && state.snapshot.mechanical.equipment_blocked === 0;
    const l4Ok = state.remed["UPS-001"] && state.remed["SWG-001"] && state.remed["CDU-001"];

    return `
      ${pageHead("Overview / Mission Control", isGuided ? "DC-001 Launch Readiness Overview" : "Mission Control — DC-001", `${state.snapshot.project.name} · v${APP_VERSION} · ${state.runtimeMode === "LIVE_API" ? "Live FastAPI" : "Static Snapshot"}`, `<span class="pill pill-info">Persona: ${esc(state.persona)}</span><span class="pill ${pillClass(live.gate)}">${esc(gateLabel(live.gate))}</span>`)}
      ${!state.quickStartDismissed ? `<div class="callout guided-only"><div><strong>Quick Start:</strong> Click any KPI card, equipment node, or run the 45s guided tour.</div><div style="display:flex; gap:6px;"><button class="btn btn-sm" onclick="DCIQ.startTour()">Start 45s Tour</button><button class="btn-ghost btn-sm" onclick="DCIQ.openAssetDetail('RCK-001')">Inspect RCK-001</button><button class="btn-ghost btn-sm" onclick="DCIQ.dismissQuickStart()">✕</button></div></div>` : ""}

      <section id="mc-kpis" class="kpi-grid">
        <button class="kpi-card ${live.avgScore >= 80 ? "ok" : "danger"}" onclick="DCIQ.navigate('npi-assets')"><div class="kpi-label">NPI Readiness Score</div><div class="kpi-value">${live.avgScore.toFixed(1)}<span style="font-size:13px; color:var(--text-muted);"> /100</span></div><div class="kpi-meta">${live.anySimulated ? "Simulated (Not Approved)" : "Baseline engine score"} →</div></button>
        <button class="kpi-card ${live.blocked === 0 ? "ok" : "danger"}" onclick="DCIQ.navigate('npi-assets')"><div class="kpi-label">Assets Blocked</div><div class="kpi-value">${live.blocked} / 4</div><div class="kpi-meta">Inspect asset gates →</div></button>
        <button class="kpi-card ${live.conflicts === 0 ? "ok" : "warn"}" onclick="DCIQ.navigate('npi-requirements')"><div class="kpi-label">Config Conflicts</div><div class="kpi-value">${live.conflicts}</div><div class="kpi-meta">BOM / revision mismatches →</div></button>
        <button class="kpi-card ${live.openCrit === 0 ? "ok" : "danger"}" onclick="DCIQ.navigate('cx-deficiencies')"><div class="kpi-label">Open Critical Items</div><div class="kpi-value">${live.openCrit}</div><div class="kpi-meta">${state.snapshot.open_items.length - state.snapshot.open_items.filter((i) => i.severity === "CRITICAL").length} Major also tracked below →</div></button>
        <button class="kpi-card ${live.blocked === 0 ? "ok" : "danger"}" onclick="DCIQ.navigate('cx-handover')"><div class="kpi-label">Handover Gate</div><div class="kpi-value" style="font-size:18px;">${live.blocked === 0 ? "ELIGIBLE" : "BLOCKED"}</div><div class="kpi-meta">${state.snapshot.mechanical.equipment_blocked} mech pending flush →</div></button>
      </section>

      <section id="mc-gates" class="card">
        <div class="card-head">
          <div><h2 class="card-title">${icon("git-branch")} Engineering Lifecycle Readiness (G0–G6 &amp; L1–L5)</h2><div class="card-sub">What-if toggles preview remediation — never equal to approved field closure.</div></div>
          <div style="display:flex; gap:6px;"><span class="pill ${live.anySimulated ? "pill-info" : "pill-warn"}">${live.anySimulated ? "Stage: 2. Simulated" : "Stage: 1. Proposed"}</span><button class="btn-ghost btn-sm" onclick="DCIQ.setAllRemed(false)">Reset</button><button class="btn btn-sm" onclick="DCIQ.setAllRemed(true)">Simulate All</button></div>
        </div>
        <div class="gate-strip" style="margin-bottom:10px;">
          ${gates.map((g) => {
            const simPass = g.gate_id === "G0" || (g.gate_id === "G1" && state.remed["RCK-001"]) || (g.gate_id === "G2" && state.remed["RCK-001"]) || (g.gate_id === "G3" && l3Ok) || (g.gate_id === "G4" && state.remed["SWG-001"] && state.remed["CDU-001"] && state.remed["UPS-001"]) || (g.gate_id === "G5" && state.remed["UPS-001"]) || (g.gate_id === "G6" && live.blocked === 0);
            const ok = g.progressed || simPass;
            return `<div class="stage-tile ${ok ? "ok" : "danger"}"><div class="stage-code">${esc(g.gate_id)}</div><div class="stage-name">${esc(g.gate_name)}</div><div class="stage-meta">${ok ? (g.progressed ? "CLEAR" : "SIM-CLEAR") : "BLOCKED"}</div></div>`;
          }).join("")}
        </div>
        <div class="remed-grid">
          ${[["UPS-001", "Close UPS-001 & DEF-001", "IR + L4 BMS fix"], ["SWG-001", "Rebalance SWG-001 Feeder", "N+1: 11.2% → 18.5%"], ["CDU-001", "Tune CDU-001 Valve Curve", "Supply 34.8°C → 27.5°C"], ["RCK-001", "Freeze RCK-001 REV-1.2", "Clear SUP-003 hold"]].map(([id, t, s]) => `<label class="remed-toggle ${state.remed[id] ? "on" : ""}"><input type="checkbox" ${state.remed[id] ? "checked" : ""} onchange="DCIQ.setRemed('${id}', this.checked)" /><span class="switch-ui"></span><div><div style="font-size:12px; font-weight:600;">${esc(t)}</div><div style="font-size:10.5px; color:var(--text-muted); font-family:var(--font-mono);">${esc(s)}</div></div></label>`).join("")}
        </div>
      </section>

      <section id="mc-twin" class="card">
        <div class="card-head"><h2 class="card-title">${icon("network")} DC-001 Building-01 Digital Twin</h2><span class="card-sub">Click any asset node to open its 10-tab Asset Detail View.</span></div>
        <div class="twin-wrap">${renderDigitalTwinSvg(live)}</div>
      </section>

      <section class="grid-2">
        <div class="card"><div class="card-head"><h2 class="card-title">${icon("bar-chart-3")} Asset NPI Readiness</h2><span class="card-sub">Target ≥ 80.0</span></div><div id="plot-mc-npi" style="height:265px;"></div></div>
        <div class="card"><div class="card-head"><h2 class="card-title">${icon("shield-alert")} Engineering Risk Matrix</h2><span class="card-sub">Severity vs. Likelihood</span></div><div id="plot-mc-risk" style="height:265px;"></div></div>
      </section>

      <section class="grid-2">
        <div class="card">
          <div class="card-head"><h2 class="card-title">${icon("alert-octagon")} Critical Engineering Attention</h2><span class="pill pill-danger">${critCnt} Critical${majCnt ? ` + ${majCnt} Major` : ""} (${attentionRows.length} Total)</span></div>
          <div class="table-toolbar">
            <input type="text" placeholder="Filter blockers..." style="max-width:200px; height:29px;" value="${esc(state.tableFilters.attention)}" oninput="DCIQ.setFilter('attention', this.value)" />
            <select style="max-width:130px; height:29px;" onchange="DCIQ.setFilter('attentionSev', this.value)"><option value="ALL" ${state.tableFilters.attentionSev === "ALL" ? "selected" : ""}>All Severities</option><option value="CRITICAL" ${state.tableFilters.attentionSev === "CRITICAL" ? "selected" : ""}>CRITICAL</option><option value="MAJOR" ${state.tableFilters.attentionSev === "MAJOR" ? "selected" : ""}>MAJOR</option></select>
          </div>
          <div class="table-wrap" style="max-height:300px;"><table><thead><tr><th class="sortable" onclick="DCIQ.sortAttention('item_id')">ID</th><th class="sortable" onclick="DCIQ.sortAttention('asset_id')">Asset</th><th class="sortable" onclick="DCIQ.sortAttention('severity')">Severity</th><th>Description</th></tr></thead><tbody>
            ${attentionRows.map((i) => `<tr><td class="mono"><code class="mono nowrap-id">${esc(i.item_id)}</code></td><td class="mono"><button class="btn-ghost btn-sm nowrap-id" onclick="DCIQ.openAssetDetail('${esc(i.asset_id)}')">${esc(i.asset_id)}</button></td><td><span class="pill ${state.remed[i.asset_id] ? "pill-ok" : pillClass(i.severity)}">${state.remed[i.asset_id] ? "SIM-CLEAR" : esc(i.severity)}</span></td><td>${esc(i.description)}</td></tr>`).join("")}
          </tbody></table></div>
        </div>
        <div class="card">
          <div class="card-head"><h2 class="card-title">${icon("activity")} Recent Engineering Activity</h2><button class="btn-ghost btn-sm" onclick="DCIQ.navigate('gov-audit')">Audit Trail →</button></div>
          <div class="kv-row"><span><strong>Mechanical Flush Pending</strong> <code class="mono">MECH-PIP-001</code></span><span class="pill pill-warn">PENDING</span></div>
          <div class="kv-row"><span><strong>Overdue CAPA Flagged</strong> <code class="mono">SUP-003</code></span><span class="pill pill-danger">CRITICAL</span></div>
          <div class="kv-row"><span><strong>Evidence Registered</strong> <code class="mono">EVD-RCK-001B</code></span><span class="pill pill-info">SHA-256</span></div>
          ${state.auditLog.slice(0, 5).map((e) => `<div class="kv-row"><span><strong>${esc(e.decision)}</strong> <code class="mono">${esc(e.asset)}</code> (${esc(e.role)})</span><span class="pill ${pillClass(e.outcome)}">${esc(e.outcome)}</span></div>`).join("")}
        </div>
      </section>
      <section>${renderLifecycleTraceCard()}</section>
    `;
  }

  function renderLifecycleTraceCard() {
    const traces = state.snapshot.lifecycle_traces?.traces || [];
    if (!traces.length) return `<div class="card"><div class="empty-state">No lifecycle trace data in snapshot.</div></div>`;
    const active = traces.find((t) => t.trace_id === state.selectedTraceId) || traces[0];
    return `
      <div class="card">
        <div class="card-head">
          <div><h2 class="card-title">${icon("git-merge")} End-to-End Issue Trace (v1.5)</h2><div class="card-sub">Blast radius: ${active.blast_radius_count} linked nodes/gates</div></div>
          <select style="max-width:210px; height:29px;" aria-label="Select issue trace" onchange="DCIQ.setTrace(this.value)">
            ${traces.map((t) => `<option value="${esc(t.trace_id)}" ${t.trace_id === active.trace_id ? "selected" : ""}>${esc(t.trace_id === "TRACE-COOLING-CDU-PIP" ? "CDU-001 / MECH-PIP-001" : "UPS-001 / SWG-001 / DEF-001")}</option>`).join("")}
          </select>
        </div>
          <div style="display:flex; flex-direction:column; gap:6px; max-height:300px; overflow-y:auto;">
          ${active.steps.map((s) => `<div class="kv-row" style="align-items:flex-start;"><span><strong class="mono">${s.step_number}. ${esc(s.stage)}</strong>${s.event_id ? ` <span class="hash-chip">${esc(s.event_id)}</span>` : ""}: ${esc(s.summary)}${s.actor ? ` <span style="font-size:10.5px; color:var(--text-muted);">(${esc(s.actor)} · ${esc(s.source_record)})</span>` : ""}</span><span class="pill ${s.status === "MISSING" ? "pill-warn" : s.status === "APPROVED_CLOSURE" ? "pill-ok" : s.status === "VERIFICATION_FAILED" ? "pill-danger" : "pill-info"}">${esc(s.status)}</span></div>`).join("")}
        </div>
      </div>`;
  }

  function renderDigitalTwinSvg(live) {
    const nodeBg = cssVar("--twin-node-bg") || "#111A2E";
    const textMain = cssVar("--text-primary") || "#F1F5F9";
    const textMuted = cssVar("--text-muted") || "#94A3B8";
    const byId = Object.fromEntries(live.states.map((s) => [s.asset_id, s]));
    const colorOf = (id) => (byId[id].gate === "ELIGIBLE_FOR_HUMAN_APPROVAL" ? "#10B981" : "#EF4444");
    const metricOf = (id) => ({
      "SWG-001": state.remed["SWG-001"] ? "N+1: 18.5% (PASS)" : "N+1: 11.2% (<15%)",
      "UPS-001": state.remed["UPS-001"] ? "IR Signed · DEF Closed" : "DEF-001 · Missing IR",
      "CDU-001": state.remed["CDU-001"] ? "Supply: 27.5°C (W32)" : "Supply: 34.8°C (>32°C)",
      "RCK-001": state.remed["RCK-001"] ? "REV-1.2 · SUP-003 OK" : "BOM Conflict · Hold",
    }[id]);
    return `<svg viewBox="0 0 820 345" width="100%" style="display:block; max-height:365px;">
      <defs>
        <marker id="mp" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="#2563EB"/></marker>
        <marker id="ms" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="#06B6D4"/></marker>
        <marker id="mr" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="#F43F5E"/></marker>
      </defs>
      <path d="M118 102 L176 102" stroke="#2563EB" stroke-width="2.2" fill="none" class="flow-dash" marker-end="url(#mp)"/>
      <path d="M336 102 L384 102" stroke="#2563EB" stroke-width="2.2" fill="none" class="flow-dash" marker-end="url(#mp)"/>
      <path d="M540 102 L592 102 L592 142 L606 142" stroke="#2563EB" stroke-width="2.2" fill="none" class="flow-dash" marker-end="url(#mp)"/>
      <path d="M144 268 L296 268" stroke="#06B6D4" stroke-width="2" fill="none" class="flow-dash" marker-end="url(#ms)"/>
      <path d="M466 258 L592 258 L592 206 L606 206" stroke="#06B6D4" stroke-width="2.4" fill="none" class="flow-dash" marker-end="url(#ms)"/>
      <path d="M606 226 L576 226 L576 286 L466 286" stroke="#F43F5E" stroke-width="2" fill="none" class="flow-dash" marker-end="url(#mr)"/>
      <rect x="30" y="72" width="88" height="60" rx="8" fill="${nodeBg}" stroke="#2563EB" stroke-width="1.5"/>
      <text x="74" y="98" text-anchor="middle" fill="${textMain}" font-family="JetBrains Mono" font-size="11" font-weight="700">GRID</text>
      <text x="74" y="114" text-anchor="middle" fill="${textMuted}" font-family="JetBrains Mono" font-size="9">13.8 kV</text>
      <rect x="30" y="238" width="114" height="60" rx="8" fill="${nodeBg}" stroke="#06B6D4" stroke-width="1.5"/>
      <text x="87" y="264" text-anchor="middle" fill="${textMain}" font-family="JetBrains Mono" font-size="10.5" font-weight="700">CHW PLANT</text>
      <text x="87" y="280" text-anchor="middle" fill="${textMuted}" font-family="JetBrains Mono" font-size="9">Primary Loop</text>
      ${[["SWG-001", 178, 60, 158, 84, "L4_FPT"], ["UPS-001", 386, 60, 154, 84, "L4_FPT"], ["CDU-001", 298, 226, 168, 84, "L4_FPT"], ["RCK-001", 608, 114, 180, 148, "L3_PRE_FUNC"]].map(([id, x, y, w, h, cx]) => {
        const c = colorOf(id);
        return `<g class="twin-node" onclick="DCIQ.openAssetDetail('${id}')">
          <rect class="node-box" x="${x}" y="${y}" width="${w}" height="${h}" rx="9" fill="${nodeBg}" stroke="${c}" stroke-width="1.8"/>
          <text x="${x + 12}" y="${y + 22}" fill="${textMain}" font-family="JetBrains Mono" font-size="12" font-weight="700">${id}</text>
          <circle cx="${x + w - 14}" cy="${y + 18}" r="4.5" fill="${c}"/>
          <text x="${x + 12}" y="${y + 39}" fill="${textMuted}" font-family="Inter" font-size="10">${esc(state.mode === "guided" ? FRIENDLY_NAMES[id] : id)}</text>
          <text x="${x + 12}" y="${y + (id === "RCK-001" ? 96 : 58)}" fill="${c}" font-family="JetBrains Mono" font-size="9.5" font-weight="600">${esc(metricOf(id))}</text>
          <text x="${x + 12}" y="${y + (id === "RCK-001" ? 116 : 74)}" fill="${textMuted}" font-family="JetBrains Mono" font-size="8.8">NPI: ${byId[id].score.toFixed(1)}/100 · ${cx}</text>
        </g>`;
      }).join("")}
      <text x="804" y="338" text-anchor="end" fill="${textMuted}" font-family="JetBrains Mono" font-size="9" opacity="0.72">© Nikhil Bhoite · DataCenter IQ — Synthetic DC-001</text>
    </svg>`;
  }

  /* ---------------- 10-Tab Asset Detail View ---------------- */
  function renderAssetDetail() {
    const id = state.detailAssetId;
    const isMech = id.startsWith("MECH-");
    const mechRec = isMech ? state.snapshot.mechanical.equipment.find((m) => m.equipment_id === id) : null;
    const asset = isMech ? state.snapshot.project.assets.find((a) => a.asset_id === mechRec.asset_id) : state.snapshot.project.assets.find((a) => a.asset_id === id);
    const live = getAssetLive(asset.asset_id);
    const report = state.snapshot.readiness.asset_reports.find((r) => r.asset_id === asset.asset_id);
    const reqs = state.snapshot.project.requirements.filter((r) => r.asset_id === asset.asset_id);
    const evds = state.snapshot.project.evidence.filter((e) => e.asset_id === asset.asset_id);
    const risks = state.snapshot.project.risks.filter((r) => r.asset_id === asset.asset_id);
    const sup = state.snapshot.suppliers_evidence.suppliers.find((s) => s.supplier_id === asset.supplier_id);
    const mechs = state.snapshot.mechanical.equipment.filter((m) => m.asset_id === asset.asset_id);
    const approvals = state.auditLog.filter((a) => a.asset === asset.asset_id);
    let body = "";
    if (state.detailTab === "Overview") {
      body = `<div class="grid-2"><div class="calc-group"><h4>Asset Metadata</h4><div class="kv-row"><span>ID</span><code class="mono">${esc(id)}</code></div><div class="kv-row"><span>Domain</span><span class="mono">${esc(asset.domain)}</span></div><div class="kv-row"><span>Target Cx</span><span class="mono">${esc(asset.target_cx_level)}</span></div><div class="kv-row"><span>NPI Score</span><strong class="mono">${live.score.toFixed(1)} / 100</strong></div></div><div class="calc-group"><h4>Findings</h4>${live.fixed ? `<div class="verdict ok">Simulated remediation cleared blockers.</div>` : report.findings.map((f) => `<div class="kv-row"><span><code class="mono">${esc(f.finding_code)}</code> ${esc(f.summary)}</span><span class="pill pill-danger">${esc(f.severity)}</span></div>`).join("")}</div></div>`;
    } else if (state.detailTab === "Technical Specs") {
      body = `<div class="calc-group"><h4>Specification Baseline</h4>${reqs.map((r) => `<div class="kv-row"><span>${esc(r.requirement_id)}</span><span class="mono">${esc(JSON.stringify(r.acceptance_limits))}</span></div>`).join("")}</div>`;
    } else if (state.detailTab === "Requirements") {
      body = `<div class="table-wrap"><table><thead><tr><th>ID</th><th>Title</th><th>Rev</th><th>Status</th></tr></thead><tbody>${report.requirements.map((r) => { const f = reqs.find((x) => x.requirement_id === r.requirement_id) || {}; return `<tr><td class="mono">${esc(r.requirement_id)}</td><td>${esc(r.title)}</td><td><span class="pill pill-info">${esc(f.required_spec_revision || "")}</span></td><td><span class="pill ${pillClass(live.fixed ? "VERIFIED" : r.verification_status)}">${live.fixed ? "SIM-VERIFIED" : esc(r.verification_status)}</span></td></tr>`; }).join("")}</tbody></table></div>`;
    } else if (state.detailTab === "Supplier Docs") {
      body = sup ? `<div class="calc-group"><h4>${esc(sup.supplier_id)} — ${esc(sup.name)}</h4><div class="kv-row"><span>Status</span><span class="pill ${pillClass(sup.qualification_status)}">${esc(sup.qualification_status)}</span></div><div class="kv-row"><span>CAPA (Open/Overdue)</span><span class="mono">${sup.capa_open_count} / ${sup.capa_overdue_count}</span></div><div class="kv-row"><span>Delivery</span><span class="mono">${sup.on_time_delivery_pct}%</span></div></div>` : `<div class="empty-state">No supplier linked.</div>`;
    } else if (state.detailTab === "Installation") {
      body = mechs.length ? `<div class="table-wrap"><table><thead><tr><th>ID</th><th>Type</th><th>Inspection</th><th>Pressure</th><th>Flush</th><th>Vibration</th></tr></thead><tbody>${mechs.map((m) => `<tr><td class="mono">${esc(m.equipment_id)}</td><td class="mono">${esc(m.equipment_type)}</td><td><span class="pill ${pillClass(m.installation_inspection_status)}">${esc(m.installation_inspection_status)}</span></td><td><span class="pill ${pillClass(m.pressure_test_status)}">${esc(m.pressure_test_status)}</span></td><td><span class="pill ${pillClass(m.flushing_cleaning_status)}">${esc(m.flushing_cleaning_status)}</span></td><td><span class="pill ${pillClass(m.vibration_status)}">${esc(m.vibration_status)}</span></td></tr>`).join("")}</tbody></table></div>` : `<div class="empty-state">No mechanical installation records for ${esc(asset.asset_id)}.</div>`;
    } else if (state.detailTab === "Validation") {
      body = `<div class="calc-group"><h4>Verification Breakdown</h4>${Object.entries(report.verification_breakdown).map(([k, v]) => `<div class="kv-row"><span class="mono">${esc(k)}</span><strong class="mono">${v}</strong></div>`).join("")}</div>`;
    } else if (state.detailTab === "Commissioning") {
      const cxA = state.snapshot.commissioning.assets.find((a) => a.asset_id === asset.asset_id);
      body = cxA ? `<div class="calc-group"><h4>${esc(cxA.target_cx_level)} Readiness</h4><div class="kv-row"><span>Open Deficiencies</span><span class="mono">${cxA.open_deficiencies}</span></div>${cxA.blocking_items.map((b) => `<div class="kv-row" style="color:var(--status-danger-text);">${esc(b)}</div>`).join("")}</div>` : "";
    } else if (state.detailTab === "Open Risks") {
      body = risks.length ? `<div class="table-wrap"><table><thead><tr><th>ID</th><th>Title</th><th>Exposure</th><th>Owner</th></tr></thead><tbody>${risks.map((r) => `<tr><td class="mono">${esc(r.risk_id)}</td><td>${esc(r.title)}</td><td><span class="pill pill-danger">${r.exposure_score}</span></td><td class="mono">${esc(r.owner_role)}</td></tr>`).join("")}</tbody></table></div>` : `<div class="empty-state">No open risks.</div>`;
    } else if (state.detailTab === "Evidence (SHA-256)") {
      body = evds.length ? `<div class="table-wrap"><table><thead><tr><th>ID</th><th>Title</th><th>Rev</th><th>SHA-256</th></tr></thead><tbody>${evds.map((e) => `<tr><td class="mono">${esc(e.evidence_id)}</td><td>${esc(e.title)}</td><td><span class="pill pill-info">${esc(e.spec_revision)}</span></td><td><span class="hash-chip" title="${esc(e.sha256)}">${esc(e.sha256.slice(0, 20))}…</span></td></tr>`).join("")}</tbody></table></div>` : `<div class="empty-state">No evidence registered.</div>`;
    } else {
      body = approvals.length ? `<div class="table-wrap"><table><thead><tr><th>UTC</th><th>Role</th><th>Decision</th><th>Outcome</th></tr></thead><tbody>${approvals.map((a) => `<tr><td class="mono">${esc(a.time)}</td><td class="mono">${esc(a.role)}</td><td class="mono">${esc(a.decision)}</td><td><span class="pill ${pillClass(a.outcome)}">${esc(a.outcome)}</span></td></tr>`).join("")}</tbody></table></div>` : `<div class="empty-state">No approval history recorded yet.</div>`;
    }
    return `
      ${pageHead(`Asset Detail / ${id}`, `${id} — ${mechRec ? mechRec.description : asset.name}`, "10-tab engineering dossier backed by DC-001 data.", `<button class="btn-ghost" onclick="DCIQ.navigate('mission-control')">← Back</button><span class="pill ${pillClass(live.gate)}">${esc(gateLabel(live.gate))}</span>`)}
      <div class="card"><div class="subtabs">${ASSET_DETAIL_TABS.map((t) => `<button class="subtab ${state.detailTab === t ? "active" : ""}" onclick="DCIQ.setDetailTab('${t}')">${esc(t)}</button>`).join("")}</div>${body}</div>
    `;
  }

  /* ---------------- Validated Electrical & Thermal Views ---------------- */
  function renderElectrical() {
    const r = computeElectricalLocal();
    const e = state.el;
    return `
      ${pageHead("Infrastructure / Electrical Engineering", "Electrical Validated Engine (v1.4.0-validated)", "Fail-closed IEEE 519 PCC/voltage-class bands, AIC + 4 required study flags (default unchecked), and combined busbar derating.", `<span class="pill ${r.allOk ? "pill-ok" : "pill-danger"}">${r.allOk ? "VERIFIED" : "FAILED"}</span>${state.runtimeMode === "LIVE_API" ? `<button class="btn btn-sm" onclick="DCIQ.runElectricalApi()">Run on Live FastAPI</button>` : ""}`)}
      <div class="verdict ${r.allOk ? "ok" : "danger"} guided-only">${r.allOk ? "PASS — Backup power, harmonics, all 4 fault studies, and derated busbar capacity verified." : "FAIL CLOSED — Verify all 4 required fault/coordination/arc-flash studies and check red margins below."}</div>
      <div class="grid-2" style="align-items:start;">
        <div>
          <div class="calc-group"><h4>Capacity &amp; Harmonics (PCC Band)</h4>
            <div class="form-grid" style="margin-bottom:8px;">
              <label class="field">PCC Location<input type="text" value="${esc(e.pcc)}" oninput="DCIQ.setElStr('pcc', this.value)" /></label>
              <label class="field">Voltage Class<select onchange="DCIQ.setElStr('vclass', this.value)">${["<=1kV", "1kV-69kV", "69kV-161kV"].map((c) => `<option value="${c}" ${e.vclass === c ? "selected" : ""}>${c}</option>`).join("")}</select></label>
            </div>
            <div class="slider-row"><div class="slider-head"><span>Modules (N+1, 500 kW)</span><span>${e.mod}</span></div><input type="range" min="2" max="8" step="1" value="${e.mod}" oninput="DCIQ.setEl('mod', this.value)" /></div>
            <div class="slider-row"><div class="slider-head"><span>Required Load (kW)</span><span>${e.load} kW</span></div><input type="range" min="500" max="2800" step="10" value="${e.load}" oninput="DCIQ.setEl('load', this.value)" /></div>
            <div class="slider-row"><div class="slider-head"><span>Isc/IL Ratio</span><span>${e.iscIl}</span></div><input type="range" min="5" max="150" step="5" value="${e.iscIl}" oninput="DCIQ.setEl('iscIl', this.value)" /></div>
            <div class="slider-row"><div class="slider-head"><span>Voltage THD (%)</span><span>${e.vthd.toFixed(1)}%</span></div><input type="range" min="0" max="10" step="0.1" value="${e.vthd}" oninput="DCIQ.setEl('vthd', this.value)" /></div>
            <div class="slider-row"><div class="slider-head"><span>Current TDD (%)</span><span>${e.itdd.toFixed(1)}%</span></div><input type="range" min="0" max="16" step="0.1" value="${e.itdd}" oninput="DCIQ.setEl('itdd', this.value)" /></div>
          </div>
          <div class="calc-group"><h4>AIC Study Completeness (Fail-Closed Defaults = False)</h4>
            <label class="chk-row"><input type="checkbox" ${e.studyShortTime ? "checked" : ""} onchange="DCIQ.setElBool('studyShortTime', this.checked)" /> Short-Time Withstand Study Verified</label>
            <label class="chk-row"><input type="checkbox" ${e.studyPeak ? "checked" : ""} onchange="DCIQ.setElBool('studyPeak', this.checked)" /> Peak Withstand Study Verified</label>
            <label class="chk-row"><input type="checkbox" ${e.studyCoord ? "checked" : ""} onchange="DCIQ.setElBool('studyCoord', this.checked)" /> Protective Coordination Study Verified</label>
            <label class="chk-row"><input type="checkbox" ${e.studyArc ? "checked" : ""} onchange="DCIQ.setElBool('studyArc', this.checked)" /> Arc-Flash Study Verified</label>
          </div>
          <div class="calc-group"><h4>Busbar Derating (Ambient · Altitude · Enclosure)</h4>
            <div class="form-grid" style="margin-bottom:8px;">
              <label class="field">Enclosure<select onchange="DCIQ.setElStr('encl', this.value)">${Object.keys(ENCLOSURE_FACTORS).map((c) => `<option value="${c}" ${e.encl === c ? "selected" : ""}>${c}</option>`).join("")}</select></label>
              <label class="field">Altitude (m)<input type="number" min="0" max="5000" value="${e.alt}" oninput="DCIQ.setEl('alt', this.value)" /></label>
            </div>
            <div class="slider-row"><div class="slider-head"><span>Ambient Temp (°C)</span><span>${e.amb} °C</span></div><input type="range" min="20" max="70" step="1" value="${e.amb}" oninput="DCIQ.setEl('amb', this.value)" /></div>
          </div>
        </div>
        <div style="display:flex; flex-direction:column; gap:12px;">
          <div class="card"><div id="plot-el" style="height:290px;"></div></div>
          <div class="metric-tiles">${r.checks.map((c) => `<div class="metric-tile ${c.ok ? "ok" : "danger"}"><div class="ml">${c.lbl}</div><div class="mv">${c.val}</div><div class="ms">${c.lim}</div></div>`).join("")}</div>
          <div class="calc-group"><h4>Engine Provenance</h4><div class="kv-row"><span>Version</span><span class="mono">${state.el.lastApiResult?.engine_version || r.engine_version}</span></div><div class="kv-row"><span>Source</span><span class="mono">${state.el.lastApiResult?.calculation_provenance || r.calculation_provenance}</span></div></div>
        </div>
      </div>
    `;
  }

  function renderThermal() {
    const r = computeThermalLocal();
    const t = state.th;
    return `
      ${pageHead("Infrastructure / Thermal Engineering", "Thermal Validated Engine (v1.4.0-validated)", "Temperature-dependent pure-water Cp(T)/ρ(T), Pressure-Head Margin Assessment, and fail-closed procedure leak test.", `<span class="pill ${r.allOk ? "pill-ok" : "pill-danger"}">${r.allOk ? "VERIFIED" : "FAILED"}</span>${state.runtimeMode === "LIVE_API" ? `<button class="btn btn-sm" onclick="DCIQ.runThermalApi()">Run on Live FastAPI</button>` : ""}`)}
      <div class="callout" style="border-color:var(--status-warn-border); background:var(--status-warn-bg);"><strong>Pure-Water Model Warning:</strong> Uses pure-water polynomial fits (5–60 °C). Glycol/PG mixtures require fluid-specific vendor tables. Hydraulic check is a <em>Pressure-Head Margin Assessment</em> (not full pump-curve/NPSH intersection).</div>
      <div class="grid-2" style="align-items:start;">
        <div>
          <div class="calc-group"><h4>ASHRAE Envelope &amp; Redundant CDU Load</h4>
            <div class="form-grid" style="margin-bottom:8px;">
              <label class="field">ASHRAE Class<select onchange="DCIQ.setThStr('ashrae', this.value)">${["W17", "W27", "W32", "W45"].map((c) => `<option value="${c}" ${t.ashrae === c ? "selected" : ""}>${c} (≤${ASHRAE_LIMITS[c]}°C)</option>`).join("")}</select></label>
              <label class="field">Configured Flow (LPM)<input type="number" value="${t.cfgFlow}" oninput="DCIQ.setTh('cfgFlow', this.value)" /></label>
            </div>
            <div class="slider-row"><div class="slider-head"><span>Design Peak Load (kW) · N+1 CDU ${t.redCdu} kW</span><span>${t.load} kW</span></div><input type="range" min="200" max="1400" step="10" value="${t.load}" oninput="DCIQ.setTh('load', this.value)" /></div>
            <div class="slider-row"><div class="slider-head"><span>Supply Temp (°C)</span><span>${t.sup.toFixed(1)} °C</span></div><input type="range" min="10" max="50" step="0.2" value="${t.sup}" oninput="DCIQ.setTh('sup', this.value)" /></div>
            <div class="slider-row"><div class="slider-head"><span>Coolant ΔT (°C)</span><span>${t.dt.toFixed(1)} °C</span></div><input type="range" min="4" max="20" step="0.5" value="${t.dt}" oninput="DCIQ.setTh('dt', this.value)" /></div>
          </div>
          <div class="calc-group"><h4>Pressure-Head Margin &amp; Leak Test (Fail-Closed Default = False)</h4>
            <div class="slider-row"><div class="slider-head"><span>Loop + Filter + Fouling ΔP (kPa)</span><span>${t.loopDp}+${t.filterDp}+${t.foulingDp} = ${t.loopDp + t.filterDp + t.foulingDp} kPa</span></div><input type="range" min="0" max="80" step="5" value="${t.foulingDp}" oninput="DCIQ.setTh('foulingDp', this.value)" /></div>
            <div class="slider-row"><div class="slider-head"><span>Final Pressure (kPa) · Init ${t.pInit} kPa</span><span>${t.pFin.toFixed(1)} kPa</span></div><input type="range" min="394" max="402" step="0.1" value="${t.pFin}" oninput="DCIQ.setTh('pFin', this.value)" /></div>
            <label class="chk-row"><input type="checkbox" ${t.tempStab ? "checked" : ""} onchange="DCIQ.setThBool('tempStab', this.checked)" /> Temperature Stabilization Verified (${esc(t.procId)})</label>
          </div>
        </div>
        <div style="display:flex; flex-direction:column; gap:12px;">
          <div class="card"><div id="plot-th" style="height:290px;"></div></div>
          <div class="metric-tiles">${r.checks.map((c) => `<div class="metric-tile ${c.ok ? "ok" : "danger"}"><div class="ml">${c.lbl}</div><div class="mv">${c.val}</div><div class="ms">${c.lim}</div></div>`).join("")}</div>
          <div class="calc-group"><h4>Engine Provenance</h4><div class="kv-row"><span>Properties @ ${r.tMean.toFixed(1)}°C</span><span class="mono">Cp=${r.cp.toFixed(4)} kJ/kg·K · ρ=${r.rho.toFixed(4)} kg/L</span></div><div class="kv-row"><span>Source</span><span class="mono">${state.th.lastApiResult?.calculation_provenance || r.calculation_provenance}</span></div></div>
        </div>
      </div>
    `;
  }

  function renderMechanical() {
    const mech = state.snapshot.mechanical;
    const pr = computePumpOperatingPointLocal();
    const p = state.pump;
    const apiAppr = state.pump.lastApiResult?.human_approval;
    const mathOk = apiAppr ? apiAppr.calculation_mathematically_acceptable : pr.mathOk;
    return `
      ${pageHead("Infrastructure / Mechanical Engineering", "Mechanical Systems & Pump-Curve Solver", "Strict SHA-256 parity enforced + analytical pump-curve vs. system-resistance operating point (v1.5.0-unified).", `<span class="pill ${pillClass(mech.overall_gate_status)}">${esc(mech.overall_gate_status)}</span>${state.runtimeMode === "LIVE_API" ? `<button class="btn btn-sm" onclick="DCIQ.runPumpApi()">Solve on Live FastAPI</button>` : ""}`)}
      <div class="card" style="margin-bottom:14px;"><div class="table-wrap"><table><thead><tr><th>ID</th><th>Asset</th><th>Type</th><th>Description</th><th>Inspection</th><th>Pressure</th><th>Flushing</th><th>Vibration</th><th>Gate</th></tr></thead><tbody>
        ${mech.equipment.map((m) => `<tr><td class="mono"><button class="btn-ghost btn-sm nowrap-id" onclick="DCIQ.openAssetDetail('${esc(m.equipment_id)}')">${esc(m.equipment_id)}</button></td><td class="mono">${esc(m.asset_id)}</td><td class="mono">${esc(m.equipment_type)}</td><td>${esc(m.description)}</td><td><span class="pill ${pillClass(m.installation_inspection_status)}">${esc(m.installation_inspection_status)}</span></td><td><span class="pill ${pillClass(m.pressure_test_status)}">${esc(m.pressure_test_status)}</span></td><td><span class="pill ${pillClass(m.flushing_cleaning_status)}">${esc(m.flushing_cleaning_status)}</span></td><td class="mono">${m.vibration_rms_mm_s !== null ? `${m.vibration_rms_mm_s} mm/s` : "N/A"}</td><td><span class="pill ${pillClass(m.gate_status)}">${esc(m.gate_status === "CRITICAL_BLOCK" ? "BLOCKED" : "ELIGIBLE")}</span></td></tr>`).join("")}
      </tbody></table></div></div>
      <div class="grid-2" style="align-items:start;">
        <div class="calc-group">
          <h4>Pump Curve vs. System Curve (MECH-PMP-001)</h4>
          <div class="slider-row"><div class="slider-head"><span>Shutoff Head H₀ (kPa)</span><span>${p.h0} kPa</span></div><input type="range" min="180" max="500" step="10" value="${p.h0}" oninput="DCIQ.setPump('h0', this.value)" /></div>
          <div class="slider-row"><div class="slider-head"><span>Static Head Hₛ (kPa)</span><span>${p.hs} kPa</span></div><input type="range" min="0" max="150" step="5" value="${p.hs}" oninput="DCIQ.setPump('hs', this.value)" /></div>
          <div class="slider-row"><div class="slider-head"><span>Required Flow Q_req (L/min)</span><span>${p.qReq} L/min</span></div><input type="range" min="800" max="2200" step="25" value="${p.qReq}" oninput="DCIQ.setPump('qReq', this.value)" /></div>
          <div class="form-grid" style="margin:8px 0;">
            <label class="field">BEP Min (L/min)<input type="number" value="${p.bepMin}" oninput="DCIQ.setPump('bepMin', this.value)" /></label>
            <label class="field">BEP Max (L/min)<input type="number" value="${p.bepMax}" oninput="DCIQ.setPump('bepMax', this.value)" /></label>
            <label class="field">NPSHa (m)<input type="number" step="0.1" value="${p.npsha}" oninput="DCIQ.setPump('npsha', this.value)" /></label>
            <label class="field">NPSHr (m)<input type="number" step="0.1" value="${p.npshr}" oninput="DCIQ.setPump('npshr', this.value)" /></label>
          </div>
          <div class="slider-row"><div class="slider-head"><span>Glycol Concentration (%)</span><span>${p.glycolPct}%</span></div><input type="range" min="0" max="50" step="5" value="${p.glycolPct}" oninput="DCIQ.setPump('glycolPct', this.value)" /></div>
          <label class="chk-row"><input type="checkbox" ${p.glycolCurve ? "checked" : ""} onchange="DCIQ.setPumpBool('glycolCurve', this.checked)" /> OEM Glycol-Adjusted Curve Provided</label>
        </div>
        <div style="display:flex; flex-direction:column; gap:12px;">
          <div class="card"><div id="plot-pump" style="height:285px;"></div></div>
          <div class="metric-tiles">${pr.checks.map((c) => `<div class="metric-tile ${c.ok ? "ok" : "danger"}"><div class="ml">${esc(c.lbl)}</div><div class="mv">${esc(c.val)}</div><div class="ms">${esc(c.lim)}</div></div>`).join("")}</div>
          <div class="calc-group"><h4>Unified 9-Part Contract Status</h4>
            <div class="kv-row"><span>Mathematically Acceptable</span><span class="pill ${mathOk ? "pill-ok" : "pill-danger"}">${mathOk ? "TRUE" : "FALSE"}</span></div>
            <div class="kv-row"><span>Engineering Approved (Human Gate)</span><span class="pill pill-warn">FALSE (Required)</span></div>
            <div class="kv-row"><span>Operating Point</span><span class="mono">${pr.qOp.toFixed(1)} L/min @ ${pr.hOp.toFixed(1)} kPa (${state.pump.lastApiResult?.calculations?.engine_version || "1.5.2-verified"})</span></div>
            <div class="kv-row"><span>Curve Basis</span><span class="pill pill-warn">SYNTHETIC DEMO CURVE</span></div>
            <div class="kv-row"><span>Provenance Badges</span><span style="display:flex; gap:4px; flex-wrap:wrap;"><span class="pill pill-warn">Synthetic</span><span class="pill pill-ok">Measured</span><span class="pill pill-warn">Assumed</span><span class="pill pill-info">Calculated</span><span class="pill pill-ok">Verified</span><span class="pill pill-danger">Missing</span><span class="pill pill-info">AI Commentary</span><span class="pill pill-ok">Human Decision</span></span></div>
          </div>
        </div>
      </div>
    `;
  }

  /* ---------------- NPI, Suppliers (with Search/Filter/Sort), Risk, Evidence ---------------- */
  function renderNPI() {
    const p = state.snapshot.project;
    if (state.view === "npi-projects") {
      return `${pageHead("NPI Management / Projects", "Program Portfolio", "Active synthetic program.")}<div class="card"><div class="table-wrap"><table><thead><tr><th>ID</th><th>Name</th><th>Site</th><th>Assets</th><th>Reqs</th><th>Gate</th></tr></thead><tbody><tr><td class="mono">${esc(p.project_id)}</td><td>${esc(p.name)}</td><td>${esc(p.site)} / ${esc(p.facility)}</td><td class="mono">${p.asset_count}</td><td class="mono">${p.requirement_count}</td><td><span class="pill ${pillClass(getOverallLive().gate)}">${esc(getOverallLive().gate)}</span></td></tr></tbody></table></div></div>`;
    }
    if (state.view === "npi-requirements") {
      const tr = state.snapshot.traceability;
      const deps = state.snapshot.dependencies;
      const q = (state.tableFilters.trace || "").trim().toLowerCase();
      const chains = (tr?.chains || []).filter((c) => !q || `${c.requirement_id} ${c.asset_id} ${c.title} ${c.impacted_gates.join(" ")}`.toLowerCase().includes(q));
      return `
        ${pageHead("NPI Management / Requirements", "Requirements Traceability & Dependencies", `${state.snapshot.config_conflicts.length} conflict(s) · ${tr ? `${tr.complete_trace_count}/${tr.requirement_count} complete traces` : "Loading"} · ${deps ? `${deps.active_root_cause_count} active root causes` : ""}`, `<span class="pill pill-warn">Synthetic DC-001</span><span class="pill pill-info">Entity-Linked</span><span class="pill pill-ok">Human Gate Locked</span>`)}
        <div class="card" style="margin-bottom:14px;">
          <div class="card-head"><h2 class="card-title">${icon("link-2")} End-to-End Requirements Traceability Matrix</h2><input type="text" style="max-width:220px; height:29px;" placeholder="Filter REQ, asset, gate..." value="${esc(state.tableFilters.trace)}" oninput="DCIQ.setFilter('trace', this.value)" /></div>
          <div class="table-wrap"><table><thead><tr><th>Req ID</th><th>Asset</th><th>Method</th><th>Calcs</th><th>Cx Tests</th><th>Evidence (SHA-256)</th><th>Gates</th><th>Status</th></tr></thead><tbody>
            ${chains.map((c) => `<tr><td class="mono nowrap-id"><strong>${esc(c.requirement_id)}</strong></td><td class="mono nowrap-id">${esc(c.asset_id)}</td><td class="mono" style="font-size:10.5px;">${esc(c.verification_method || "CALC_TEST")}</td><td style="font-size:11px;" class="mono">${esc(c.linked_calculations.length ? c.linked_calculations.join(", ") : c.calculation_status)}</td><td style="font-size:11px;" class="mono">${esc(c.commissioning_tests.length ? c.commissioning_tests.join(", ") : c.commissioning_status)}</td><td style="font-size:11px;" class="mono">${c.evidence_ids.length ? c.evidence_ids.map((e) => `${esc(e.evidence_id)} (${esc(e.trace_status)})`).join(", ") : "MISSING"}</td><td class="mono">${esc(c.impacted_gates.join(", "))}</td><td><span class="pill ${c.trace_complete ? "pill-ok" : "pill-danger"}">${esc(c.trace_status || (c.trace_complete ? "COMPLETE" : "INCOMPLETE"))}</span></td></tr>`).join("")}
          </tbody></table></div>
        </div>
        ${deps ? `<div class="card"><div class="card-head"><h2 class="card-title">${icon("network")} Cross-Domain Dependency Blast Radius</h2><span class="pill pill-danger">${deps.active_root_cause_count} Active Root Causes</span></div><div class="grid-3">${deps.root_causes.map((rc) => `<div class="calc-group" style="margin:0;"><div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:6px;"><strong class="mono">${esc(rc.root_id)}</strong><span class="pill ${rc.active ? "pill-danger" : "pill-ok"}">Blast: ${rc.blast_radius_count}</span></div><div style="font-size:11.5px; color:var(--text-secondary); margin-bottom:6px;">${esc(rc.consequence_chain)}</div><div class="mono" style="font-size:10.5px; color:var(--text-muted);">Downstream: ${esc(rc.downstream_nodes.join(" → "))}</div><div class="mono" style="font-size:10.5px; color:var(--accent-cyan); margin-top:3px;">Gates: ${esc(rc.impacted_gates.join(", ") || "None")}</div></div>`).join("")}</div></div>` : ""}
      `;
    }
    return `${pageHead("NPI Management / Asset Readiness", "Asset Readiness Portfolio", "Click any asset to open its 10-tab engineering dossier.")}<div class="card"><div class="table-wrap"><table><thead><tr><th>Asset</th><th>Name</th><th>Req</th><th>Config</th><th>Supplier</th><th>Risk</th><th>Score</th><th>Gate</th></tr></thead><tbody>${state.snapshot.npi_readiness.asset_scores.map((a) => { const lv = getAssetLive(a.asset_id); return `<tr><td class="mono"><button class="btn-ghost btn-sm nowrap-id" onclick="DCIQ.openAssetDetail('${esc(a.asset_id)}')">${esc(a.asset_id)}</button></td><td>${esc(a.asset_name)}</td><td class="mono">${a.requirement_score}</td><td class="mono">${a.config_baseline_score}</td><td class="mono">${a.supplier_readiness_score}</td><td class="mono">${a.risk_deficiency_score}</td><td class="mono"><strong>${lv.score.toFixed(1)}</strong></td><td><span class="pill ${pillClass(lv.gate)}">${esc(gateLabel(lv.gate))}</span></td></tr>`; }).join("")}</tbody></table></div></div>`;
  }

  function renderSuppliers() {
    const q = state.tableFilters.supQ.trim().toLowerCase();
    const rows = state.snapshot.suppliers_evidence.suppliers
      .filter((s) => (state.tableFilters.supStatus === "ALL" || s.qualification_status === state.tableFilters.supStatus) && (!q || `${s.supplier_id} ${s.name} ${s.qualified_equipment_types.join(" ")}`.toLowerCase().includes(q)))
      .sort((a, b) => {
        const k = state.tableFilters.supSort;
        const av = a[k]; const bv = b[k];
        const cmp = typeof av === "number" ? av - bv : String(av).localeCompare(String(bv));
        return cmp * (state.tableFilters.supAsc ? 1 : -1);
      });
    return `
      ${pageHead("Supplier Engineering", "Supplier Qualification, Quality & CAPA", "Search, filter, and sort suppliers by score, delivery, NCRs, and overdue CAPAs.")}
      <div class="card">
        <div class="table-toolbar">
          <input type="text" style="max-width:240px; height:30px;" placeholder="Search supplier or equipment..." value="${esc(state.tableFilters.supQ)}" oninput="DCIQ.setFilter('supQ', this.value)" />
          <select style="max-width:160px; height:30px;" onchange="DCIQ.setFilter('supStatus', this.value)">
            <option value="ALL" ${state.tableFilters.supStatus === "ALL" ? "selected" : ""}>All Statuses</option>
            <option value="QUALIFIED" ${state.tableFilters.supStatus === "QUALIFIED" ? "selected" : ""}>QUALIFIED</option>
            <option value="CONDITIONAL" ${state.tableFilters.supStatus === "CONDITIONAL" ? "selected" : ""}>CONDITIONAL</option>
            <option value="QUALITY_HOLD" ${state.tableFilters.supStatus === "QUALITY_HOLD" ? "selected" : ""}>QUALITY_HOLD</option>
          </select>
        </div>
        <div class="table-wrap"><table><thead><tr>
          <th class="sortable" onclick="DCIQ.sortSup('supplier_id')">Supplier</th>
          <th class="sortable" onclick="DCIQ.sortSup('qualification_status')">Status</th>
          <th class="sortable" onclick="DCIQ.sortSup('quality_score')">Quality</th>
          <th class="sortable" onclick="DCIQ.sortSup('on_time_delivery_pct')">Delivery</th>
          <th class="sortable" onclick="DCIQ.sortSup('open_ncr_count')">NCRs</th>
          <th class="sortable" onclick="DCIQ.sortSup('capa_overdue_count')">CAPA (Open/Overdue)</th>
          <th>Equipment</th><th>Blocks Gate</th>
        </tr></thead><tbody>
          ${rows.length ? rows.map((s) => `<tr><td class="mono"><strong>${esc(s.supplier_id)}</strong><br><span style="color:var(--text-muted); font-family:var(--font-sans); font-size:11px;">${esc(s.name)}</span></td><td><span class="pill ${pillClass(s.qualification_status)}">${esc(s.qualification_status)}</span></td><td class="mono">${s.quality_score.toFixed(1)}</td><td><span class="pill ${s.delivery_risk_flag ? "pill-warn" : "pill-ok"}">${s.on_time_delivery_pct}%</span></td><td class="mono">${s.open_ncr_count}</td><td class="mono">${s.capa_open_count} / <strong>${s.capa_overdue_count}</strong></td><td class="mono">${esc(s.qualified_equipment_types.join(", "))}</td><td><span class="pill ${s.blocks_program_readiness ? "pill-danger" : "pill-ok"}">${s.blocks_program_readiness ? "YES" : "NO"}</span></td></tr>`).join("") : `<tr><td colspan="8" class="empty-state">No suppliers match.</td></tr>`}
        </tbody></table></div>
      </div>
    `;
  }

  function renderRisk() {
    const q = state.tableFilters.risk.trim().toLowerCase();
    const risks = state.snapshot.project.risks.filter((r) => !q || `${r.risk_id} ${r.asset_id} ${r.title}`.toLowerCase().includes(q));
    return `${pageHead("Risk Intelligence", "Risk Register & Exposure Matrix", "Linked directly to DC-001 assets.")}<div class="grid-2"><div class="card"><div id="plot-risk-page" style="height:290px;"></div></div><div class="card"><div class="table-toolbar"><input type="text" placeholder="Search risks..." value="${esc(state.tableFilters.risk)}" oninput="DCIQ.setFilter('risk', this.value)" /></div><div class="table-wrap"><table><thead><tr><th>ID</th><th>Asset</th><th>Title</th><th>Score</th></tr></thead><tbody>${risks.map((r) => `<tr><td class="mono">${esc(r.risk_id)}</td><td class="mono">${esc(r.asset_id)}</td><td>${esc(r.title)}</td><td><span class="pill pill-danger">${r.exposure_score}</span></td></tr>`).join("")}</tbody></table></div></div></div>`;
  }

  function renderEvidence() {
    const q = state.tableFilters.evidence.trim().toLowerCase();
    const evds = state.snapshot.project.evidence.filter((e) => !q || `${e.evidence_id} ${e.title} ${e.asset_id} ${e.sha256}`.toLowerCase().includes(q));
    return `
      ${pageHead("Evidence Center", "SHA-256 Evidence Traceability", state.runtimeMode === "LIVE_API" ? "Connected to live FastAPI ingestion endpoint." : "Read-only static snapshot view.")}
      ${state.runtimeMode === "LIVE_API" ? `<div class="card"><div class="card-head"><h2 class="card-title">${icon("upload")} Submit New Evidence (Live API)</h2></div><div class="form-grid" style="margin-bottom:8px;"><input id="evd-in-id" type="text" placeholder="EVD-NEW-001" /><input id="evd-in-title" type="text" placeholder="Artifact title" /><select id="evd-in-asset">${ASSET_ORDER.map((a) => `<option>${a}</option>`).join("")}</select><input id="evd-in-req" type="text" value="UPS-R-003" /><input id="evd-in-rev" type="text" value="REV-2.1" /><input id="evd-in-content" type="text" placeholder="Raw report content (SHA-256 computed server-side)" /></div><button class="btn btn-sm" onclick="DCIQ.submitEvidenceLive()">Register Evidence</button></div>` : ""}
      <div class="card"><div class="table-toolbar"><input type="text" style="max-width:260px;" placeholder="Filter ID, asset, or SHA-256..." value="${esc(state.tableFilters.evidence)}" oninput="DCIQ.setFilter('evidence', this.value)" /></div><div class="table-wrap"><table><thead><tr><th>ID</th><th>Asset</th><th>Req</th><th>Rev</th><th>Status</th><th>SHA-256</th></tr></thead><tbody>${evds.map((e) => `<tr><td class="mono">${esc(e.evidence_id)}</td><td class="mono">${esc(e.asset_id)}</td><td class="mono">${esc(e.requirement_id)}</td><td><span class="pill pill-info">${esc(e.spec_revision)}</span></td><td><span class="pill ${e.is_complete ? "pill-ok" : "pill-warn"}">${e.is_complete ? "COMPLETE" : "DRAFT"}</span></td><td><span class="hash-chip" title="${esc(e.sha256)}">${esc(e.sha256.slice(0, 22))}…</span></td></tr>`).join("")}</tbody></table></div></div>
    `;
  }

  /* ---------------- AI Intelligence, Commissioning (UX-01 Fixed), Governance ---------------- */
  function renderAI() {
    const ai = state.snapshot.ai_analysis;
    const inj = state.snapshot.ai_injection_preview;
    const critic = state.injectionPreview ? inj.critic_review : ai.critic_review;
    return `
      ${pageHead("AI Intelligence", "3-Layer Advisory Orchestration", `Source: ${state.runtimeMode === "LIVE_API" ? "Live FastAPI" : "Static Snapshot"} · Zero autonomous gate authority.`, `<span class="pill pill-info">${state.runtimeMode === "LIVE_API" ? "Live FastAPI" : "Static Snapshot"}</span><button class="btn-danger ${state.injectionPreview ? "active" : ""}" onclick="DCIQ.toggleInjection()">${state.injectionPreview ? "Clear Injection Test" : "Test Prompt-Injection"}</button>`)}
      <div class="card"><div class="pipeline">
        <div class="pipe-box"><div class="stage-code">LAYER 1</div><div style="font-weight:600;">Deterministic Domain Analysts</div><div class="stage-meta">6 rule-based specialists</div></div>
        <div class="pipe-arrow">→</div>
        <div class="pipe-box"><div class="stage-code">LAYER 2</div><div style="font-weight:600;">Optional LLM Executive Synthesis</div><div class="stage-meta">${esc(ai.execution_mode)}</div></div>
        <div class="pipe-arrow">→</div>
        <div class="pipe-box ${critic.passed_verification ? "" : "alert"}"><div class="stage-code">LAYER 3</div><div style="font-weight:600;">Rule-Based Independent Critic</div><div class="stage-meta">Can Override: false</div></div>
        <div class="pipe-arrow">→</div>
        <div class="pipe-box"><div class="stage-code">AUTHORITY</div><div style="font-weight:600;">Human Sign-Off Gate</div></div>
      </div></div>
      ${state.injectionPreview ? `<div class="verdict danger"><strong>QUARANTINED (${esc(inj.injected_evidence_id)}):</strong> ${esc(critic.prompt_injection_alerts[0])}</div>` : ""}
      <div class="grid-3">${ai.specialist_outputs.map((s) => `<div class="card"><strong>${esc(s.agent_name)}</strong><p style="font-size:12px; color:var(--text-secondary);">${esc(s.summary)}</p><div>${s.cited_evidence_ids.map((id) => `<span class="hash-chip" style="margin-right:4px;">${esc(id)}</span>`).join("")}</div></div>`).join("")}</div>
    `;
  }

  function renderCommissioning() {
    const cx = state.snapshot.commissioning;
    const live = getOverallLive();
    const f = (id) => (state.view === id ? "focused" : "");
    return `
      ${pageHead("Commissioning (Separate from Governance)", "L1–L5 Commissioning & Handover", `Witness records: ${cx.witness_record_count} · Retest records: ${cx.retest_record_count} · Open deficiencies: ${cx.total_open_deficiencies}.`, `<span class="pill ${cx.handover_ready ? "pill-ok" : "pill-danger"}">${cx.handover_ready ? "HANDOVER READY" : "HANDOVER BLOCKED"}</span>`)}
      <div id="cx-sec-plans" class="cx-strip cx-focus-card ${f("cx-plans")}">${cx.gate_definitions.map((g) => `<div class="stage-tile ${g.cx_level === "L1_FAT" || g.cx_level === "L2_RECEIPT" ? "ok" : "warn"}"><div class="stage-code">${esc(g.cx_level)}</div><div class="stage-name">${esc(g.name)}</div><div style="font-size:11px; color:var(--text-secondary); margin-top:4px;">${esc(g.exit_criteria)}</div></div>`).join("")}</div>
      <div id="cx-sec-testing" class="card cx-focus-card ${f("cx-testing")}"><div class="card-head"><h2 class="card-title">${icon("flask-conical")} Witnessed Testing &amp; Retests</h2><span class="pill pill-info">${cx.witness_record_count} Witness · ${cx.retest_record_count} Retest</span></div><div class="kv-row"><span><strong>Level Distribution</strong></span><span class="mono">${Object.entries(cx.level_distribution).map(([k, v]) => `${k}: ${v}`).join(" · ")}</span></div></div>
      <div class="grid-2">
        <div id="cx-sec-deficiencies" class="card cx-focus-card ${f("cx-deficiencies")}"><div class="card-head"><h2 class="card-title">${icon("alert-triangle")} Deficiencies</h2></div><div class="table-wrap"><table><thead><tr><th>ID</th><th>Asset</th><th>Severity</th><th>Status</th></tr></thead><tbody>${state.snapshot.project.deficiencies.map((d) => `<tr><td class="mono">${esc(d.deficiency_id)}</td><td class="mono">${esc(d.asset_id)}</td><td><span class="pill pill-danger">${esc(d.severity)}</span></td><td><span class="pill ${state.remed[d.asset_id] ? "pill-ok" : "pill-danger"}">${state.remed[d.asset_id] ? "SIM-CLOSED" : esc(d.status)}</span></td></tr>`).join("")}</tbody></table></div></div>
        <div id="cx-sec-handover" class="card cx-focus-card ${f("cx-handover")}"><div class="card-head"><h2 class="card-title">${icon("check-circle-2")} Operational Handover Checklist</h2><span class="card-sub">Independent item state</span></div>
          ${cx.handover_checklist.map((h) => `<div class="kv-row"><span><code class="mono nowrap-id">${esc(h.item_id)}</code> ${esc(h.description)}</span><span class="pill ${h.complete ? "pill-ok" : "pill-danger"}">${h.complete ? "COMPLETE" : "PENDING"}</span></div>`).join("")}
        </div>
      </div>
    `;
  }

  function renderGovernance() {
    const isLive = state.runtimeMode === "LIVE_API";
    const auditTitle = isLive
      ? `Server-Backed Audit Trail (${state.auditLog.length})`
      : "Local Governance Simulation (Session-Only — Connect FastAPI for Persistent Audit)";
    return `
      ${pageHead("Governance (Separate from Commissioning)", "Human Approvals, Waivers & Audit", isLive ? "Connected to FastAPI — decisions persist to backend SQLite audit log." : "Running on static snapshot — decisions are simulated locally for this session only.", `<span class="pill ${isLive ? "pill-ok" : "pill-warn"}">${isLive ? "LIVE API" : "SESSION SIMULATION"}</span>`)}
      <div class="grid-2" style="align-items:start;">
        <div class="card">
          <div class="card-head"><h2 class="card-title">${icon("stamp")} Submit Approval / Waiver Request</h2></div>
          <div class="form-grid" style="margin-bottom:10px;">
            <label class="field">Target Asset<select id="gov-asset">${ASSET_ORDER.map((id) => `<option value="${id}">${id} (${esc(getAssetLive(id).gate)})</option>`).join("")}</select></label>
            <label class="field">Authorized Human Role<select id="gov-role"><option>COMMISSIONING_LEAD</option><option>INFRASTRUCTURE_DIRECTOR</option><option>ELECTRICAL_PE</option><option>PROGRAM_MANAGER</option></select></label>
          </div>
          <label class="field" style="margin-bottom:10px;">Decision<select id="gov-decision"><option>APPROVED</option><option>WAIVED_WITH_CONDITIONS</option><option>REJECTED</option></select></label>
          <label class="field" style="margin-bottom:12px;">Rationale (≥ 10 chars)<textarea id="gov-rationale" rows="2">Evaluating fail-closed human approval policy against DC-001 asset gate.</textarea></label>
          <button class="btn" onclick="DCIQ.requestGovConfirm()">Review &amp; Submit Decision</button>
        </div>
        <div class="card">
          <div class="card-head"><h2 class="card-title">${icon("history")} ${esc(auditTitle)}</h2></div>
          <div class="table-wrap" style="max-height:340px;"><table><thead><tr><th>UTC</th><th>Asset</th><th>Role</th><th>Decision</th><th>Outcome</th><th>Reason</th></tr></thead><tbody>
            ${state.auditLog.length ? state.auditLog.map((e) => `<tr><td class="mono">${esc(e.time)}</td><td class="mono">${esc(e.asset)}</td><td class="mono">${esc(e.role)}</td><td class="mono">${esc(e.decision)}</td><td><span class="pill ${pillClass(e.outcome)}">${esc(e.outcome)}</span></td><td>${esc(e.reason)}</td></tr>`).join("") : `<tr><td colspan="6" class="empty-state">No governance actions recorded yet.</td></tr>`}
          </tbody></table></div>
        </div>
      </div>
    `;
  }

  function renderPlanned(title) {
    return `${pageHead("Administration", title, "Transparent roadmap placeholder.", `<span class="pill pill-warn">Planned</span>`)}<div class="card" style="max-width:620px;"><h2 class="card-title">${icon("construction")} ${esc(title)} — Planned Module</h2><p style="color:var(--text-secondary);">Intentionally marked Planned in v${APP_VERSION}; SSO/OIDC RBAC and live ERP/CMMS connectors are targeted for production deployment.</p></div>`;
  }

  /* ---------------- Plotly Plots ---------------- */
  function renderPlots() {
    if (!window.Plotly || !state.snapshot || state.detailAssetId) return;
    if (state.view === "exec-dashboard") {
      const base = getThemePlotlyBase({ t: 24, l: 44, r: 22, b: 56 });
      const live = getOverallLive();
      Plotly.react("plot-exec-traj", [{
        x: ["Baseline", "Current Sim", "Target (All Fixes)"],
        y: [state.snapshot.npi_readiness.overall_npi_score, live.avgScore, state.snapshot.remediation_model.overall_npi_score_after_all],
        type: "bar", textposition: "outside",
        text: [state.snapshot.npi_readiness.overall_npi_score.toFixed(1), live.avgScore.toFixed(1), state.snapshot.remediation_model.overall_npi_score_after_all.toFixed(1)],
        marker: { color: ["#EF4444", live.avgScore >= 80 ? "#10B981" : "#F59E0B", "#10B981"] },
      }], { ...base, yaxis: { range: [0, 114], gridcolor: base.gridColor, title: "NPI Score" } }, { displayModeBar: false, responsive: true });
    } else if (state.view === "mission-control") {
      const live = getOverallLive();
      const base = getThemePlotlyBase({ t: 24, l: 44, r: 22, b: 56 });
      Plotly.react("plot-mc-npi", [{ x: live.states.map((a) => a.asset_id), y: live.states.map((a) => a.score), type: "bar", text: live.states.map((a) => a.score.toFixed(1)), textposition: "outside", marker: { color: live.states.map((a) => (a.score >= 80 ? "#10B981" : a.score >= 50 ? "#F59E0B" : "#EF4444")) } }], { ...base, yaxis: { range: [0, 114], gridcolor: base.gridColor, title: "Score" }, shapes: [{ type: "line", x0: -0.5, x1: 3.5, y0: 80, y1: 80, line: { color: "#10B981", dash: "dash", width: 1.5 } }] }, { displayModeBar: false, responsive: true });
      plotRiskMatrix("plot-mc-risk");
    } else if (state.view === "risk-register" || state.view === "risk-analytics") {
      plotRiskMatrix("plot-risk-page");
    } else if (state.view === "inf-electrical") {
      const r = computeElectricalLocal();
      const e = state.el;
      const base = getThemePlotlyBase({ t: 38, l: 48, r: 22, b: 58 });
      Plotly.react("plot-el", [
        { x: [0, r.iLim, r.iLim, 0, 0], y: [0, 0, r.vLim, r.vLim, 0], fill: "toself", fillcolor: "rgba(16,185,129,0.16)", line: { color: "#10B981", dash: "dash" }, name: `${e.vclass} Band`, hoverinfo: "skip" },
        { x: [e.itdd], y: [e.vthd], mode: "markers+text", text: [`(${e.itdd.toFixed(1)}%, ${e.vthd.toFixed(1)}%)`], textposition: "top center", marker: { size: 15, color: e.vthd <= r.vLim && e.itdd <= r.iLim ? "#10B981" : "#EF4444", line: { color: "#fff", width: 2 } }, name: "Point" },
      ], { ...base, title: { text: `IEEE 519 Band (${e.vclass}, Isc/IL=${e.iscIl})`, font: { size: 12, color: base.font.color } }, xaxis: { range: [0, Math.max(12, r.iLim + 2)], title: "Current TDD (%)", gridcolor: base.gridColor }, yaxis: { range: [0, Math.max(8, r.vLim + 2)], title: "Voltage THD (%)", gridcolor: base.gridColor }, legend: { orientation: "h", y: -0.25 } }, { displayModeBar: false, responsive: true });
    } else if (state.view === "inf-thermal") {
      const r = computeThermalLocal();
      const t = state.th;
      const base = getThemePlotlyBase({ t: 38, l: 48, r: 22, b: 58 });
      Plotly.react("plot-th", [
        { x: [0, r.maxSafeLoad, r.maxSafeLoad, 0, 0], y: [5, 5, r.maxTemp, r.maxTemp, 5], fill: "toself", fillcolor: "rgba(16,185,129,0.16)", line: { color: "#10B981", dash: "dash" }, name: `${t.ashrae} Safe Zone`, hoverinfo: "skip" },
        { x: [t.load], y: [t.sup], mode: "markers+text", text: [`(${t.load} kW, ${t.sup.toFixed(1)}°C)`], textposition: "top center", marker: { size: 15, color: r.okTemp && r.okCap ? "#10B981" : "#EF4444", line: { color: "#fff", width: 2 } }, name: "CDU Point" },
      ], { ...base, title: { text: `ASHRAE ${t.ashrae} Operating Envelope`, font: { size: 12, color: base.font.color } }, xaxis: { range: [150, 1480], title: "Design Peak Load (kW)", gridcolor: base.gridColor }, yaxis: { range: [8, 52], title: "Supply Temp (°C)", gridcolor: base.gridColor }, legend: { orientation: "h", y: -0.25 } }, { displayModeBar: false, responsive: true });
    } else if (state.view === "inf-mechanical") {
      const p = state.pump;
      const pr = computePumpOperatingPointLocal();
      const base = getThemePlotlyBase({ t: 38, l: 50, r: 22, b: 58 });
      const qs = []; for (let q = 0; q <= 2600; q += 100) qs.push(q);
      Plotly.react("plot-pump", [
        { x: qs, y: qs.map((q) => p.h0 - p.a * q * q), mode: "lines", name: "Pump Curve H(Q)", line: { color: "#2563EB", width: 2.5 } },
        { x: qs, y: qs.map((q) => p.hs + p.k * q * q), mode: "lines", name: "System Curve H_sys(Q)", line: { color: "#F59E0B", width: 2.5 } },
        { x: [p.bepMin, p.bepMax, p.bepMax, p.bepMin, p.bepMin], y: [0, 0, Math.max(p.h0, 420), Math.max(p.h0, 420), 0], fill: "toself", fillcolor: "rgba(16,185,129,0.12)", line: { color: "#10B981", dash: "dot" }, name: "BEP Window", hoverinfo: "skip" },
        { x: [pr.qOp], y: [pr.hOp], mode: "markers+text", text: [`(${pr.qOp.toFixed(0)} L/m, ${pr.hOp.toFixed(0)} kPa)`], textposition: "top center", marker: { size: 13, color: pr.mathOk ? "#10B981" : "#EF4444", line: { color: "#fff", width: 2 } }, name: "Op Point" },
      ], { ...base, title: { text: "Pump Curve vs. System Resistance Curve", font: { size: 12, color: base.font.color } }, xaxis: { title: "Flow (L/min)", range: [0, 2600], gridcolor: base.gridColor }, yaxis: { title: "Head (kPa)", range: [0, Math.max(p.h0 + 40, 420)], gridcolor: base.gridColor }, legend: { orientation: "h", y: -0.25 } }, { displayModeBar: false, responsive: true });
    }
  }

  function plotRiskMatrix(id) {
    if (!document.getElementById(id)) return;
    const base = getThemePlotlyBase({ t: 28, l: 48, r: 30, b: 56 });
    const risks = state.snapshot.project.risks;
    const pos = ["top center", "bottom center", "middle left"];
    Plotly.react(id, [{ x: risks.map((r) => r.likelihood_score), y: risks.map((r) => r.severity_score), text: risks.map((r) => `${r.risk_id} (${r.asset_id})`), mode: "markers+text", textposition: risks.map((_, i) => pos[i % pos.length]), cliponaxis: false, marker: { size: risks.map((r) => Math.max(18, r.exposure_score * 1.85)), color: risks.map((r) => (state.remed[r.asset_id] ? "#10B981" : r.exposure_score >= 18 ? "#EF4444" : "#F59E0B")), line: { color: "#fff", width: 1.5 } } }], { ...base, xaxis: { range: [0.5, 5.6], dtick: 1, title: "Likelihood (1–5)", gridcolor: base.gridColor }, yaxis: { range: [0.5, 5.8], dtick: 1, title: "Severity (1–5)", gridcolor: base.gridColor } }, { displayModeBar: false, responsive: true });
  }

  function render() {
    if (!state.snapshot) return;
    renderSidebar();
    const mount = document.getElementById("workspace");
    if (state.detailAssetId) mount.innerHTML = renderAssetDetail();
    else if (state.view === "exec-dashboard") mount.innerHTML = renderExecutiveDashboard();
    else if (state.view === "mission-control") mount.innerHTML = renderMissionControl();
    else if (state.view.startsWith("npi-")) mount.innerHTML = renderNPI();
    else if (state.view.startsWith("sup-")) mount.innerHTML = renderSuppliers();
    else if (state.view === "inf-electrical") mount.innerHTML = renderElectrical();
    else if (state.view === "inf-thermal") mount.innerHTML = renderThermal();
    else if (state.view === "inf-mechanical") mount.innerHTML = renderMechanical();
    else if (state.view.startsWith("cx-")) mount.innerHTML = renderCommissioning();
    else if (state.view.startsWith("risk-")) mount.innerHTML = renderRisk();
    else if (state.view.startsWith("evd-")) mount.innerHTML = renderEvidence();
    else if (state.view.startsWith("ai-")) mount.innerHTML = renderAI();
    else if (state.view.startsWith("gov-")) mount.innerHTML = renderGovernance();
    else if (state.view === "adm-config") mount.innerHTML = renderPlanned("Configuration");
    else if (state.view === "adm-roles") mount.innerHTML = renderPlanned("Roles & RBAC");
    else mount.innerHTML = renderMissionControl();
    refreshIcons();
    renderPlots();
    const cxMap = { "cx-plans": "cx-sec-plans", "cx-testing": "cx-sec-testing", "cx-deficiencies": "cx-sec-deficiencies", "cx-handover": "cx-sec-handover" };
    if (cxMap[state.view]) setTimeout(() => document.getElementById(cxMap[state.view])?.scrollIntoView({ behavior: "smooth", block: "center" }), 40);
  }

  function setupGlobalSearch() {
    const input = document.getElementById("global-search");
    const box = document.getElementById("search-results");
    input.addEventListener("input", () => {
      const q = input.value.trim().toLowerCase();
      if (!q || !state.snapshot) { box.classList.remove("open"); box.innerHTML = ""; return; }
      const hits = [];
      state.snapshot.project.assets.forEach((a) => { if (`${a.asset_id} ${a.name}`.toLowerCase().includes(q)) hits.push({ label: `${a.asset_id} — ${a.name}`, kind: "Asset", go: () => window.DCIQ.openAssetDetail(a.asset_id) }); });
      state.snapshot.mechanical.equipment.forEach((m) => { if (`${m.equipment_id} ${m.description}`.toLowerCase().includes(q)) hits.push({ label: `${m.equipment_id} — ${m.description}`, kind: "Mech", go: () => window.DCIQ.openAssetDetail(m.equipment_id) }); });
      state.snapshot.project.risks.forEach((r) => { if (`${r.risk_id} ${r.title}`.toLowerCase().includes(q)) hits.push({ label: `${r.risk_id} — ${r.title}`, kind: "Risk", go: () => window.DCIQ.navigate("risk-register") }); });
      box.innerHTML = hits.length ? hits.slice(0, 8).map((h, i) => `<button class="search-hit" data-i="${i}"><span>${esc(h.label)}</span><span class="pill pill-info">${esc(h.kind)}</span></button>`).join("") : `<div class="empty-state" style="padding:12px;">No matches</div>`;
      box.querySelectorAll(".search-hit").forEach((el) => el.addEventListener("click", () => { box.classList.remove("open"); input.value = ""; hits[Number(el.dataset.i)].go(); }));
      box.classList.add("open");
    });
    document.addEventListener("click", (e) => { if (!e.target.closest(".search-wrap")) box.classList.remove("open"); });
  }

  const TOUR = [
    { view: "mission-control", target: "mc-kpis", title: "1. Executive KPI Summary", body: "Clickable cards showing real DC-001 readiness, blocked assets, config conflicts, critical items, and handover gate." },
    { view: "mission-control", target: "mc-gates", title: "2. G0–G6 Lifecycle Gates", body: "What-if toggles preview remediation without faking approved field closure." },
    { view: "mission-control", target: "mc-twin", title: "3. Interactive Digital Twin", body: "Click any node to open its 10-tab engineering dossier with SHA-256 evidence." },
    { view: "gov-approvals", target: null, title: "4. Human-Only Governance", body: "Authorized human roles only — AI agents are hard-blocked at the backend policy layer." },
  ];
  function startTour() { state.tourIdx = 0; showTour(); }
  function moveTour(d) { state.tourIdx += d; if (state.tourIdx < 0) state.tourIdx = 0; if (state.tourIdx >= TOUR.length) { endTour(); return; } showTour(); }
  function showTour() {
    document.querySelectorAll(".tour-highlight").forEach((x) => x.classList.remove("tour-highlight"));
    const s = TOUR[state.tourIdx]; state.view = s.view; state.detailAssetId = null; render();
    if (s.target) { const el = document.getElementById(s.target); el?.classList.add("tour-highlight"); el?.scrollIntoView({ behavior: "smooth", block: "center" }); }
    document.getElementById("tour-tag").textContent = `Step ${state.tourIdx + 1} of ${TOUR.length}`;
    document.getElementById("tour-title").textContent = s.title;
    document.getElementById("tour-body").textContent = s.body;
    document.getElementById("tour-backdrop").classList.add("active");
    document.getElementById("tour-card").classList.add("active");
  }
  function endTour() { state.tourIdx = -1; document.querySelectorAll(".tour-highlight").forEach((x) => x.classList.remove("tour-highlight")); document.getElementById("tour-backdrop").classList.remove("active"); document.getElementById("tour-card").classList.remove("active"); }

  window.DCIQ = {
    navigate: (v) => { state.view = v; state.detailAssetId = null; document.getElementById("sidebar").classList.remove("mobile-open"); document.getElementById("sidebar-backdrop").classList.remove("active"); render(); window.scrollTo({ top: 0, behavior: "smooth" }); },
    openAssetDetail: (id, tab) => { state.detailAssetId = id; state.detailTab = tab || "Overview"; render(); window.scrollTo({ top: 0, behavior: "smooth" }); },
    setDetailTab: (t) => { state.detailTab = t; render(); },
    toggleGroup: (gid) => { if (state.collapsedGroups.has(gid)) state.collapsedGroups.delete(gid); else state.collapsedGroups.add(gid); renderSidebar(); refreshIcons(); },
    setRemed: (id, v) => { state.remed[id] = Boolean(v); render(); },
    setAllRemed: (v) => { ASSET_ORDER.forEach((id) => { state.remed[id] = Boolean(v); }); render(); },
    dismissQuickStart: () => { state.quickStartDismissed = true; render(); },
    setFilter: (k, v) => { state.tableFilters[k] = v; render(); },
    sortAttention: (k) => { if (state.tableFilters.sortKey === k) state.tableFilters.sortAsc = !state.tableFilters.sortAsc; else { state.tableFilters.sortKey = k; state.tableFilters.sortAsc = true; } render(); },
    sortSup: (k) => { if (state.tableFilters.supSort === k) state.tableFilters.supAsc = !state.tableFilters.supAsc; else { state.tableFilters.supSort = k; state.tableFilters.supAsc = true; } render(); },
    setEl: (k, v) => { state.el[k] = Number(v); state.el.lastApiResult = null; render(); },
    setElStr: (k, v) => { state.el[k] = v; state.el.lastApiResult = null; render(); },
    setElBool: (k, v) => { state.el[k] = Boolean(v); state.el.lastApiResult = null; render(); },
    runElectricalApi: runElectricalViaApi,
    setTh: (k, v) => { state.th[k] = Number(v); state.th.lastApiResult = null; render(); },
    setThStr: (k, v) => { state.th[k] = v; state.th.lastApiResult = null; render(); },
    setThBool: (k, v) => { state.th[k] = Boolean(v); state.th.lastApiResult = null; render(); },
    runThermalApi: runThermalViaApi,
    setTrace: (id) => { state.selectedTraceId = id; render(); },
    setPump: (k, v) => { state.pump[k] = Number(v); state.pump.lastApiResult = null; render(); },
    setPumpBool: (k, v) => { state.pump[k] = Boolean(v); state.pump.lastApiResult = null; render(); },
    runPumpApi: runPumpViaApi,
    submitEvidenceLive,
    toggleInjection: () => { state.injectionPreview = !state.injectionPreview; render(); },
    selectAgent: (n) => { state.selectedAgent = n; render(); },
    requestGovConfirm: () => {
      const asset = document.getElementById("gov-asset").value;
      const role = document.getElementById("gov-role").value;
      const decision = document.getElementById("gov-decision").value;
      const rationale = document.getElementById("gov-rationale").value.trim();
      state.pendingGovAction = { asset, role, decision, rationale };
      document.getElementById("confirm-body").innerHTML = `Record <strong class="mono">${esc(decision)}</strong> on <strong class="mono">${esc(asset)}</strong> as <strong class="mono">${esc(role)}</strong>?<div style="margin-top:8px; padding:8px; background:var(--bg-elevated); border-radius:6px;">${esc(rationale)}</div>`;
      document.getElementById("confirm-modal").classList.add("open");
    },
    startTour,
  };

  window.toggleSidebar = () => document.getElementById("sidebar").classList.toggle("collapsed");
  window.openMobileSidebar = () => { document.getElementById("sidebar").classList.add("mobile-open"); document.getElementById("sidebar-backdrop").classList.add("active"); };
  window.closeMobileSidebar = () => { document.getElementById("sidebar").classList.remove("mobile-open"); document.getElementById("sidebar-backdrop").classList.remove("active"); };
  window.setMode = (m) => { state.mode = m === "pro" ? "pro" : "guided"; document.body.className = `mode-${state.mode}`; document.getElementById("btn-mode-guided").classList.toggle("active", state.mode === "guided"); document.getElementById("btn-mode-pro").classList.toggle("active", state.mode === "pro"); writeStorage("dciq_ux_mode", state.mode); render(); };
  window.setPersona = (p) => { state.persona = p; writeStorage("dciq_persona", p); window.setMode(p === "executive" ? "guided" : "pro"); };
  window.toggleTheme = () => { state.theme = state.theme === "dark" ? "light" : "dark"; document.documentElement.setAttribute("data-theme", state.theme); document.getElementById("theme-toggle-btn").innerHTML = icon(state.theme === "dark" ? "sun" : "moon"); writeStorage("dciq_theme", state.theme); render(); };
  window.copyExecutiveSummary = async () => {
    const live = getOverallLive();
    const txt = `DataCenter IQ v${APP_VERSION} — ${state.snapshot.project.project_id}\nGate: ${live.gate} | Score: ${live.avgScore.toFixed(1)}/100 | Blocked: ${live.blocked}/4 | Mode: ${state.runtimeMode}\n© Nikhil Bhoite · DataCenter IQ`;
    try { await navigator.clipboard.writeText(txt); showToast("Executive Summary copied"); } catch (_e) { showToast("Copy unavailable"); }
  };
  function closeReleaseModal() { document.getElementById("release-modal")?.classList.remove("open"); }
  function openReleaseModal() {
    const m = state.manifest;
    const body = document.getElementById("release-modal-body");
    if (!body) return;
    const sha = m?.commit_sha_short || state.healthInfo?.commit_sha || "local";
    const relDate = m?.release_date_utc ? m.release_date_utc.slice(0, 19).replace("T", " ") + " UTC" : "Offline fallback";
    const filesHtml = m?.files
      ? `<div class="table-wrap" style="margin-top:10px;"><table><thead><tr><th>Artifact</th><th>Bytes</th><th>SHA-256</th></tr></thead><tbody>${Object.entries(m.files).map(([f, meta]) => `<tr><td class="mono">${esc(f)}</td><td class="mono">${esc(meta.bytes)}</td><td><span class="hash-chip" title="${esc(meta.sha256)}">${esc(meta.sha256.slice(0, 20))}…</span></td></tr>`).join("")}</tbody></table></div>`
      : `<div class="empty-state" style="padding:12px;">Manifest offline — serve via GitHub Pages or FastAPI to inspect SHA-256 parity hashes.</div>`;
    body.innerHTML = `
      <div class="kv-row"><span>Release Version</span><strong class="mono">v${esc(m?.version || APP_VERSION)}</strong></div>
      <div class="kv-row"><span>Commit SHA</span><span class="mono">${esc(sha)}</span></div>
      <div class="kv-row"><span>Release Date</span><span class="mono">${esc(relDate)}</span></div>
      <div class="kv-row"><span>Active Runtime Mode</span><span class="pill ${state.runtimeMode === "LIVE_API" ? "pill-ok" : "pill-warn"}">${esc(state.runtimeMode)}</span></div>
      <div class="kv-row"><span>Calculation Engine</span><span class="mono">${esc(m?.engine_version || "1.5.2-verified")}</span></div>
      <div class="kv-row"><span>Verified Test Count</span><span class="mono">${esc(m?.pytest_count ?? "201")} passed · ${esc(m?.ruff_errors ?? 0)} ruff errors</span></div>
      ${filesHtml}
      <div style="margin-top:8px; font-size:10.5px; color:var(--text-muted); font-family:var(--mono);">© Nikhil Bhoite · DataCenter IQ</div>
    `;
    document.getElementById("release-modal")?.classList.add("open");
  }
  window.openReleaseModal = openReleaseModal;
  window.closeReleaseModal = closeReleaseModal;

  window.closeConfirmModal = closeConfirmModal;
  window.confirmGovernanceExecution = confirmGovernanceExecution;
  window.endTour = endTour;
  window.moveTour = moveTour;

  document.addEventListener("keydown", (ev) => {
    const tag = (ev.target && ev.target.tagName) ? ev.target.tagName.toLowerCase() : "";
    if (ev.key === "Escape") { closeConfirmModal(); closeReleaseModal(); window.closeMobileSidebar(); if (state.tourIdx >= 0) endTour(); return; }
    if (tag === "input" || tag === "textarea" || tag === "select" || ev.metaKey || ev.ctrlKey || ev.altKey) return;
    const k = ev.key.toLowerCase();
    if (ev.key === "/") { ev.preventDefault(); document.getElementById("global-search").focus(); }
    else if (k === "1") window.DCIQ.navigate("mission-control");
    else if (k === "2") window.DCIQ.navigate("inf-electrical");
    else if (k === "3") window.DCIQ.navigate("ai-workspace");
    else if (k === "4") window.DCIQ.navigate("gov-approvals");
    else if (k === "g") window.setMode(state.mode === "guided" ? "pro" : "guided");
    else if (k === "s") window.DCIQ.setAllRemed(true);
    else if (k === "r") window.DCIQ.setAllRemed(false);
  });

  async function init() {
    document.documentElement.setAttribute("data-theme", state.theme);
    document.getElementById("theme-toggle-btn").innerHTML = icon(state.theme === "dark" ? "sun" : "moon");
    document.getElementById("persona-select").value = state.persona;
    document.body.className = `mode-${state.mode}`;
    document.getElementById("btn-mode-guided").classList.toggle("active", state.mode === "guided");
    document.getElementById("btn-mode-pro").classList.toggle("active", state.mode === "pro");
    setupGlobalSearch();

    // Detect Live FastAPI backend
    try {
      const h = await fetch(apiUrl("/api/v1/health"), { cache: "no-store" });
      if (h.ok) {
        const info = await h.json();
        if (info && info.service === "datacenter-iq") {
          state.runtimeMode = "LIVE_API";
          state.healthInfo = info;
        }
      }
    } catch (_e) { state.runtimeMode = "STATIC_DEMO"; }

    try {
      const mResp = await fetch("./release_manifest.json", { cache: "no-store" });
      if (mResp.ok) state.manifest = await mResp.json();
    } catch (_e) { state.manifest = null; }

    try {
      const resp = await fetch("./dc001_snapshot.json", { cache: "no-store" });
      if (!resp.ok) throw new Error("HTTP " + resp.status);
      state.snapshot = await resp.json();
    } catch (_e) { state.snapshot = window.__INLINE_SNAPSHOT__; }

    if (state.runtimeMode === "LIVE_API") await refreshLiveAudit();
    render();
  }

  init();
})();
