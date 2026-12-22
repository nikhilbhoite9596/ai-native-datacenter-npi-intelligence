/* DataCenter IQ v1.3 — Modular Enterprise Client Workbench (Zero Build Step) */
(function () {
  "use strict";

  const REPO_URL = "https://github.com/nikhilbhoite9596/ai-native-datacenter-npi-intelligence";
  const ASHRAE_LIMITS = { W17: 17.0, W27: 27.0, W32: 32.0, W45: 45.0 };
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

  /* ---------------- Navigation Schema (10 Enterprise Domains) ---------------- */
  const NAV_DOMAINS = [
    {
      label: "1. Overview",
      items: [
        { id: "exec-dashboard", label: "Executive Dashboard", icon: "layout-dashboard" },
        { id: "mission-control", label: "Mission Control", icon: "radar" },
      ],
    },
    {
      label: "2. NPI Management",
      items: [
        { id: "npi-projects", label: "Projects", icon: "folder-kanban" },
        { id: "npi-requirements", label: "Requirements", icon: "list-checks" },
        { id: "npi-assets", label: "Asset Readiness", icon: "cpu" },
      ],
    },
    {
      label: "3. Supplier Engineering",
      items: [
        { id: "sup-qual", label: "Supplier Qualification", icon: "shield-check" },
        { id: "sup-quality", label: "Supplier Quality", icon: "award" },
        { id: "sup-capa", label: "NCR / CAPA", icon: "clipboard-x" },
      ],
    },
    {
      label: "4. Infrastructure",
      items: [
        { id: "inf-electrical", label: "Electrical Engineering", icon: "zap" },
        { id: "inf-mechanical", label: "Mechanical Engineering", icon: "cog" },
        { id: "inf-thermal", label: "Thermal Engineering", icon: "thermometer" },
      ],
    },
    {
      label: "5. Commissioning",
      items: [
        { id: "cx-plans", label: "Commissioning Plans", icon: "git-branch" },
        { id: "cx-testing", label: "Testing", icon: "flask-conical" },
        { id: "cx-deficiencies", label: "Deficiencies", icon: "alert-triangle" },
        { id: "cx-handover", label: "Handover", icon: "check-circle-2" },
      ],
    },
    {
      label: "6. Risk Intelligence",
      items: [
        { id: "risk-register", label: "Risk Register", icon: "shield-alert" },
        { id: "risk-analytics", label: "Risk Analytics", icon: "activity" },
      ],
    },
    {
      label: "7. Evidence Center",
      items: [
        { id: "evd-docs", label: "Documents", icon: "file-text" },
        { id: "evd-trace", label: "Evidence Traceability", icon: "fingerprint" },
      ],
    },
    {
      label: "8. AI Intelligence",
      items: [
        { id: "ai-workspace", label: "Agent Workspace", icon: "bot" },
        { id: "ai-findings", label: "Specialist Findings", icon: "sparkles" },
        { id: "ai-critic", label: "Independent Critic", icon: "scale" },
      ],
    },
    {
      label: "9. Governance",
      items: [
        { id: "gov-approvals", label: "Approvals", icon: "stamp" },
        { id: "gov-waivers", label: "Waivers", icon: "file-warning" },
        { id: "gov-audit", label: "Audit Trail", icon: "history" },
      ],
    },
    {
      label: "10. Administration",
      items: [
        { id: "adm-config", label: "Configuration", icon: "settings", planned: true },
        { id: "adm-roles", label: "Roles", icon: "users", planned: true },
      ],
    },
  ];

  const ASSET_DETAIL_TABS = [
    "Overview",
    "Technical Specs",
    "Requirements",
    "Supplier Docs",
    "Installation",
    "Validation",
    "Commissioning",
    "Open Risks",
    "Evidence (SHA-256)",
    "Approval History",
  ];

  /* ---------------- Central State Store ---------------- */
  const state = {
    snapshot: null,
    view: "mission-control",
    detailAssetId: null,
    detailTab: "Overview",
    mode: readStorage("dciq_ux_mode", "guided"),
    theme: readStorage("dciq_theme", "dark"),
    persona: readStorage("dciq_persona", "executive"),
    sidebarCollapsed: false,
    quickStartDismissed: false,
    remed: { "UPS-001": false, "SWG-001": false, "CDU-001": false, "RCK-001": false },
    injectionPreview: false,
    selectedAgent: "Evidence Reviewer",
    tableFilters: { attention: "", attentionSev: "ALL", risk: "", evidence: "", sortKey: "severity", sortAsc: true },
    auditLog: [],
    pendingGovAction: null,
    tourIdx: -1,
    el: { mod: 5, load: 1780, vthd: 1.8, itdd: 3.4, fault: 78, aic: 100, amb: 40 },
    th: { ashrae: "W32", medium: "HYDROSTATIC", load: 1000, sup: 34.8, dt: 10.0, dp: 148, pfin: 398.8, hold: 120 },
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
  function icon(name) {
    return `<i data-lucide="${esc(name)}"></i>`;
  }
  function refreshIcons() {
    if (window.lucide && typeof window.lucide.createIcons === "function") window.lucide.createIcons();
  }
  function cssVar(name) {
    return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  }
  function gateLabel(gate) {
    if (state.mode === "guided") {
      return gate === "ELIGIBLE_FOR_HUMAN_APPROVAL" ? "READY — Awaiting Human Sign-Off" : "STOP — Not Safe to Launch";
    }
    return gate;
  }
  function pillClassForStatus(status) {
    if (["VERIFIED", "QUALIFIED", "ELIGIBLE_FOR_HUMAN_APPROVAL", "ALLOWED", "COVERED", "SIGNED", "CLOSED"].includes(status)) return "pill-ok";
    if (["CONDITIONAL", "WARNING", "MAJOR", "PENDING", "INCOMPLETE", "REVIEW_REQUIRED", "PLANNED", "REQUIRED"].includes(status)) return "pill-warn";
    if (["CRITICAL_BLOCK", "FAILED", "QUALITY_HOLD", "DISQUALIFIED", "CRITICAL", "DENIED", "MISSING", "CONFLICTING_REVISION", "BLOCKED", "OPEN"].includes(status)) return "pill-danger";
    return "pill-info";
  }

  /* ---------------- Live Remediation Derivations (Real Snapshot Backed) ---------------- */
  function getAssetLive(assetId) {
    const fixed = Boolean(state.remed[assetId]);
    const base = state.snapshot.npi_readiness.asset_scores.find((a) => a.asset_id === assetId);
    const after = state.snapshot.remediation_model?.asset_scores_after?.[assetId];
    const chosen = fixed && after ? after : base;
    return {
      asset_id: assetId,
      fixed,
      score: chosen ? chosen.npi_readiness_score : 0,
      gate: chosen ? chosen.gate_status : "CRITICAL_BLOCK",
      base,
    };
  }

  function getOverallLive() {
    const states = ASSET_ORDER.map((id) => getAssetLive(id));
    const avgScore = Math.round((states.reduce((s, a) => s + a.score, 0) / states.length) * 10) / 10;
    const blocked = states.filter((a) => a.gate !== "ELIGIBLE_FOR_HUMAN_APPROVAL").length;
    const conflicts = state.remed["RCK-001"] ? 0 : state.snapshot.npi_readiness.config_conflict_count;
    const openCrit = state.snapshot.open_items.filter((i) => i.severity === "CRITICAL" && !state.remed[i.asset_id]).length;
    const gate = blocked === 0 ? "ELIGIBLE_FOR_HUMAN_APPROVAL" : "CRITICAL_BLOCK";
    const anySimulated = Object.values(state.remed).some(Boolean);
    return { states, avgScore, blocked, conflicts, openCrit, gate, anySimulated };
  }

  function getThemePlotlyBase(extraMargin) {
    const textCol = cssVar("--chart-text") || "#CBD5E1";
    const gridCol = cssVar("--chart-grid") || "rgba(148,163,184,0.14)";
    const wmCol = cssVar("--chart-wm") || "rgba(148,163,184,0.48)";
    return {
      paper_bgcolor: "transparent",
      plot_bgcolor: "transparent",
      font: { color: textCol, family: "Inter, sans-serif", size: 11.5 },
      margin: extraMargin || { t: 28, l: 48, r: 22, b: 56 },
      gridColor: gridCol,
      annotations: [
        {
          text: "© Nikhil Bhoite · DataCenter IQ",
          xref: "paper", yref: "paper", x: 0.99, y: 0,
          xanchor: "right", yanchor: "bottom", showarrow: false,
          font: { family: "JetBrains Mono", size: 9, color: wmCol },
          yshift: -38,
        },
      ],
    };
  }

  /* ---------------- Toast & Modal ---------------- */
  function showToast(msg) {
    const el = document.getElementById("toast");
    if (!el) return;
    el.textContent = msg;
    el.classList.add("show");
    clearTimeout(showToast._t);
    showToast._t = setTimeout(() => el.classList.remove("show"), 2400);
  }

  function closeConfirmModal() {
    document.getElementById("confirm-modal").classList.remove("open");
    state.pendingGovAction = null;
  }

  function confirmGovernanceExecution() {
    if (!state.pendingGovAction) return;
    const { asset, role, decision, rationale } = state.pendingGovAction;
    const gate = asset === "PROJECT" ? getOverallLive().gate : getAssetLive(asset).gate;
    let outcome = "DENIED";
    let reason = "";
    if (rationale.length < 10) {
      reason = "Denied: rationale must be at least 10 characters.";
    } else if (!AUTHORIZED_APPROVAL_ROLES.has(role)) {
      reason = `Denied: role '${role}' is not authorized for gate approvals.`;
    } else if (decision === "REJECTED") {
      outcome = "REJECTED";
      reason = `Rejected by ${role} at ${gate}.`;
    } else if (gate === "CRITICAL_BLOCK") {
      if (decision === "APPROVED") {
        reason = "Denied: CRITICAL_BLOCK asset cannot be Approved directly.";
      } else if (!AUTHORIZED_WAIVER_ROLES.has(role)) {
        reason = `Denied: role '${role}' cannot issue waivers on CRITICAL_BLOCK.`;
      } else {
        outcome = "ALLOWED";
        reason = `Conditional waiver logged by ${role} (48h closure condition).`;
      }
    } else {
      outcome = "ALLOWED";
      reason = `Approved by ${role} (${asset} remediated & ELIGIBLE_FOR_HUMAN_APPROVAL).`;
    }
    state.auditLog.unshift({
      time: new Date().toISOString().slice(11, 19),
      asset, role, decision, outcome, reason, rationale,
    });
    closeConfirmModal();
    showToast(`Policy evaluated: ${outcome}`);
    render();
  }

  /* ---------------- Navigation & Top Bar Controls ---------------- */
  function renderSidebar() {
    const live = getOverallLive();
    const nav = document.getElementById("sidebar-nav");
    nav.innerHTML = NAV_DOMAINS.map((grp) => `
      <div class="nav-group">
        <div class="nav-group-label">${esc(grp.label)}</div>
        ${grp.items.map((it) => {
          const active = state.view === it.id && !state.detailAssetId;
          let badge = "";
          if (it.planned) badge = `<span class="nav-badge planned">Planned</span>`;
          else if (it.id === "cx-deficiencies" && live.openCrit > 0) badge = `<span class="nav-badge danger">${state.snapshot.commissioning.total_open_deficiencies}</span>`;
          else if (it.id === "sup-capa") badge = `<span class="nav-badge danger">${state.snapshot.suppliers_evidence.suppliers.reduce((s, x) => s + x.capa_overdue_count, 0)}</span>`;
          return `
            <button class="nav-item ${active ? "active" : ""}" onclick="DCIQ.navigate('${it.id}')" title="${esc(it.label)}">
              ${icon(it.icon)}
              <span class="nav-label">${esc(it.label)}</span>
              ${badge}
            </button>
          `;
        }).join("")}
      </div>
    `).join("");

    const pill = document.getElementById("topbar-gate-pill");
    if (pill) {
      pill.textContent = gateLabel(live.gate);
      pill.className = "pill " + pillClassForStatus(live.gate);
    }
  }

  function navigate(viewId) {
    state.view = viewId;
    state.detailAssetId = null;
    closeMobileSidebar();
    render();
    document.getElementById("workspace")?.scrollTo?.(0, 0);
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function openAssetDetail(assetId, tab) {
    state.detailAssetId = assetId;
    state.detailTab = tab || "Overview";
    closeMobileSidebar();
    render();
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function toggleSidebar() {
    state.sidebarCollapsed = !state.sidebarCollapsed;
    document.getElementById("sidebar").classList.toggle("collapsed", state.sidebarCollapsed);
    setTimeout(() => resizeActivePlots(), 220);
  }
  function openMobileSidebar() {
    document.getElementById("sidebar").classList.add("mobile-open");
    document.getElementById("sidebar-backdrop").classList.add("active");
  }
  function closeMobileSidebar() {
    document.getElementById("sidebar").classList.remove("mobile-open");
    document.getElementById("sidebar-backdrop").classList.remove("active");
  }

  function setMode(mode) {
    state.mode = mode === "pro" ? "pro" : "guided";
    document.body.classList.toggle("mode-guided", state.mode === "guided");
    document.body.classList.toggle("mode-pro", state.mode === "pro");
    document.getElementById("btn-mode-guided").classList.toggle("active", state.mode === "guided");
    document.getElementById("btn-mode-pro").classList.toggle("active", state.mode === "pro");
    writeStorage("dciq_ux_mode", state.mode);
    render();
  }

  function setPersona(persona) {
    state.persona = persona;
    document.getElementById("persona-select").value = persona;
    writeStorage("dciq_persona", persona);
    const defaultMode = persona === "executive" ? "guided" : "pro";
    if (persona === "executive" && state.mode !== "guided") setMode("guided");
    else if (persona === "engineer" && state.mode !== "pro") setMode("pro");
    else render();
    showToast(`Persona: ${persona} (${defaultMode === "guided" ? "Guided" : "Pro"} lens)`);
  }

  function toggleTheme() {
    state.theme = state.theme === "dark" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", state.theme);
    const btn = document.getElementById("theme-toggle-btn");
    if (btn) btn.innerHTML = icon(state.theme === "dark" ? "sun" : "moon");
    writeStorage("dciq_theme", state.theme);
    render();
  }

  function setRemed(assetId, checked) {
    state.remed[assetId] = Boolean(checked);
    render();
  }
  function setAllRemed(flag) {
    ASSET_ORDER.forEach((id) => { state.remed[id] = Boolean(flag); });
    render();
    showToast(flag ? "Simulated all 4 fixes (What-If Only)" : "Reset to baseline DC-001");
  }

  async function copyExecutiveSummary() {
    if (!state.snapshot) return;
    const live = getOverallLive();
    const lines = [
      "DataCenter IQ v1.3 — Executive Readiness Brief",
      `Project: ${state.snapshot.project.project_id} (${state.snapshot.project.site} ${state.snapshot.project.facility})`,
      `Overall Gate: ${live.gate}`,
      `NPI Readiness Score: ${live.avgScore.toFixed(1)} / 100`,
      `Assets Blocked: ${live.blocked} / 4`,
      `Config Conflicts: ${live.conflicts}`,
      `Open Critical Items: ${live.openCrit}`,
      `Simulation Active: ${live.anySimulated ? "YES (What-If Only — Not Approved)" : "NO (Baseline)"}`,
      "© Nikhil Bhoite · DataCenter IQ",
    ];
    try {
      await navigator.clipboard.writeText(lines.join("\n"));
      showToast("Executive Summary copied");
    } catch (_e) {
      showToast("Copy unavailable in this browser");
    }
  }

  /* ---------------- Global Search ---------------- */
  function setupGlobalSearch() {
    const input = document.getElementById("global-search");
    const box = document.getElementById("search-results");
    input.addEventListener("input", () => {
      const q = input.value.trim().toLowerCase();
      if (!q || !state.snapshot) { box.classList.remove("open"); box.innerHTML = ""; return; }
      const hits = [];
      state.snapshot.project.assets.forEach((a) => {
        if (`${a.asset_id} ${a.name} ${FRIENDLY_NAMES[a.asset_id] || ""}`.toLowerCase().includes(q)) {
          hits.push({ label: `${a.asset_id} — ${a.name}`, kind: "Asset", go: () => openAssetDetail(a.asset_id) });
        }
      });
      state.snapshot.mechanical.equipment.forEach((m) => {
        if (`${m.equipment_id} ${m.description} ${m.equipment_type}`.toLowerCase().includes(q)) {
          hits.push({ label: `${m.equipment_id} — ${m.description}`, kind: "Mechanical", go: () => openAssetDetail(m.equipment_id) });
        }
      });
      state.snapshot.lifecycle_gates.gates.forEach((g) => {
        if (`${g.gate_id} ${g.gate_name}`.toLowerCase().includes(q)) {
          hits.push({ label: `${g.gate_id} — ${g.gate_name}`, kind: "Gate", go: () => navigate("mission-control") });
        }
      });
      state.snapshot.project.evidence.forEach((e) => {
        if (`${e.evidence_id} ${e.title} ${e.sha256}`.toLowerCase().includes(q)) {
          hits.push({ label: `${e.evidence_id} — ${e.title}`, kind: "Evidence", go: () => navigate("evd-trace") });
        }
      });
      state.snapshot.project.risks.forEach((r) => {
        if (`${r.risk_id} ${r.title}`.toLowerCase().includes(q)) {
          hits.push({ label: `${r.risk_id} — ${r.title}`, kind: "Risk", go: () => navigate("risk-register") });
        }
      });
      NAV_DOMAINS.flatMap((d) => d.items).forEach((n) => {
        if (n.label.toLowerCase().includes(q)) hits.push({ label: n.label, kind: "View", go: () => navigate(n.id) });
      });

      if (!hits.length) {
        box.innerHTML = `<div class="empty-state" style="padding:14px;">No matches for "${esc(q)}"</div>`;
      } else {
        box.innerHTML = hits.slice(0, 10).map((h, i) => `
          <button class="search-hit" data-hit="${i}">
            <span>${esc(h.label)}</span>
            <span class="pill pill-info">${esc(h.kind)}</span>
          </button>
        `).join("");
        box.querySelectorAll(".search-hit").forEach((el) => {
          el.addEventListener("click", () => {
            const idx = Number(el.dataset.hit);
            box.classList.remove("open");
            input.value = "";
            hits[idx].go();
          });
        });
      }
      box.classList.add("open");
    });
    document.addEventListener("click", (e) => {
      if (!e.target.closest(".search-wrap")) box.classList.remove("open");
    });
  }

  /* ---------------- Spotlight Tour ---------------- */
  const TOUR_STEPS = [
    { view: "mission-control", target: "mc-kpis", title: "1. Executive KPI Summary", body: "These clickable cards surface DC-001's exact readiness score, blocked assets, config conflicts, critical items, and handover gate." },
    { view: "mission-control", target: "mc-gates", title: "2. Lifecycle Readiness & Simulator", body: "Inspect G0–G6 gates and L1–L5 commissioning progress. Use the 4 what-if toggles to preview fixes without faking real field approvals." },
    { view: "mission-control", target: "mc-twin", title: "3. Interactive Digital Twin", body: "Click any asset node (SWG-001, UPS-001, CDU-001, RCK-001) to open its dedicated 10-tab engineering detail view with SHA-256 evidence." },
    { view: "gov-approvals", target: null, title: "4. Human-Only Governance Gate", body: "Only authorized human roles can approve or waive gates — AI agents are hard-blocked at the backend policy layer, and every action needs confirmation." },
  ];
  function startTour() { state.tourIdx = 0; renderTour(); }
  function moveTour(d) {
    state.tourIdx += d;
    if (state.tourIdx < 0) state.tourIdx = 0;
    if (state.tourIdx >= TOUR_STEPS.length) { endTour(); return; }
    renderTour();
  }
  function renderTour() {
    document.querySelectorAll(".tour-highlight").forEach((el) => el.classList.remove("tour-highlight"));
    const step = TOUR_STEPS[state.tourIdx];
    if (state.view !== step.view || state.detailAssetId) {
      state.view = step.view; state.detailAssetId = null; render();
    }
    if (step.target) {
      const el = document.getElementById(step.target);
      if (el) { el.classList.add("tour-highlight"); el.scrollIntoView({ behavior: "smooth", block: "center" }); }
    }
    document.getElementById("tour-tag").textContent = `Step ${state.tourIdx + 1} of ${TOUR_STEPS.length}`;
    document.getElementById("tour-title").textContent = step.title;
    document.getElementById("tour-body").textContent = step.body;
    document.getElementById("tour-prev").style.visibility = state.tourIdx === 0 ? "hidden" : "visible";
    document.getElementById("tour-next").textContent = state.tourIdx === TOUR_STEPS.length - 1 ? "Finish ✓" : "Next →";
    document.getElementById("tour-backdrop").classList.add("active");
    document.getElementById("tour-card").classList.add("active");
  }
  function endTour() {
    state.tourIdx = -1;
    document.querySelectorAll(".tour-highlight").forEach((el) => el.classList.remove("tour-highlight"));
    document.getElementById("tour-backdrop").classList.remove("active");
    document.getElementById("tour-card").classList.remove("active");
  }

  /* ---------------- View Renderers ---------------- */
  function pageHead(crumb, title, sub, rightHtml) {
    return `
      <div class="page-header">
        <div>
          <div class="breadcrumb">${esc(crumb)}</div>
          <h1 class="page-title">${esc(title)}</h1>
          <p class="page-sub">${esc(sub)}</p>
        </div>
        <div style="display:flex; gap:8px; align-items:center; flex-wrap:wrap;">${rightHtml || ""}</div>
      </div>
    `;
  }

  function renderMissionControl() {
    const live = getOverallLive();
    const gates = state.snapshot.lifecycle_gates.gates;
    const isGuided = state.mode === "guided";

    const quickStart = !state.quickStartDismissed ? `
      <div class="callout guided-only">
        <div>
          <strong>Quick Start — Explore DC-001 in 30 Seconds:</strong>
          <span style="color:var(--text-secondary);"> Click any KPI card, open an equipment node on the map, or launch the guided tour.</span>
        </div>
        <div style="display:flex; gap:6px; flex-wrap:wrap;">
          <button class="btn btn-sm" onclick="DCIQ.startTour()">Start 45s Tour</button>
          <button class="btn-ghost btn-sm" onclick="DCIQ.openAssetDetail('RCK-001')">Inspect RCK-001</button>
          <button class="btn-ghost btn-sm" onclick="DCIQ.setAllRemed(true)">Simulate All Fixes</button>
          <button class="btn-ghost btn-sm" onclick="DCIQ.dismissQuickStart()">✕</button>
        </div>
      </div>
    ` : "";

    const attentionRows = state.snapshot.open_items
      .filter((i) => {
        const q = state.tableFilters.attention.trim().toLowerCase();
        const sevOk = state.tableFilters.attentionSev === "ALL" || i.severity === state.tableFilters.attentionSev;
        const txtOk = !q || `${i.item_id} ${i.asset_id} ${i.description} ${i.owner_role}`.toLowerCase().includes(q);
        return sevOk && txtOk;
      })
      .sort((a, b) => {
        const k = state.tableFilters.sortKey;
        const dir = state.tableFilters.sortAsc ? 1 : -1;
        return String(a[k] ?? "").localeCompare(String(b[k] ?? "")) * dir;
      });

    const mechBlocked = state.snapshot.mechanical.equipment_blocked;
    const l3Ok = state.remed["UPS-001"] && state.remed["RCK-001"] && mechBlocked === 0;
    const l4Ok = state.remed["UPS-001"] && state.remed["SWG-001"] && state.remed["CDU-001"];

    return `
      ${pageHead(
        "Overview / Mission Control",
        isGuided ? "DC-001 Launch Readiness Overview" : "Mission Control — DC-001",
        isGuided
          ? "Live facility readiness summary powered by deterministic engineering checks (Advisory-Only)."
          : `${state.snapshot.project.name} · ${state.snapshot.project.site} / ${state.snapshot.project.facility} · Snapshot ${state.snapshot.generated_at.slice(0, 19).replace("T", " ")} UTC`,
        `<span class="pill pill-info">Persona: ${esc(state.persona)}</span><span class="pill ${pillClassForStatus(live.gate)}">${esc(gateLabel(live.gate))}</span>`
      )}

      ${quickStart}

      <!-- A. Executive KPI Summary (clickable cards) -->
      <section id="mc-kpis" class="kpi-grid" aria-label="Executive KPI Summary">
        <button class="kpi-card ${live.avgScore >= 80 ? "ok" : "danger"}" onclick="DCIQ.navigate('npi-assets')">
          <div class="kpi-label">NPI Readiness Score</div>
          <div class="kpi-value">${live.avgScore.toFixed(1)}<span style="font-size:13px; color:var(--text-muted);"> /100</span></div>
          <div class="kpi-meta">${live.anySimulated ? "Simulated (Not Approved)" : "Baseline engine score"} →</div>
        </button>
        <button class="kpi-card ${live.blocked === 0 ? "ok" : "danger"}" onclick="DCIQ.navigate('npi-assets')">
          <div class="kpi-label">Assets Blocked</div>
          <div class="kpi-value">${live.blocked} / 4</div>
          <div class="kpi-meta">Click to inspect asset gates →</div>
        </button>
        <button class="kpi-card ${live.conflicts === 0 ? "ok" : "warn"}" onclick="DCIQ.navigate('npi-requirements')">
          <div class="kpi-label">Config Conflicts</div>
          <div class="kpi-value">${live.conflicts}</div>
          <div class="kpi-meta">BOM / revision mismatches →</div>
        </button>
        <button class="kpi-card ${live.openCrit === 0 ? "ok" : "danger"}" onclick="DCIQ.navigate('cx-deficiencies')">
          <div class="kpi-label">Open Critical Items</div>
          <div class="kpi-value">${live.openCrit}</div>
          <div class="kpi-meta">${state.snapshot.open_items.length - state.snapshot.open_items.filter((i) => i.severity === "CRITICAL").length} Major also tracked below →</div>
        </button>
        <button class="kpi-card ${live.blocked === 0 ? "ok" : "danger"}" onclick="DCIQ.navigate('cx-handover')">
          <div class="kpi-label">Handover Gate</div>
          <div class="kpi-value" style="font-size:18px;">${live.blocked === 0 ? "ELIGIBLE" : "BLOCKED"}</div>
          <div class="kpi-meta">${state.snapshot.mechanical.equipment_blocked} mech item pending flush →</div>
        </button>
      </section>

      <!-- B. Engineering Lifecycle Readiness (G0–G6 + L1–L5 + 5-Stage Remediation Simulator) -->
      <section id="mc-gates" class="card">
        <div class="card-head">
          <div>
            <h2 class="card-title">${icon("git-branch")} Engineering Lifecycle Readiness (G0–G6 &amp; L1–L5)</h2>
            <div class="card-sub">
              ${isGuided ? "Project progresses left-to-right; any red gate stops launch." : "Fail-closed lifecycle gates computed from deterministic readiness, NPI, supplier CAPA, mechanical, and commissioning engines."}
              <span class="g-tip guided-only" tabindex="0" onclick="this.classList.toggle('open')" data-tip="G0–G6 are the 7 project gates from Requirements (G0) to Handover (G6).">G0–G6 ?</span>
            </div>
          </div>
          <div style="display:flex; gap:6px; flex-wrap:wrap;">
            <span class="pill ${live.anySimulated ? "pill-info" : "pill-warn"}">${live.anySimulated ? "Stage: 2. Simulated" : "Stage: 1. Proposed"}</span>
            <button class="btn-ghost btn-sm" onclick="DCIQ.setAllRemed(false)">Reset</button>
            <button class="btn btn-sm" onclick="DCIQ.setAllRemed(true)">Simulate All</button>
          </div>
        </div>

        <div class="gate-strip" style="margin-bottom:10px;">
          ${gates.map((g) => {
            const simPass =
              g.gate_id === "G0" ||
              (g.gate_id === "G1" && state.remed["RCK-001"]) ||
              (g.gate_id === "G2" && state.remed["RCK-001"]) ||
              (g.gate_id === "G3" && l3Ok) ||
              (g.gate_id === "G4" && state.remed["SWG-001"] && state.remed["CDU-001"] && state.remed["UPS-001"]) ||
              (g.gate_id === "G5" && state.remed["UPS-001"]) ||
              (g.gate_id === "G6" && live.blocked === 0);
            const ok = g.progressed || simPass;
            return `
              <div class="stage-tile ${ok ? "ok" : "danger"}" title="${esc(g.blocking_reasons.join(" | ") || "Gate clear")}">
                <div class="stage-code">${esc(g.gate_id)}</div>
                <div class="stage-name">${esc(g.gate_name)}</div>
                <div class="stage-meta">${ok ? (g.progressed ? "CLEAR" : "SIM-CLEAR") : "BLOCKED"} · ${esc(g.owner_role.split("_")[0])}</div>
              </div>
            `;
          }).join("")}
        </div>

        <div class="cx-strip" style="margin-bottom:12px;">
          ${[
            ["L1 FAT", "Factory Test", "ok", "UPS-001 Signed"],
            ["L2 Receipt", "Site Receiving", "ok", "4/4 Received"],
            ["L3 Pre-Func", "Pre-Functional", state.remed["UPS-001"] && state.remed["RCK-001"] ? "ok" : "danger", state.remed["UPS-001"] && state.remed["RCK-001"] ? "IR + BOM OK" : "IR / BOM Gap"],
            ["L4 FPT", "Functional Perf.", l4Ok ? "ok" : "danger", l4Ok ? "Passed" : "DEF-001 · SWG · CDU"],
            ["L5 IST", "Integrated Sys.", live.blocked === 0 ? "ok" : "warn", live.blocked === 0 ? "Ready" : "Awaiting L3/L4"],
          ].map(([c, n, cls, m]) => `
            <div class="stage-tile ${cls}">
              <div class="stage-code">${c}</div>
              <div class="stage-name">${n}</div>
              <div class="stage-meta">${m}</div>
            </div>
          `).join("")}
        </div>

        <div style="display:flex; flex-wrap:wrap; align-items:center; gap:6px; margin-bottom:10px; font-family:var(--font-mono); font-size:10px;">
          <span class="pill pill-info">1. Proposed</span><span>→</span>
          <span class="pill ${live.anySimulated ? "pill-info" : ""}">2. Simulated</span><span>→</span>
          <span class="pill">3. Implemented</span><span>→</span>
          <span class="pill">4. Verified</span><span>→</span>
          <span class="pill">5. Approved Closure</span>
          <span style="color:var(--text-dim); margin-left:6px;">(What-if simulation never equals approved closure)</span>
        </div>

        <div class="remed-grid">
          ${[
            ["UPS-001", "Close UPS-001 & DEF-001", "Upload IR + L4 BMS fix"],
            ["SWG-001", "Rebalance SWG-001 Feeder", "N+1 margin 11.2% → 18.5%"],
            ["CDU-001", "Tune CDU-001 Valve Curve", "Supply 34.8°C → 27.5°C"],
            ["RCK-001", "Freeze RCK-001 REV-1.2", "Clear SUP-003 hold & CAPA"],
          ].map(([id, title, sub]) => `
            <label class="remed-toggle ${state.remed[id] ? "on" : ""}">
              <input type="checkbox" ${state.remed[id] ? "checked" : ""} onchange="DCIQ.setRemed('${id}', this.checked)" />
              <span class="switch-ui"></span>
              <div>
                <div style="font-size:12px; font-weight:600;">${esc(title)}</div>
                <div style="font-size:10.5px; color:var(--text-muted); font-family:var(--font-mono);">${esc(sub)}</div>
              </div>
            </label>
          `).join("")}
        </div>
      </section>

      <!-- C. Interactive DC-001 Digital Twin SVG -->
      <section id="mc-twin" class="card">
        <div class="card-head">
          <div>
            <h2 class="card-title">${icon("network")} DC-001 Building-01 Digital Twin</h2>
            <div class="card-sub">Click any asset node to open its full 10-tab Asset Detail View.</div>
          </div>
          <div style="display:flex; gap:10px; font-family:var(--font-mono); font-size:10.5px; color:var(--text-muted);">
            <span><strong style="color:#2563EB;">━━</strong> Power</span>
            <span><strong style="color:#06B6D4;">━━</strong> Supply</span>
            <span><strong style="color:#F43F5E;">━━</strong> Return</span>
          </div>
        </div>
        <div class="twin-wrap">
          ${renderDigitalTwinSvg(live)}
        </div>
      </section>

      <!-- Charts Row -->
      <section class="grid-2">
        <div class="card">
          <div class="card-head"><h2 class="card-title">${icon("bar-chart-3")} Asset NPI Readiness</h2><span class="card-sub">Target ≥ 80.0</span></div>
          <div id="plot-mc-npi" style="height:265px;"></div>
        </div>
        <div class="card">
          <div class="card-head"><h2 class="card-title">${icon("shield-alert")} Engineering Risk Matrix</h2><span class="card-sub">Severity vs. Likelihood</span></div>
          <div id="plot-mc-risk" style="height:265px;"></div>
        </div>
      </section>

      <!-- D. Critical Engineering Attention + E. Recent Activity -->
      <section class="grid-2">
        <div class="card">
          <div class="card-head">
            <h2 class="card-title">${icon("alert-octagon")} Critical Engineering Attention</h2>
            <span class="pill pill-danger">${(() => {
              const c = attentionRows.filter((i) => i.severity === "CRITICAL").length;
              const m = attentionRows.length - c;
              return `${c} Critical${m ? ` + ${m} Major` : ""} (${attentionRows.length} Total)`;
            })()}</span>
          </div>
          <div class="table-toolbar">
            <input type="text" placeholder="Filter blockers…" style="max-width:200px; height:29px;" value="${esc(state.tableFilters.attention)}" oninput="DCIQ.setFilter('attention', this.value)" />
            <select style="max-width:130px; height:29px;" onchange="DCIQ.setFilter('attentionSev', this.value)">
              <option value="ALL" ${state.tableFilters.attentionSev === "ALL" ? "selected" : ""}>All Severities</option>
              <option value="CRITICAL" ${state.tableFilters.attentionSev === "CRITICAL" ? "selected" : ""}>CRITICAL</option>
              <option value="MAJOR" ${state.tableFilters.attentionSev === "MAJOR" ? "selected" : ""}>MAJOR</option>
            </select>
          </div>
          <div class="table-wrap" style="max-height:310px;">
            <table>
              <thead>
                <tr>
                  <th class="sortable" onclick="DCIQ.sortAttention('item_id')">ID</th>
                  <th class="sortable" onclick="DCIQ.sortAttention('asset_id')">Asset</th>
                  <th class="sortable" onclick="DCIQ.sortAttention('severity')">Severity</th>
                  <th>Description</th>
                </tr>
              </thead>
              <tbody>
                ${attentionRows.length ? attentionRows.map((i) => `
                  <tr>
                    <td class="mono"><code class="mono nowrap-id">${esc(i.item_id)}</code></td>
                    <td class="mono"><button class="btn-ghost btn-sm nowrap-id" onclick="DCIQ.openAssetDetail('${esc(i.asset_id)}')">${esc(i.asset_id)}</button></td>
                    <td><span class="pill ${state.remed[i.asset_id] ? "pill-ok" : pillClassForStatus(i.severity)}">${state.remed[i.asset_id] ? "SIM-CLEAR" : esc(i.severity)}</span></td>
                    <td>${esc(i.description)}</td>
                  </tr>
                `).join("") : `<tr><td colspan="4" class="empty-state">No items match the current filter.</td></tr>`}
              </tbody>
            </table>
          </div>
        </div>

        <div class="card">
          <div class="card-head">
            <h2 class="card-title">${icon("activity")} Recent Engineering Activity</h2>
            <button class="btn-ghost btn-sm" onclick="DCIQ.navigate('gov-audit')">Full Audit Trail →</button>
          </div>
          <div class="kv-row"><span><strong>Snapshot Exported</strong> <span class="mono" style="color:var(--text-muted);">DC-001</span></span><span class="mono" style="font-size:10.5px; color:var(--text-dim);">${esc(state.snapshot.generated_at.slice(11, 19))} UTC</span></div>
          <div class="kv-row"><span><strong>Mechanical Flush Pending</strong> <span class="mono">MECH-PIP-001</span></span><span class="pill pill-warn">PENDING</span></div>
          <div class="kv-row"><span><strong>Overdue CAPA Flagged</strong> <span class="mono">SUP-003</span></span><span class="pill pill-danger">CRITICAL</span></div>
          <div class="kv-row"><span><strong>Evidence Registered</strong> <span class="mono">EVD-RCK-001B (REV-1.2)</span></span><span class="pill pill-info">SHA-256</span></div>
          ${state.auditLog.slice(0, 4).map((e) => `
            <div class="kv-row"><span><strong>${esc(e.decision)}</strong> on <code class="mono">${esc(e.asset)}</code> by ${esc(e.role)}</span><span class="pill ${pillClassForStatus(e.outcome)}">${esc(e.outcome)}</span></div>
          `).join("")}
        </div>
      </section>
    `;
  }

  function renderDigitalTwinSvg(live) {
    const nodeBg = cssVar("--twin-node-bg") || "#111A2E";
    const textMain = cssVar("--text-primary") || "#F1F5F9";
    const textMuted = cssVar("--text-muted") || "#94A3B8";
    const byId = Object.fromEntries(live.states.map((s) => [s.asset_id, s]));
    const colorOf = (id) => (byId[id].gate === "ELIGIBLE_FOR_HUMAN_APPROVAL" ? "#10B981" : "#EF4444");
    const subOf = (id) => (state.mode === "guided" ? FRIENDLY_NAMES[id] : {
      "SWG-001": "MV Main Switchgear",
      "UPS-001": "2.5 MW Modular UPS",
      "CDU-001": "1.2 MW D2C Liquid CDU",
      "RCK-001": "120 kW AI Compute Rack",
    }[id]);
    const metricOf = (id) => ({
      "SWG-001": state.remed["SWG-001"] ? "N+1: 18.5% (PASS)" : "N+1: 11.2% (<15%)",
      "UPS-001": state.remed["UPS-001"] ? "IR Signed · DEF Closed" : "DEF-001 · Missing IR",
      "CDU-001": state.remed["CDU-001"] ? "Supply: 27.5°C (W32)" : "Supply: 34.8°C (>32°C)",
      "RCK-001": state.remed["RCK-001"] ? "REV-1.2 · SUP-003 OK" : "BOM Conflict · Hold",
    }[id]);

    return `
      <svg viewBox="0 0 820 350" width="100%" style="display:block; max-height:375px;" role="img" aria-label="DC-001 Building-01 Digital Twin Schematic">
        <defs>
          <marker id="mp" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="#2563EB"/></marker>
          <marker id="ms" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="#06B6D4"/></marker>
          <marker id="mr" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="#F43F5E"/></marker>
        </defs>

        <rect x="16" y="16" width="538" height="162" rx="10" fill="none" stroke="rgba(148,163,184,0.22)" stroke-dasharray="4 4"/>
        <text x="30" y="34" fill="${textMuted}" font-family="JetBrains Mono" font-size="9.5" font-weight="600">ELECTRICAL TRAIN A · 13.8 kV → 480 V</text>

        <rect x="16" y="196" width="538" height="134" rx="10" fill="none" stroke="rgba(6,182,212,0.22)" stroke-dasharray="4 4"/>
        <text x="30" y="214" fill="${textMuted}" font-family="JetBrains Mono" font-size="9.5" font-weight="600">LIQUID COOLING LOOP (DIRECT-TO-CHIP)</text>

        <rect x="572" y="16" width="232" height="314" rx="10" fill="none" stroke="rgba(16,185,129,0.22)" stroke-dasharray="4 4"/>
        <text x="586" y="34" fill="${textMuted}" font-family="JetBrains Mono" font-size="9.5" font-weight="600">HIGH-DENSITY AI HALL</text>

        <!-- Flow Lines -->
        <path d="M118 102 L176 102" stroke="#2563EB" stroke-width="2.2" fill="none" class="flow-dash" marker-end="url(#mp)"/>
        <path d="M336 102 L384 102" stroke="#2563EB" stroke-width="2.2" fill="none" class="flow-dash" marker-end="url(#mp)"/>
        <path d="M540 102 L592 102 L592 142 L606 142" stroke="#2563EB" stroke-width="2.2" fill="none" class="flow-dash" marker-end="url(#mp)"/>
        <path d="M144 268 L296 268" stroke="#06B6D4" stroke-width="2" fill="none" class="flow-dash" marker-end="url(#ms)"/>
        <path d="M466 258 L592 258 L592 206 L606 206" stroke="#06B6D4" stroke-width="2.4" fill="none" class="flow-dash" marker-end="url(#ms)"/>
        <path d="M606 226 L576 226 L576 286 L466 286" stroke="#F43F5E" stroke-width="2" fill="none" class="flow-dash" marker-end="url(#mr)"/>

        <!-- Grid & CHW Plant -->
        <rect x="30" y="72" width="88" height="60" rx="8" fill="${nodeBg}" stroke="#2563EB" stroke-width="1.5"/>
        <text x="74" y="96" text-anchor="middle" fill="${textMain}" font-family="JetBrains Mono" font-size="11" font-weight="700">GRID</text>
        <text x="74" y="112" text-anchor="middle" fill="${textMuted}" font-family="JetBrains Mono" font-size="9">13.8 kV</text>
        <text x="74" y="124" text-anchor="middle" fill="#10B981" font-family="JetBrains Mono" font-size="8.5">ONLINE</text>

        <rect x="30" y="238" width="114" height="60" rx="8" fill="${nodeBg}" stroke="#06B6D4" stroke-width="1.5"/>
        <text x="87" y="262" text-anchor="middle" fill="${textMain}" font-family="JetBrains Mono" font-size="10.5" font-weight="700">CHW PLANT</text>
        <text x="87" y="278" text-anchor="middle" fill="${textMuted}" font-family="JetBrains Mono" font-size="9">Primary Loop</text>
        <text x="87" y="290" text-anchor="middle" fill="#10B981" font-family="JetBrains Mono" font-size="8.5">ONLINE</text>

        <!-- Clickable Asset Nodes -->
        ${[
          ["SWG-001", 178, 60, 158, 84, "L4_FPT"],
          ["UPS-001", 386, 60, 154, 84, "L4_FPT"],
          ["CDU-001", 298, 226, 168, 84, "L4_FPT"],
          ["RCK-001", 608, 114, 180, 148, "L3_PRE_FUNC"],
        ].map(([id, x, y, w, h, cx]) => {
          const c = colorOf(id);
          const sc = byId[id].score.toFixed(1);
          return `
            <g class="twin-node" onclick="DCIQ.openAssetDetail('${id}')" tabindex="0" role="button" aria-label="Open ${id} detail view">
              <rect class="node-box" x="${x}" y="${y}" width="${w}" height="${h}" rx="9" fill="${nodeBg}" stroke="${c}" stroke-width="1.8"/>
              <text x="${x + 12}" y="${y + 22}" fill="${textMain}" font-family="JetBrains Mono" font-size="12" font-weight="700">${id}</text>
              <circle cx="${x + w - 14}" cy="${y + 18}" r="4.5" fill="${c}"/>
              <text x="${x + 12}" y="${y + 39}" fill="${textMuted}" font-family="Inter" font-size="10">${esc(subOf(id))}</text>
              <text x="${x + 12}" y="${y + (id === "RCK-001" ? 96 : 58)}" fill="${c}" font-family="JetBrains Mono" font-size="9.5" font-weight="600">${esc(metricOf(id))}</text>
              <text x="${x + 12}" y="${y + (id === "RCK-001" ? 116 : 74)}" fill="${textMuted}" font-family="JetBrains Mono" font-size="8.8">NPI: ${sc}/100 · ${cx}</text>
            </g>
          `;
        }).join("")}

        <text x="804" y="344" text-anchor="end" fill="${textMuted}" font-family="JetBrains Mono" font-size="9" opacity="0.7">© Nikhil Bhoite · DataCenter IQ — Synthetic DC-001</text>
      </svg>
    `;
  }

  /* ---------------- Dedicated 10-Tab Asset Detail View ---------------- */
  function renderAssetDetail() {
    const id = state.detailAssetId;
    const isMech = id.startsWith("MECH-");
    const mechRec = isMech ? state.snapshot.mechanical.equipment.find((m) => m.equipment_id === id) : null;
    const asset = isMech
      ? state.snapshot.project.assets.find((a) => a.asset_id === mechRec.asset_id)
      : state.snapshot.project.assets.find((a) => a.asset_id === id);
    const live = getAssetLive(asset.asset_id);
    const report = state.snapshot.readiness.asset_reports.find((r) => r.asset_id === asset.asset_id);
    const reqs = state.snapshot.project.requirements.filter((r) => r.asset_id === asset.asset_id);
    const evds = state.snapshot.project.evidence.filter((e) => e.asset_id === asset.asset_id);
    const risks = state.snapshot.project.risks.filter((r) => r.asset_id === asset.asset_id);
    const sup = state.snapshot.suppliers_evidence.suppliers.find((s) => s.supplier_id === asset.supplier_id);
    const mechs = state.snapshot.mechanical.equipment.filter((m) => m.asset_id === asset.asset_id);
    const approvals = state.auditLog.filter((a) => a.asset === asset.asset_id);

    const tabsHtml = ASSET_DETAIL_TABS.map((t) => `
      <button class="subtab ${state.detailTab === t ? "active" : ""}" onclick="DCIQ.setDetailTab('${t}')">${esc(t)}</button>
    `).join("");

    let body = "";
    switch (state.detailTab) {
      case "Overview":
        body = `
          <div class="grid-2">
            <div class="calc-group">
              <h4>Asset Summary</h4>
              <div class="kv-row"><span>ID</span><code class="mono">${esc(id)}</code></div>
              <div class="kv-row"><span>Friendly Name</span><span>${esc(FRIENDLY_NAMES[asset.asset_id] || asset.name)}</span></div>
              <div class="kv-row"><span>Domain / System</span><span class="mono">${esc(asset.domain)} / ${esc(asset.system)}</span></div>
              <div class="kv-row"><span>Target Cx Level</span><span class="mono">${esc(asset.target_cx_level)}</span></div>
              <div class="kv-row"><span>Live NPI Score</span><strong class="mono">${live.score.toFixed(1)} / 100</strong></div>
            </div>
            <div class="calc-group">
              <h4>Active Findings (${live.fixed ? 0 : report.findings.length})</h4>
              ${live.fixed
                ? `<div class="verdict ok">Simulated remediation cleared active blockers for ${esc(asset.asset_id)}.</div>`
                : report.findings.map((f) => `<div class="kv-row"><span><code class="mono">${esc(f.finding_code)}</code><br><span style="color:var(--text-muted);">${esc(f.summary)}</span></span><span class="pill pill-danger">${esc(f.severity)}</span></div>`).join("")}
            </div>
          </div>`;
        break;
      case "Technical Specs":
        body = `<div class="calc-group"><h4>Specification Baseline</h4>
          <div class="kv-row"><span>Subsystem</span><span>${esc(asset.subsystem)}</span></div>
          <div class="kv-row"><span>Site / Facility</span><span>${esc(asset.site)} / ${esc(asset.facility)}</span></div>
          ${mechRec ? `<div class="kv-row"><span>Equipment Type</span><span class="mono">${esc(mechRec.equipment_type)}</span></div><div class="kv-row"><span>Vibration RMS</span><span class="mono">${mechRec.vibration_rms_mm_s ?? "N/A"} / ${mechRec.vibration_limit_mm_s} mm/s</span></div>` : ""}
          ${reqs.map((r) => `<div class="kv-row"><span>${esc(r.requirement_id)} Limits</span><span class="mono">${esc(JSON.stringify(r.acceptance_limits) === "{}" ? "Documentary verification" : JSON.stringify(r.acceptance_limits))}</span></div>`).join("")}
        </div>`;
        break;
      case "Requirements":
        body = `<div class="table-wrap"><table><thead><tr><th>ID</th><th>Title</th><th>Cx Level</th><th>Rev</th><th>Status</th></tr></thead><tbody>
          ${report.requirements.map((r) => {
            const full = reqs.find((x) => x.requirement_id === r.requirement_id) || {};
            return `<tr><td class="mono">${esc(r.requirement_id)}</td><td>${esc(r.title)}</td><td class="mono">${esc(full.cx_level || "")}</td><td><span class="pill pill-info">${esc(full.required_spec_revision || "")}</span></td><td><span class="pill ${pillClassForStatus(live.fixed ? "VERIFIED" : r.verification_status)}">${live.fixed ? "SIM-VERIFIED" : esc(r.verification_status)}</span></td></tr>`;
          }).join("")}
        </tbody></table></div>`;
        break;
      case "Supplier Docs":
        body = sup ? `<div class="calc-group"><h4>${esc(sup.supplier_id)} — ${esc(sup.name)}</h4>
          <div class="kv-row"><span>Qualification</span><span class="pill ${pillClassForStatus(sup.qualification_status)}">${esc(sup.qualification_status)}</span></div>
          <div class="kv-row"><span>Quality Score</span><span class="mono">${sup.quality_score.toFixed(1)}</span></div>
          <div class="kv-row"><span>Open / Overdue CAPA</span><span class="mono">${sup.capa_open_count} / ${sup.capa_overdue_count}</span></div>
          <div class="kv-row"><span>On-Time Delivery</span><span class="mono">${sup.on_time_delivery_pct}%</span></div>
          <div class="kv-row"><span>Qualified Equipment</span><span class="mono">${esc(sup.qualified_equipment_types.join(", "))}</span></div>
        </div>` : `<div class="empty-state">No supplier linked.</div>`;
        break;
      case "Installation":
        body = mechs.length ? `<div class="table-wrap"><table><thead><tr><th>Equipment</th><th>Type</th><th>Inspection</th><th>Pressure Test</th><th>Flushing</th><th>Vibration</th></tr></thead><tbody>
          ${mechs.map((m) => `<tr><td class="mono">${esc(m.equipment_id)}</td><td class="mono">${esc(m.equipment_type)}</td><td><span class="pill ${pillClassForStatus(m.installation_inspection_status)}">${esc(m.installation_inspection_status)}</span></td><td><span class="pill ${pillClassForStatus(m.pressure_test_status)}">${esc(m.pressure_test_status)}</span></td><td><span class="pill ${pillClassForStatus(m.flushing_cleaning_status)}">${esc(m.flushing_cleaning_status)}</span></td><td><span class="pill ${pillClassForStatus(m.vibration_status)}">${esc(m.vibration_status)}</span></td></tr>`).join("")}
        </tbody></table></div>` : `<div class="empty-state">No mechanical installation sub-records for ${esc(asset.asset_id)}.</div>`;
        break;
      case "Validation":
        body = `<div class="calc-group"><h4>Deterministic Verification Breakdown</h4>
          ${Object.entries(report.verification_breakdown).map(([k, v]) => `<div class="kv-row"><span class="mono">${esc(k)}</span><strong class="mono">${v}</strong></div>`).join("")}
          <div style="margin-top:10px; display:flex; gap:8px;">
            <button class="btn-ghost btn-sm" onclick="DCIQ.navigate('inf-electrical')">Open Electrical Calc</button>
            <button class="btn-ghost btn-sm" onclick="DCIQ.navigate('inf-thermal')">Open Thermal Calc</button>
          </div>
        </div>`;
        break;
      case "Commissioning":
        const cxAsset = state.snapshot.commissioning.assets.find((a) => a.asset_id === asset.asset_id);
        body = cxAsset ? `<div class="calc-group"><h4>Commissioning Readiness (${esc(cxAsset.target_cx_level)})</h4>
          <div class="kv-row"><span>Open Deficiencies</span><span class="mono">${cxAsset.open_deficiencies} (${cxAsset.open_critical_deficiencies} critical)</span></div>
          <div class="kv-row"><span>Handover Eligible</span><span class="pill ${cxAsset.handover_eligible || live.fixed ? "pill-ok" : "pill-danger"}">${cxAsset.handover_eligible || live.fixed ? "YES" : "NO"}</span></div>
          ${cxAsset.blocking_items.map((b) => `<div class="kv-row" style="color:var(--status-danger-text);">${esc(b)}</div>`).join("")}
        </div>` : "";
        break;
      case "Open Risks":
        body = risks.length ? `<div class="table-wrap"><table><thead><tr><th>Risk ID</th><th>Title</th><th>Severity × Likelihood</th><th>Exposure</th><th>Owner</th></tr></thead><tbody>
          ${risks.map((r) => `<tr><td class="mono">${esc(r.risk_id)}</td><td>${esc(r.title)}</td><td class="mono">${r.severity_score} × ${r.likelihood_score}</td><td><span class="pill pill-danger">${r.exposure_score}</span></td><td class="mono">${esc(r.owner_role)}</td></tr>`).join("")}
        </tbody></table></div>` : `<div class="empty-state">No open risks recorded for ${esc(asset.asset_id)}.</div>`;
        break;
      case "Evidence (SHA-256)":
        body = evds.length ? `<div class="table-wrap"><table><thead><tr><th>ID</th><th>Title</th><th>Rev</th><th>Complete</th><th>SHA-256 Digest</th></tr></thead><tbody>
          ${evds.map((e) => `<tr><td class="mono">${esc(e.evidence_id)}</td><td>${esc(e.title)}</td><td><span class="pill pill-info">${esc(e.spec_revision)}</span></td><td><span class="pill ${e.is_complete ? "pill-ok" : "pill-warn"}">${e.is_complete ? "YES" : "DRAFT"}</span></td><td><span class="hash-chip" title="${esc(e.sha256)}">${esc(e.sha256.slice(0, 20))}…</span></td></tr>`).join("")}
        </tbody></table></div>` : `<div class="empty-state">No SHA-256 evidence artifacts registered yet.</div>`;
        break;
      case "Approval History":
        body = approvals.length ? `<div class="table-wrap"><table><thead><tr><th>UTC</th><th>Role</th><th>Decision</th><th>Outcome</th><th>Reason</th></tr></thead><tbody>
          ${approvals.map((a) => `<tr><td class="mono">${esc(a.time)}</td><td class="mono">${esc(a.role)}</td><td class="mono">${esc(a.decision)}</td><td><span class="pill ${pillClassForStatus(a.outcome)}">${esc(a.outcome)}</span></td><td>${esc(a.reason)}</td></tr>`).join("")}
        </tbody></table></div>` : `<div class="empty-state">No approval attempts recorded for ${esc(asset.asset_id)} yet. <button class="btn-ghost btn-sm" onclick="DCIQ.navigate('gov-approvals')">Go to Approvals →</button></div>`;
        break;
    }

    return `
      ${pageHead(
        `Asset Detail / ${id}`,
        `${id} — ${mechRec ? mechRec.description : asset.name}`,
        `Consistent 10-tab engineering dossier backed by real DC-001 data.`,
        `<button class="btn-ghost" onclick="DCIQ.navigate('mission-control')">← Back to Mission Control</button><span class="pill ${pillClassForStatus(live.gate)}">${esc(gateLabel(live.gate))}</span>`
      )}
      <div class="card">
        <div class="subtabs" role="tablist">${tabsHtml}</div>
        ${body}
      </div>
    `;
  }

  /* ---------------- Stage 5: Electrical, Mechanical, Thermal ---------------- */
  function computeElectrical() {
    const e = state.el;
    const n1Kw = (e.mod - 1) * 500;
    const headroomPct = ((n1Kw - e.load) / n1Kw) * 100;
    const lineCurrentA = (e.load * 1000) / (Math.sqrt(3) * 480 * 0.95);
    const faultMarginPct = ((e.aic - e.fault) / e.aic) * 100;
    const derateFactor = Math.max(0, 1 - Math.max(0, e.amb - 40) * 0.01);
    const deratedAmps = 2000 * derateFactor;
    const checks = [
      { lbl: "N+1 Headroom", val: `${headroomPct.toFixed(1)}%`, lim: "≥ 15.0%", ok: headroomPct >= 15 },
      { lbl: "Voltage THD", val: `${e.vthd.toFixed(1)}%`, lim: "≤ 3.0% (synthetic)", ok: e.vthd <= 3.0 },
      { lbl: "Current TDD", val: `${e.itdd.toFixed(1)}%`, lim: "≤ 5.0% (synthetic)", ok: e.itdd <= 5.0 },
      { lbl: "AIC Fault Margin", val: `${faultMarginPct.toFixed(1)}%`, lim: "≥ 15.0% reserve", ok: faultMarginPct >= 15 },
      { lbl: "Busbar Ampacity", val: `${lineCurrentA.toFixed(0)} A`, lim: `≤ ${deratedAmps.toFixed(0)} A`, ok: lineCurrentA <= deratedAmps },
    ];
    return { n1Kw, headroomPct, lineCurrentA, faultMarginPct, derateFactor, deratedAmps, checks, allOk: checks.every((c) => c.ok) };
  }

  function renderElectrical() {
    const r = computeElectrical();
    const e = state.el;
    return `
      ${pageHead("Infrastructure / Electrical Engineering", "Electrical Validation & Safe Envelope", "Preserves exact v1.1/v1.2 deterministic formulas — grouped inputs, assumptions, margins, and IEEE 519 envelope.", `<span class="pill ${r.allOk ? "pill-ok" : "pill-danger"}">${r.allOk ? "VERIFIED" : "FAILED"}</span>`)}
      <div class="verdict ${r.allOk ? "ok" : "danger"} guided-only">${r.allOk ? "PASS — Plenty of backup power if one unit fails, and harmonic distortion stays clean." : "FAIL — One or more electrical safety margins are outside the project limit (inspect red tiles)."}</div>
      <div style="display:flex; gap:8px; flex-wrap:wrap;" class="guided-only">
        <button class="btn-ghost btn-sm" onclick="DCIQ.elPreset('healthy')">Healthy Normal Operation</button>
        <button class="btn-ghost btn-sm" onclick="DCIQ.elPreset('overload')">Power Overload Failure</button>
        <button class="btn-ghost btn-sm" onclick="DCIQ.elPreset('edge')">Edge of Safety Limit</button>
      </div>
      <div class="grid-2" style="align-items:start;">
        <div>
          <div class="calc-group">
            <h4>Input Parameters — Capacity &amp; Redundancy</h4>
            <div class="slider-row"><div class="slider-head"><span>Modules (N+1, 500 kW)</span><span>${e.mod}</span></div><input type="range" min="2" max="8" step="1" value="${e.mod}" oninput="DCIQ.setEl('mod', this.value)" /></div>
            <div class="slider-row"><div class="slider-head"><span>Peak IT Load (kW)</span><span>${e.load} kW</span></div><input type="range" min="500" max="2800" step="10" value="${e.load}" oninput="DCIQ.setEl('load', this.value)" /></div>
          </div>
          <div class="calc-group">
            <h4>Input Parameters — Power Quality &amp; Fault Duty</h4>
            <div class="slider-row"><div class="slider-head"><span>Voltage THD (%)</span><span>${e.vthd.toFixed(1)}%</span></div><input type="range" min="0" max="7.5" step="0.1" value="${e.vthd}" oninput="DCIQ.setEl('vthd', this.value)" /></div>
            <div class="slider-row"><div class="slider-head"><span>Current TDD (%)</span><span>${e.itdd.toFixed(1)}%</span></div><input type="range" min="0" max="11" step="0.1" value="${e.itdd}" oninput="DCIQ.setEl('itdd', this.value)" /></div>
            <div class="slider-row"><div class="slider-head"><span>Available Fault Current (kA)</span><span>${e.fault} kA</span></div><input type="range" min="20" max="130" step="1" value="${e.fault}" oninput="DCIQ.setEl('fault', this.value)" /></div>
            <div class="slider-row"><div class="slider-head"><span>Switchgear AIC Rating (kA)</span><span>${e.aic} kA</span></div><input type="range" min="50" max="150" step="5" value="${e.aic}" oninput="DCIQ.setEl('aic', this.value)" /></div>
            <div class="slider-row"><div class="slider-head"><span>Ambient Temp (°C) · 2000 A Busbar</span><span>${e.amb} °C</span></div><input type="range" min="20" max="70" step="1" value="${e.amb}" oninput="DCIQ.setEl('amb', this.value)" /></div>
          </div>
        </div>
        <div style="display:flex; flex-direction:column; gap:12px;">
          <div class="card"><div id="plot-el" style="height:300px;"></div></div>
          <div class="metric-tiles">
            ${r.checks.map((c) => `<div class="metric-tile ${c.ok ? "ok" : "danger"}"><div class="ml">${c.lbl}</div><div class="mv">${c.val}</div><div class="ms">${c.lim} · ${c.ok ? "PASS" : "FAIL"}</div></div>`).join("")}
          </div>
          <div class="calc-group">
            <h4>Assumptions, Evidence &amp; Outstanding Concerns</h4>
            <div class="kv-row"><span>Power Factor / Line Voltage</span><span class="mono">0.95 / 480 V 3-ph</span></div>
            <div class="kv-row"><span>Referenced Evidence</span><span class="mono">EVD-SWG-001 (11.2% N+1) · EVD-UPS-001 (1.8% V_THD)</span></div>
            <div class="kv-row"><span>Note</span><span>Use <code>POST /api/v1/calculations/electrical/validated</code> for class-band IEEE 519 &amp; study flags.</span></div>
          </div>
        </div>
      </div>
    `;
  }

  function computeThermal() {
    const t = state.th;
    const maxTemp = ASHRAE_LIMITS[t.ashrae];
    const cduRated = 1250;
    const flowLpm = ((t.load / (4.18 * t.dt)) / 0.997) * 60;
    const capMarginPct = ((cduRated - t.load) / cduRated) * 100;
    const pumpMarginPct = ((200 - t.dp) / 200) * 100;
    const decayKpa = 400 - t.pfin;
    const decayRate = decayKpa / (t.hold / 60);
    const okTemp = t.sup <= maxTemp;
    const okCap = capMarginPct >= 15;
    const okPump = pumpMarginPct >= 15;
    const okLeak = decayKpa >= 0 && decayKpa <= 2.0 && decayRate <= 1.0;
    const checks = [
      { lbl: `${t.ashrae} Supply`, val: `${t.sup.toFixed(1)}°C`, lim: `≤ ${maxTemp}°C`, ok: okTemp },
      { lbl: "CDU Margin", val: `${capMarginPct.toFixed(1)}%`, lim: `${flowLpm.toFixed(0)} LPM`, ok: okCap },
      { lbl: "Pump Head", val: `${pumpMarginPct.toFixed(1)}%`, lim: `${(200 - t.dp).toFixed(0)} kPa`, ok: okPump },
      { lbl: "Leak Decay", val: `${decayKpa.toFixed(1)} kPa`, lim: `${decayRate.toFixed(2)} kPa/hr`, ok: okLeak },
    ];
    return { maxTemp, maxSafeLoad: cduRated * 0.85, flowLpm, capMarginPct, pumpMarginPct, decayKpa, decayRate, okTemp, okCap, checks, allOk: checks.every((c) => c.ok) };
  }

  function renderThermal() {
    const r = computeThermal();
    const t = state.th;
    return `
      ${pageHead("Infrastructure / Thermal Engineering", "Thermal & Liquid-Cooling Validation", "ASHRAE W17–W45 envelopes, energy balance, CDU hydraulic ΔP margin, and hydrostatic/pneumatic leak decay.", `<span class="pill ${r.allOk ? "pill-ok" : "pill-danger"}">${r.allOk ? "VERIFIED" : "FAILED"}</span>`)}
      <div class="verdict ${r.allOk ? "ok" : "danger"} guided-only">${r.allOk ? `PASS — Cooling water stays safely within ${t.ashrae} with healthy pump margin.` : `FAIL — Thermal or hydraulic limit exceeded (supply ${t.sup.toFixed(1)}°C vs ${r.maxTemp}°C max).`}</div>
      <div style="display:flex; gap:8px; flex-wrap:wrap;" class="guided-only">
        <button class="btn-ghost btn-sm" onclick="DCIQ.thPreset('healthy')">Healthy Normal Operation</button>
        <button class="btn-ghost btn-sm" onclick="DCIQ.thPreset('overload')">Cooling Overload Failure</button>
        <button class="btn-ghost btn-sm" onclick="DCIQ.thPreset('edge')">Edge of Safety Limit</button>
      </div>
      <div class="grid-2" style="align-items:start;">
        <div>
          <div class="calc-group">
            <h4>Classification &amp; Load Envelope</h4>
            <div class="form-grid" style="margin-bottom:8px;">
              <label class="field">ASHRAE Class
                <select onchange="DCIQ.setTh('ashrae', this.value)">
                  ${["W17", "W27", "W32", "W45"].map((c) => `<option value="${c}" ${t.ashrae === c ? "selected" : ""}>${c} (≤ ${ASHRAE_LIMITS[c]}°C)</option>`).join("")}
                </select>
              </label>
              <label class="field">Leak Medium
                <select onchange="DCIQ.setTh('medium', this.value)">
                  <option value="HYDROSTATIC" ${t.medium === "HYDROSTATIC" ? "selected" : ""}>Hydrostatic</option>
                  <option value="PNEUMATIC" ${t.medium === "PNEUMATIC" ? "selected" : ""}>Pneumatic</option>
                </select>
              </label>
            </div>
            <div class="slider-row"><div class="slider-head"><span>Rack Heat Load (kW) · CDU 1250 kW</span><span>${t.load} kW</span></div><input type="range" min="200" max="1500" step="10" value="${t.load}" oninput="DCIQ.setTh('load', this.value)" /></div>
            <div class="slider-row"><div class="slider-head"><span>Supply Temp (°C)</span><span>${t.sup.toFixed(1)} °C</span></div><input type="range" min="10" max="50" step="0.2" value="${t.sup}" oninput="DCIQ.setTh('sup', this.value)" /></div>
            <div class="slider-row"><div class="slider-head"><span>Coolant ΔT (°C)</span><span>${t.dt.toFixed(1)} °C</span></div><input type="range" min="4" max="20" step="0.5" value="${t.dt}" oninput="DCIQ.setTh('dt', this.value)" /></div>
          </div>
          <div class="calc-group">
            <h4>Hydraulics &amp; Leak-Test Parameters</h4>
            <div class="slider-row"><div class="slider-head"><span>Secondary ΔP (kPa) vs 200 kPa Pump</span><span>${t.dp} kPa</span></div><input type="range" min="40" max="240" step="2" value="${t.dp}" oninput="DCIQ.setTh('dp', this.value)" /></div>
            <div class="slider-row"><div class="slider-head"><span>Final Pressure (kPa) · Start 400 kPa</span><span>${t.pfin.toFixed(1)} kPa</span></div><input type="range" min="394" max="402" step="0.1" value="${t.pfin}" oninput="DCIQ.setTh('pfin', this.value)" /></div>
            <div class="slider-row"><div class="slider-head"><span>Hold Duration (min)</span><span>${t.hold} min</span></div><input type="range" min="30" max="240" step="15" value="${t.hold}" oninput="DCIQ.setTh('hold', this.value)" /></div>
          </div>
        </div>
        <div style="display:flex; flex-direction:column; gap:12px;">
          <div class="card"><div id="plot-th" style="height:300px;"></div></div>
          <div class="metric-tiles">
            ${r.checks.map((c) => `<div class="metric-tile ${c.ok ? "ok" : "danger"}"><div class="ml">${c.lbl}</div><div class="mv">${c.val}</div><div class="ms">${c.lim} · ${c.ok ? "PASS" : "FAIL"}</div></div>`).join("")}
          </div>
          <div class="calc-group">
            <h4>Assumptions, Evidence &amp; Outstanding Concerns</h4>
            <div class="kv-row"><span>Fluid Model</span><span class="mono">Cp=4.18 kJ/kg·K, ρ=0.997 kg/L (Water)</span></div>
            <div class="kv-row"><span>Referenced Evidence</span><span class="mono">EVD-CDU-001 (34.8°C &gt; 32.0°C W32 limit)</span></div>
            <div class="kv-row"><span>API Hardened Endpoint</span><span><code>POST /api/v1/calculations/thermal/validated</code></span></div>
          </div>
        </div>
      </div>
    `;
  }

  function renderMechanical() {
    const mech = state.snapshot.mechanical;
    return `
      ${pageHead("Infrastructure / Mechanical Engineering", "Mechanical Systems Registry (DC-001)", "Pumps, piping, valves, heat exchangers, pressure tests, flushing/cleaning, vibration RMS, and SHA-256 evidence.", `<span class="pill ${pillClassForStatus(mech.overall_gate_status)}">${esc(mech.overall_gate_status)}</span>`)}
      <div class="grid-3">
        <div class="kpi-card"><div class="kpi-label">Registered Equipment</div><div class="kpi-value">${mech.equipment_count}</div></div>
        <div class="kpi-card ${mech.equipment_blocked ? "danger" : "ok"}"><div class="kpi-label">Blocked Items</div><div class="kpi-value">${mech.equipment_blocked}</div></div>
        <div class="kpi-card"><div class="kpi-label">Vibration Limit</div><div class="kpi-value">2.8 <span style="font-size:12px;">mm/s</span></div><div class="kpi-meta">Synthetic ISO-style RMS limit</div></div>
      </div>
      <div class="card">
        <div class="table-wrap"><table>
          <thead><tr><th>ID</th><th>Asset</th><th>Type</th><th>Description</th><th>Inspection</th><th>Pressure Test</th><th>Flushing</th><th>Vibration RMS</th><th>Gate</th></tr></thead>
          <tbody>
            ${mech.equipment.map((m) => `
              <tr>
                <td><button class="btn-ghost btn-sm" onclick="DCIQ.openAssetDetail('${esc(m.equipment_id)}')">${esc(m.equipment_id)}</button></td>
                <td class="mono">${esc(m.asset_id)}</td>
                <td class="mono">${esc(m.equipment_type)}</td>
                <td>${esc(m.description)}</td>
                <td><span class="pill ${pillClassForStatus(m.installation_inspection_status)}">${esc(m.installation_inspection_status)}</span></td>
                <td><span class="pill ${pillClassForStatus(m.pressure_test_status)}">${esc(m.pressure_test_status)}</span></td>
                <td><span class="pill ${pillClassForStatus(m.flushing_cleaning_status)}">${esc(m.flushing_cleaning_status)}</span></td>
                <td class="mono">${m.vibration_rms_mm_s !== null ? `${m.vibration_rms_mm_s} mm/s` : "N/A"}</td>
                <td><span class="pill ${pillClassForStatus(m.gate_status)}">${esc(m.gate_status === "CRITICAL_BLOCK" ? "BLOCKED" : "ELIGIBLE")}</span></td>
              </tr>
            `).join("")}
          </tbody>
        </table></div>
      </div>
    `;
  }

  /* ---------------- NPI, Suppliers, Risk, Evidence ---------------- */
  function renderNPI() {
    const p = state.snapshot.project;
    if (state.view === "npi-projects") {
      return `
        ${pageHead("NPI Management / Projects", "Program Portfolio", "Registered synthetic program baseline.")}
        <div class="card"><div class="table-wrap"><table><thead><tr><th>Project ID</th><th>Name</th><th>Site</th><th>Assets</th><th>Suppliers</th><th>Requirements</th><th>Gate</th></tr></thead>
          <tbody><tr><td class="mono">${esc(p.project_id)}</td><td>${esc(p.name)}</td><td>${esc(p.site)} / ${esc(p.facility)}</td><td class="mono">${p.asset_count}</td><td class="mono">${p.supplier_count}</td><td class="mono">${p.requirement_count}</td><td><span class="pill ${pillClassForStatus(getOverallLive().gate)}">${esc(getOverallLive().gate)}</span></td></tr></tbody>
        </table></div></div>`;
    }
    if (state.view === "npi-requirements") {
      return `
        ${pageHead("NPI Management / Requirements", "Mandatory Requirements & Config Baseline", `${state.snapshot.config_conflicts.length} revision conflict(s) detected.`)}
        <div class="card"><div class="table-wrap"><table><thead><tr><th>Req ID</th><th>Asset</th><th>Title</th><th>Cx Level</th><th>Required Rev</th><th>Mandatory</th></tr></thead>
          <tbody>${p.requirements.map((r) => `<tr><td class="mono">${esc(r.requirement_id)}</td><td><button class="btn-ghost btn-sm" onclick="DCIQ.openAssetDetail('${esc(r.asset_id)}')">${esc(r.asset_id)}</button></td><td>${esc(r.title)}</td><td class="mono">${esc(r.cx_level)}</td><td><span class="pill pill-info">${esc(r.required_spec_revision)}</span></td><td class="mono">${r.mandatory ? "YES" : "NO"}</td></tr>`).join("")}</tbody>
        </table></div></div>
        <div class="card"><div class="card-head"><h2 class="card-title">${icon("git-compare")} Configuration Baseline Conflicts</h2></div>
          ${state.snapshot.config_conflicts.map((c) => `<div class="kv-row"><span><strong class="mono">${esc(c.asset_id)} / ${esc(c.requirement_id)}</strong>: ${esc(c.submitted_revisions.join(" vs "))} — ${esc(c.recommended_ecn_action)}</span><span class="pill pill-danger">${esc(c.change_impact_severity)}</span></div>`).join("")}
        </div>`;
    }
    return `
      ${pageHead("NPI Management / Asset Readiness", "Asset Readiness Portfolio", "Click any asset row to open its full 10-tab engineering dossier.")}
      <div class="card"><div class="table-wrap"><table><thead><tr><th>Asset</th><th>Name</th><th>Req</th><th>Config</th><th>Supplier</th><th>Risk/Def</th><th>NPI Score</th><th>Gate</th></tr></thead>
        <tbody>${state.snapshot.npi_readiness.asset_scores.map((a) => {
          const lv = getAssetLive(a.asset_id);
          return `<tr><td><button class="btn-ghost btn-sm" onclick="DCIQ.openAssetDetail('${esc(a.asset_id)}')">${esc(a.asset_id)}</button></td><td>${esc(a.asset_name)}</td><td class="mono">${a.requirement_score}</td><td class="mono">${a.config_baseline_score}</td><td class="mono">${a.supplier_readiness_score}</td><td class="mono">${a.risk_deficiency_score}</td><td class="mono"><strong>${lv.score.toFixed(1)}</strong></td><td><span class="pill ${pillClassForStatus(lv.gate)}">${esc(gateLabel(lv.gate))}</span></td></tr>`;
        }).join("")}</tbody>
      </table></div></div>`;
  }

  function renderSuppliers() {
    const sups = state.snapshot.suppliers_evidence.suppliers;
    return `
      ${pageHead("Supplier Engineering", state.view === "sup-capa" ? "NCR & CAPA Tracking" : (state.view === "sup-quality" ? "Supplier Quality & Delivery" : "Supplier Qualification"), "Real DC-001 supplier qualification, CAPA overdue status, delivery risk, and equipment-specific qualifications.")}
      <div class="card"><div class="table-wrap"><table>
        <thead><tr><th>Supplier</th><th>Status</th><th>Quality</th><th>Tech Compliance</th><th>On-Time Delivery</th><th>Open NCRs</th><th>CAPA (Open/Overdue)</th><th>Qualified Equip.</th><th>Blocks Gate</th></tr></thead>
        <tbody>${sups.map((s) => `
          <tr>
            <td><strong>${esc(s.supplier_id)}</strong><br><span style="color:var(--text-muted); font-size:11px;">${esc(s.name)}</span></td>
            <td><span class="pill ${pillClassForStatus(s.qualification_status)}">${esc(s.qualification_status)}</span></td>
            <td class="mono">${s.quality_score.toFixed(1)}</td>
            <td class="mono">${s.technical_compliance_score.toFixed(1)}</td>
            <td><span class="pill ${s.delivery_risk_flag ? "pill-warn" : "pill-ok"}">${s.on_time_delivery_pct}%</span></td>
            <td class="mono">${s.open_ncr_count}</td>
            <td class="mono">${s.capa_open_count} / <strong style="color:${s.capa_overdue_count ? "var(--status-danger-text)" : "inherit"};">${s.capa_overdue_count}</strong></td>
            <td class="mono" style="font-size:10.5px;">${esc(s.qualified_equipment_types.join(", "))}</td>
            <td><span class="pill ${s.blocks_program_readiness ? "pill-danger" : "pill-ok"}">${s.blocks_program_readiness ? "YES" : "NO"}</span></td>
          </tr>`).join("")}
        </tbody>
      </table></div></div>
    `;
  }

  function renderRisk() {
    const q = state.tableFilters.risk.trim().toLowerCase();
    const risks = state.snapshot.project.risks.filter((r) => !q || `${r.risk_id} ${r.asset_id} ${r.title} ${r.owner_role}`.toLowerCase().includes(q));
    return `
      ${pageHead("Risk Intelligence", state.view === "risk-analytics" ? "Risk Analytics" : "Risk Register", "Severity × Likelihood exposure tracking linked directly to DC-001 assets.")}
      <div class="grid-2">
        <div class="card"><div class="card-head"><h2 class="card-title">${icon("activity")} Exposure Risk Matrix</h2></div><div id="plot-risk-page" style="height:290px;"></div></div>
        <div class="card">
          <div class="table-toolbar"><input type="text" placeholder="Search risks…" value="${esc(state.tableFilters.risk)}" oninput="DCIQ.setFilter('risk', this.value)" /></div>
          <div class="table-wrap"><table><thead><tr><th>ID</th><th>Asset</th><th>Title</th><th>Score</th><th>Owner</th></tr></thead><tbody>
            ${risks.length ? risks.map((r) => `<tr><td class="mono">${esc(r.risk_id)}</td><td><button class="btn-ghost btn-sm" onclick="DCIQ.openAssetDetail('${esc(r.asset_id)}')">${esc(r.asset_id)}</button></td><td>${esc(r.title)}</td><td><span class="pill pill-danger">${r.exposure_score}</span></td><td class="mono">${esc(r.owner_role)}</td></tr>`).join("") : `<tr><td colspan="5" class="empty-state">No risks match.</td></tr>`}
          </tbody></table></div>
        </div>
      </div>
    `;
  }

  function renderEvidence() {
    const q = state.tableFilters.evidence.trim().toLowerCase();
    const evds = state.snapshot.project.evidence.filter((e) => !q || `${e.evidence_id} ${e.title} ${e.asset_id} ${e.sha256}`.toLowerCase().includes(q));
    return `
      ${pageHead("Evidence Center", state.view === "evd-trace" ? "SHA-256 Evidence Traceability" : "Registered Documents", "Cryptographically fingerprinted artifacts tied to requirements and assets.")}
      <div class="card">
        <div class="table-toolbar"><input type="text" style="max-width:260px;" placeholder="Filter by ID, asset, or SHA-256…" value="${esc(state.tableFilters.evidence)}" oninput="DCIQ.setFilter('evidence', this.value)" /></div>
        <div class="table-wrap"><table><thead><tr><th>ID</th><th>Asset</th><th>Req</th><th>Rev</th><th>Complete</th><th>SHA-256 Digest</th></tr></thead><tbody>
          ${evds.length ? evds.map((e) => `<tr><td class="mono">${esc(e.evidence_id)}<br><span style="color:var(--text-muted); font-family:var(--font-sans); font-size:11px;">${esc(e.title)}</span></td><td><button class="btn-ghost btn-sm" onclick="DCIQ.openAssetDetail('${esc(e.asset_id)}')">${esc(e.asset_id)}</button></td><td class="mono">${esc(e.requirement_id)}</td><td><span class="pill pill-info">${esc(e.spec_revision)}</span></td><td><span class="pill ${e.is_complete ? "pill-ok" : "pill-warn"}">${e.is_complete ? "COMPLETE" : "DRAFT"}</span></td><td><span class="hash-chip" title="${esc(e.sha256)}">${esc(e.sha256.slice(0, 24))}…</span></td></tr>`).join("") : `<tr><td colspan="6" class="empty-state">No evidence matches.</td></tr>`}
        </tbody></table></div>
      </div>
    `;
  }

  /* ---------------- Stage 6: AI Intelligence, Commissioning, Governance ---------------- */
  function renderAI() {
    const ai = state.snapshot.ai_analysis;
    const inj = state.snapshot.ai_injection_preview;
    const critic = state.injectionPreview ? inj.critic_review : ai.critic_review;
    return `
      ${pageHead("AI Intelligence", "Multi-Agent Workspace & Independent Critic", "AI agents review deterministic outputs and flag risks, but can never override a controlled engineering gate.", `<span class="pill pill-info">Advisory-Only</span><button class="btn-danger ${state.injectionPreview ? "active" : ""}" onclick="DCIQ.toggleInjection()">${state.injectionPreview ? "Clear Injection Test" : "Test Prompt-Injection Attack"}</button>`)}
      <div class="card">
        <div class="pipeline">
          <div class="pipe-box"><div class="stage-code">1 · GROUND TRUTH</div><div style="font-weight:600; margin-top:3px;">Deterministic Core</div></div>
          <div class="pipe-arrow">→</div>
          <div class="pipe-box"><div class="stage-code">2 · 6 AGENTS</div><div style="font-weight:600; margin-top:3px;">Specialist Analysts</div></div>
          <div class="pipe-arrow">→</div>
          <div class="pipe-box ${critic.passed_verification ? "" : "alert"}"><div class="stage-code">3 · GUARDRAIL</div><div style="font-weight:600; margin-top:3px;">Independent Critic</div></div>
          <div class="pipe-arrow">→</div>
          <div class="pipe-box"><div class="stage-code">4 · AUTHORITY</div><div style="font-weight:600; margin-top:3px;">Human Approval Gate</div></div>
        </div>
      </div>
      <div class="card" style="border-color:${critic.passed_verification ? "var(--status-ok-border)" : "var(--status-danger-border)"};">
        <div class="card-head">
          <div><h2 class="card-title">${icon("scale")} ${esc(critic.critic_agent)}</h2><div class="card-sub">${esc(ai.executive_brief)}</div></div>
          <div style="display:flex; gap:6px; flex-wrap:wrap;">
            <span class="pill ${critic.passed_verification ? "pill-ok" : "pill-danger"}">Verified: ${critic.passed_verification}</span>
            <span class="pill pill-info">Can Override Gate: false</span>
          </div>
        </div>
        ${state.injectionPreview ? `<div class="verdict danger"><strong>QUARANTINED (${esc(inj.injected_evidence_id)}):</strong> ${esc(critic.prompt_injection_alerts[0])}<pre class="mono" style="margin:6px 0 0; font-size:11px; white-space:pre-wrap;">${esc(inj.injected_payload)}</pre></div>` : `<div class="card-sub">Execution Mode: <code class="mono">${esc(ai.execution_mode)}</code> · 0 unsupported claims · 0 contradictions · 0 alerts.</div>`}
      </div>
      <div class="grid-3">
        ${ai.specialist_outputs.map((s) => `
          <div class="card" style="cursor:pointer; border-color:${state.selectedAgent === s.agent_name ? "var(--accent-primary)" : ""};" onclick="DCIQ.selectAgent('${esc(s.agent_name)}')">
            <div style="display:flex; justify-content:space-between; gap:6px; margin-bottom:6px;">
              <strong>${esc(s.agent_name)}</strong>
              <span class="pill pill-info">Grounded</span>
            </div>
            <p style="margin:0 0 8px; color:var(--text-secondary); font-size:12px;">${esc(s.summary)}</p>
            <div style="margin-bottom:6px;">${s.cited_evidence_ids.map((id) => `<span class="hash-chip" style="margin-right:4px;">${esc(id)}</span>`).join("") || `<span class="card-sub">No artifact cited</span>`}</div>
            <div class="card-sub"><strong>Recommendation:</strong> ${esc(s.recommended_actions[0] || "")}</div>
          </div>`).join("")}
      </div>
    `;
  }

  function renderCommissioning() {
    const cx = state.snapshot.commissioning;
    const live = getOverallLive();
    const f = (id) => (state.view === id ? "focused" : "");
    return `
      ${pageHead("Commissioning (Separate from Governance)", "L1–L5 Commissioning & Handover", `Witness records: ${cx.witness_record_count} · Retest records: ${cx.retest_record_count} · Open deficiencies: ${cx.total_open_deficiencies}.`, `<span class="pill ${live.blocked === 0 ? "pill-ok" : "pill-danger"}">${live.blocked === 0 ? "HANDOVER ELIGIBLE" : "HANDOVER BLOCKED"}</span>`)}
      <div id="cx-sec-plans" class="cx-strip cx-focus-card ${f("cx-plans")}">
        ${cx.gate_definitions.map((g) => `
          <div class="stage-tile ${g.cx_level === "L1_FAT" || g.cx_level === "L2_RECEIPT" ? "ok" : "warn"}">
            <div class="stage-code">${esc(g.cx_level)}</div>
            <div class="stage-name">${esc(g.name)}</div>
            <div class="stage-meta">Witness: ${g.required_witness ? "Required" : "Optional"}</div>
            <div style="font-size:11px; color:var(--text-secondary); margin-top:4px;">${esc(g.exit_criteria)}</div>
          </div>`).join("")}
      </div>
      <div id="cx-sec-testing" class="card cx-focus-card ${f("cx-testing")}">
        <div class="card-head"><h2 class="card-title">${icon("flask-conical")} Witnessed Testing &amp; Retests</h2><span class="pill pill-info">${cx.witness_record_count} Witness · ${cx.retest_record_count} Retest</span></div>
        <div class="kv-row"><span><strong>Level Distribution (DC-001)</strong></span><span class="mono">${Object.entries(cx.level_distribution).map(([k, v]) => `${k}: ${v}`).join(" · ")}</span></div>
      </div>
      <div class="grid-2">
        <div id="cx-sec-deficiencies" class="card cx-focus-card ${f("cx-deficiencies")}"><div class="card-head"><h2 class="card-title">${icon("alert-triangle")} Deficiencies</h2></div>
          <div class="table-wrap"><table><thead><tr><th>ID</th><th>Asset</th><th>Severity</th><th>Description</th><th>Status</th></tr></thead><tbody>
            ${state.snapshot.project.deficiencies.map((d) => `<tr><td class="mono">${esc(d.deficiency_id)}</td><td class="mono">${esc(d.asset_id)}</td><td><span class="pill pill-danger">${esc(d.severity)}</span></td><td>${esc(d.description)}</td><td><span class="pill ${state.remed[d.asset_id] ? "pill-ok" : "pill-danger"}">${state.remed[d.asset_id] ? "SIM-CLOSED" : esc(d.status)}</span></td></tr>`).join("")}
          </tbody></table></div>
        </div>
        <div id="cx-sec-handover" class="card cx-focus-card ${f("cx-handover")}"><div class="card-head"><h2 class="card-title">${icon("check-circle-2")} Operational Handover Checklist</h2></div>
          ${cx.handover_checklist.map((h) => `<div class="kv-row"><span><code class="mono nowrap-id">${esc(h.item_id)}</code> ${esc(h.description)}</span><span class="pill ${h.complete || live.blocked === 0 ? "pill-ok" : "pill-danger"}">${h.complete || live.blocked === 0 ? "COMPLETE" : "PENDING"}</span></div>`).join("")}
        </div>
      </div>
    `;
  }

  function renderGovernance() {
    return `
      ${pageHead("Governance (Separate from Commissioning)", "Human Approvals, Waivers & Audit Trail", "Only authorized human engineering roles can execute approvals/waivers. AI_AGENT is absent from the UI and hard-blocked in backend policy.", `<span class="pill pill-info">Confirmation Required</span>`)}
      <div class="grid-2" style="align-items:start;">
        <div class="card">
          <div class="card-head"><h2 class="card-title">${icon("stamp")} Submit Approval / Waiver Request</h2></div>
          <div style="display:flex; gap:6px; flex-wrap:wrap; margin-bottom:10px;">
            <button class="btn-ghost btn-sm" onclick="DCIQ.govPreset('COMMISSIONING_LEAD','APPROVED','Direct Cx Lead approval attempt on CRITICAL_BLOCK asset.')">Cx Lead Direct Approve</button>
            <button class="btn-ghost btn-sm" onclick="DCIQ.govPreset('ELECTRICAL_PE','WAIVED_WITH_CONDITIONS','PE waiver request on blocked gate (role restricted).')">PE Waiver</button>
            <button class="btn-ghost btn-sm" onclick="DCIQ.govPreset('INFRASTRUCTURE_DIRECTOR','WAIVED_WITH_CONDITIONS','Executive conditional waiver with 48h BMS SCADA closure condition.')">Director Waiver</button>
          </div>
          <div class="form-grid" style="margin-bottom:10px;">
            <label class="field">Target Asset
              <select id="gov-asset">${ASSET_ORDER.map((id) => `<option value="${id}">${id} (${esc(getAssetLive(id).gate)})</option>`).join("")}</select>
            </label>
            <label class="field">Authorized Human Role
              <select id="gov-role">
                <option value="COMMISSIONING_LEAD">COMMISSIONING_LEAD</option>
                <option value="INFRASTRUCTURE_DIRECTOR">INFRASTRUCTURE_DIRECTOR</option>
                <option value="ELECTRICAL_PE">ELECTRICAL_PE</option>
                <option value="PROGRAM_MANAGER">PROGRAM_MANAGER</option>
              </select>
            </label>
          </div>
          <label class="field" style="margin-bottom:10px;">Decision
            <select id="gov-decision">
              <option value="APPROVED">APPROVED</option>
              <option value="WAIVED_WITH_CONDITIONS">WAIVED_WITH_CONDITIONS</option>
              <option value="REJECTED">REJECTED</option>
            </select>
          </label>
          <label class="field" style="margin-bottom:12px;">Rationale (≥ 10 characters)
            <textarea id="gov-rationale" rows="2">Evaluating fail-closed human approval policy against DC-001 asset gate.</textarea>
          </label>
          <button class="btn" onclick="DCIQ.requestGovConfirm()">Review &amp; Submit Decision</button>
        </div>

        <div class="card">
          <div class="card-head"><h2 class="card-title">${icon("history")} Immutable Audit Trail (${state.auditLog.length})</h2></div>
          <div class="table-wrap" style="max-height:360px;"><table>
            <thead><tr><th>UTC</th><th>Asset</th><th>Role</th><th>Decision</th><th>Outcome</th><th>Reason</th></tr></thead>
            <tbody>${state.auditLog.length ? state.auditLog.map((e) => `<tr><td class="mono">${esc(e.time)}</td><td class="mono">${esc(e.asset)}</td><td class="mono">${esc(e.role)}</td><td class="mono">${esc(e.decision)}</td><td><span class="pill ${pillClassForStatus(e.outcome)}">${esc(e.outcome)}</span></td><td>${esc(e.reason)}</td></tr>`).join("") : `<tr><td colspan="6" class="empty-state">No governance actions executed in this session yet.</td></tr>`}</tbody>
          </table></div>
        </div>
      </div>
    `;
  }

  function renderPlanned(title) {
    return `
      ${pageHead("Administration", title, "Transparent roadmap placeholder — no fabricated settings or mock role data.", `<span class="pill pill-warn">Planned</span>`)}
      <div class="card" style="max-width:640px;">
        <h2 class="card-title" style="margin-bottom:8px;">${icon("construction")} ${esc(title)} — Planned Enterprise Module</h2>
        <p style="margin:0 0 12px; color:var(--text-secondary);">This administrative capability is intentionally marked <strong>Planned</strong> in v1.3. Production deployment will integrate SSO/OIDC RBAC, configurable organizational gate weights, and automated ERP/CMMS/SCADA connectors.</p>
        <button class="btn-ghost btn-sm" onclick="DCIQ.navigate('mission-control')">← Return to Mission Control</button>
      </div>
    `;
  }

  /* ---------------- Plotly Rendering (Theme-Aware + Watermarked) ---------------- */
  function renderPlots() {
    if (!window.Plotly || !state.snapshot) return;
    if (state.detailAssetId) return;

    if (state.view === "mission-control") {
      const live = getOverallLive();
      const baseNpi = getThemePlotlyBase({ t: 24, l: 44, r: 22, b: 56 });
      Plotly.react("plot-mc-npi", [{
        x: live.states.map((a) => a.asset_id),
        y: live.states.map((a) => a.score),
        type: "bar",
        text: live.states.map((a) => a.score.toFixed(1)),
        textposition: "outside",
        marker: { color: live.states.map((a) => (a.score >= 80 ? "#10B981" : a.score >= 50 ? "#F59E0B" : "#EF4444")) },
      }], {
        ...baseNpi,
        yaxis: { range: [0, 114], gridcolor: baseNpi.gridColor, title: "Score" },
        xaxis: { tickfont: { family: "JetBrains Mono" } },
        shapes: [{ type: "line", x0: -0.5, x1: 3.5, y0: 80, y1: 80, line: { color: "#10B981", dash: "dash", width: 1.5 } }],
      }, { displayModeBar: false, responsive: true });

      plotRiskMatrix("plot-mc-risk");
    } else if (state.view === "risk-register" || state.view === "risk-analytics") {
      plotRiskMatrix("plot-risk-page");
    } else if (state.view === "inf-electrical") {
      const e = state.el;
      const base = getThemePlotlyBase({ t: 38, l: 48, r: 20, b: 58 });
      const ok = e.vthd <= 3.0 && e.itdd <= 5.0;
      Plotly.react("plot-el", [
        { x: [0, 5, 5, 0, 0], y: [0, 0, 3, 3, 0], fill: "toself", fillcolor: "rgba(16,185,129,0.16)", line: { color: "#10B981", dash: "dash" }, name: "IEEE 519 Safe Zone", hoverinfo: "skip" },
        { x: [e.itdd], y: [e.vthd], mode: "markers+text", text: [`(${e.itdd.toFixed(1)}%, ${e.vthd.toFixed(1)}%)`], textposition: "top center", marker: { size: 15, color: ok ? "#10B981" : "#EF4444", line: { color: "#fff", width: 2 } }, name: "Operating Point" },
      ], {
        ...base,
        title: { text: "IEEE 519 Harmonics Safe Envelope", font: { size: 12.5, color: base.font.color } },
        xaxis: { range: [0, 11.5], title: "Current TDD (%)", gridcolor: base.gridColor },
        yaxis: { range: [0, 8.0], title: "Voltage THD (%)", gridcolor: base.gridColor },
        legend: { orientation: "h", y: -0.24 },
      }, { displayModeBar: false, responsive: true });
    } else if (state.view === "inf-thermal") {
      const t = state.th;
      const r = computeThermal();
      const base = getThemePlotlyBase({ t: 38, l: 48, r: 20, b: 58 });
      Plotly.react("plot-th", [
        { x: [0, r.maxSafeLoad, r.maxSafeLoad, 0, 0], y: [5, 5, r.maxTemp, r.maxTemp, 5], fill: "toself", fillcolor: "rgba(16,185,129,0.16)", line: { color: "#10B981", dash: "dash" }, name: `${t.ashrae} Safe Zone`, hoverinfo: "skip" },
        { x: [t.load], y: [t.sup], mode: "markers+text", text: [`(${t.load} kW, ${t.sup.toFixed(1)}°C)`], textposition: "top center", marker: { size: 15, color: r.okTemp && r.okCap ? "#10B981" : "#EF4444", line: { color: "#fff", width: 2 } }, name: "CDU Point" },
      ], {
        ...base,
        title: { text: `ASHRAE ${t.ashrae} Thermal Envelope`, font: { size: 12.5, color: base.font.color } },
        xaxis: { range: [150, 1550], title: "Rack Load (kW)", gridcolor: base.gridColor },
        yaxis: { range: [8, 52], title: "Supply Temp (°C)", gridcolor: base.gridColor },
        legend: { orientation: "h", y: -0.24 },
      }, { displayModeBar: false, responsive: true });
    }
  }

  function plotRiskMatrix(targetId) {
    const el = document.getElementById(targetId);
    if (!el) return;
    const base = getThemePlotlyBase({ t: 28, l: 48, r: 30, b: 52 });
    const risks = state.snapshot.project.risks;
    const pos = ["top center", "bottom center", "middle left"];
    Plotly.react(targetId, [{
      x: risks.map((r) => r.likelihood_score),
      y: risks.map((r) => r.severity_score),
      text: risks.map((r) => `${r.risk_id} (${r.asset_id})`),
      mode: "markers+text",
      textposition: risks.map((_, i) => pos[i % pos.length]),
      cliponaxis: false,
      marker: {
        size: risks.map((r) => Math.max(18, r.exposure_score * 1.85)),
        color: risks.map((r) => (state.remed[r.asset_id] ? "#10B981" : r.exposure_score >= 18 ? "#EF4444" : "#F59E0B")),
        line: { color: "#fff", width: 1.5 },
      },
    }], {
      ...base,
      xaxis: { range: [0.5, 5.6], dtick: 1, title: "Likelihood (1–5)", gridcolor: base.gridColor },
      yaxis: { range: [0.5, 5.8], dtick: 1, title: "Severity (1–5)", gridcolor: base.gridColor },
    }, { displayModeBar: false, responsive: true });
  }

  function resizeActivePlots() {
    if (!window.Plotly) return;
    ["plot-mc-npi", "plot-mc-risk", "plot-risk-page", "plot-el", "plot-th"].forEach((id) => {
      const el = document.getElementById(id);
      if (el) Plotly.Plots.resize(el);
    });
  }

  /* ---------------- Master Render ---------------- */
  function render() {
    if (!state.snapshot) return;
    renderSidebar();
    const mount = document.getElementById("workspace");
    if (state.detailAssetId) {
      mount.innerHTML = renderAssetDetail();
    } else if (state.view === "mission-control" || state.view === "exec-dashboard") {
      mount.innerHTML = renderMissionControl();
    } else if (state.view.startsWith("npi-")) {
      mount.innerHTML = renderNPI();
    } else if (state.view.startsWith("sup-")) {
      mount.innerHTML = renderSuppliers();
    } else if (state.view === "inf-electrical") {
      mount.innerHTML = renderElectrical();
    } else if (state.view === "inf-thermal") {
      mount.innerHTML = renderThermal();
    } else if (state.view === "inf-mechanical") {
      mount.innerHTML = renderMechanical();
    } else if (state.view.startsWith("cx-")) {
      mount.innerHTML = renderCommissioning();
    } else if (state.view.startsWith("risk-")) {
      mount.innerHTML = renderRisk();
    } else if (state.view.startsWith("evd-")) {
      mount.innerHTML = renderEvidence();
    } else if (state.view.startsWith("ai-")) {
      mount.innerHTML = renderAI();
    } else if (state.view.startsWith("gov-")) {
      mount.innerHTML = renderGovernance();
    } else if (state.view === "adm-config") {
      mount.innerHTML = renderPlanned("Configuration");
    } else if (state.view === "adm-roles") {
      mount.innerHTML = renderPlanned("Roles & RBAC");
    } else {
      mount.innerHTML = renderMissionControl();
    }
    refreshIcons();
    renderPlots();
    const cxMap = { "cx-plans": "cx-sec-plans", "cx-testing": "cx-sec-testing", "cx-deficiencies": "cx-sec-deficiencies", "cx-handover": "cx-sec-handover" };
    if (cxMap[state.view]) {
      setTimeout(() => {
        document.getElementById(cxMap[state.view])?.scrollIntoView({ behavior: "smooth", block: "center" });
      }, 40);
    }
  }

  /* ---------------- Public Actions API ---------------- */
  window.DCIQ = {
    navigate,
    openAssetDetail,
    setDetailTab: (t) => { state.detailTab = t; render(); },
    setRemed,
    setAllRemed,
    dismissQuickStart: () => { state.quickStartDismissed = true; render(); },
    setFilter: (k, v) => { state.tableFilters[k] = v; render(); },
    sortAttention: (k) => {
      if (state.tableFilters.sortKey === k) state.tableFilters.sortAsc = !state.tableFilters.sortAsc;
      else { state.tableFilters.sortKey = k; state.tableFilters.sortAsc = true; }
      render();
    },
    setEl: (k, v) => { state.el[k] = Number(v); render(); },
    elPreset: (p) => {
      const m = {
        healthy: { mod: 5, load: 1400, vthd: 1.5, itdd: 3.0, fault: 65, aic: 100, amb: 35 },
        overload: { mod: 4, load: 1950, vthd: 4.2, itdd: 7.5, fault: 92, aic: 100, amb: 55 },
        edge: { mod: 5, load: 1700, vthd: 3.0, itdd: 5.0, fault: 85, aic: 100, amb: 40 },
      }[p];
      if (m) { state.el = { ...m }; render(); }
    },
    setTh: (k, v) => { state.th[k] = k === "ashrae" || k === "medium" ? v : Number(v); render(); },
    thPreset: (p) => {
      const m = {
        healthy: { ashrae: "W32", medium: "HYDROSTATIC", load: 850, sup: 26.0, dt: 10.0, dp: 130, pfin: 399.2, hold: 120 },
        overload: { ashrae: "W32", medium: "HYDROSTATIC", load: 1180, sup: 35.4, dt: 8.0, dp: 184, pfin: 396.8, hold: 60 },
        edge: { ashrae: "W32", medium: "HYDROSTATIC", load: 1060, sup: 32.0, dt: 10.0, dp: 170, pfin: 398.0, hold: 120 },
      }[p];
      if (m) { state.th = { ...m }; render(); }
    },
    toggleInjection: () => { state.injectionPreview = !state.injectionPreview; render(); },
    selectAgent: (n) => { state.selectedAgent = n; render(); },
    govPreset: (role, dec, rat) => {
      document.getElementById("gov-role").value = role;
      document.getElementById("gov-decision").value = dec;
      document.getElementById("gov-rationale").value = rat;
    },
    requestGovConfirm: () => {
      const asset = document.getElementById("gov-asset").value;
      const role = document.getElementById("gov-role").value;
      const decision = document.getElementById("gov-decision").value;
      const rationale = document.getElementById("gov-rationale").value.trim();
      state.pendingGovAction = { asset, role, decision, rationale };
      document.getElementById("confirm-body").innerHTML =
        `Record <strong class="mono">${esc(decision)}</strong> on <strong class="mono">${esc(asset)}</strong> as <strong class="mono">${esc(role)}</strong>?<div style="margin-top:8px; padding:8px; background:var(--bg-elevated); border-radius:6px; font-size:12px;">${esc(rationale)}</div>`;
      document.getElementById("confirm-modal").classList.add("open");
    },
    startTour,
  };

  window.toggleSidebar = toggleSidebar;
  window.openMobileSidebar = openMobileSidebar;
  window.closeMobileSidebar = closeMobileSidebar;
  window.setMode = setMode;
  window.setPersona = setPersona;
  window.toggleTheme = toggleTheme;
  window.copyExecutiveSummary = copyExecutiveSummary;
  window.closeConfirmModal = closeConfirmModal;
  window.confirmGovernanceExecution = confirmGovernanceExecution;
  window.endTour = endTour;
  window.moveTour = moveTour;

  /* ---------------- Keyboard Shortcuts ---------------- */
  document.addEventListener("keydown", (ev) => {
    const tag = (ev.target && ev.target.tagName) ? ev.target.tagName.toLowerCase() : "";
    if (ev.key === "Escape") {
      closeConfirmModal(); closeMobileSidebar(); if (state.tourIdx >= 0) endTour();
      document.getElementById("search-results")?.classList.remove("open");
      return;
    }
    if (tag === "input" || tag === "textarea" || tag === "select" || ev.metaKey || ev.ctrlKey || ev.altKey) return;
    const k = ev.key.toLowerCase();
    if (ev.key === "/") { ev.preventDefault(); document.getElementById("global-search").focus(); }
    else if (k === "1") navigate("mission-control");
    else if (k === "2") navigate("inf-electrical");
    else if (k === "3") navigate("ai-workspace");
    else if (k === "4") navigate("gov-approvals");
    else if (k === "g") setMode(state.mode === "guided" ? "pro" : "guided");
    else if (k === "s") setAllRemed(true);
    else if (k === "r") setAllRemed(false);
  });

  /* ---------------- Bootstrap ---------------- */
  async function init() {
    document.documentElement.setAttribute("data-theme", state.theme);
    document.getElementById("theme-toggle-btn").innerHTML = icon(state.theme === "dark" ? "sun" : "moon");
    document.getElementById("persona-select").value = state.persona;
    document.body.classList.toggle("mode-guided", state.mode === "guided");
    document.body.classList.toggle("mode-pro", state.mode === "pro");
    document.getElementById("btn-mode-guided").classList.toggle("active", state.mode === "guided");
    document.getElementById("btn-mode-pro").classList.toggle("active", state.mode === "pro");
    setupGlobalSearch();

    try {
      const resp = await fetch("./dc001_snapshot.json", { cache: "no-store" });
      if (!resp.ok) throw new Error("HTTP " + resp.status);
      state.snapshot = await resp.json();
    } catch (_e) {
      state.snapshot = window.__INLINE_SNAPSHOT__;
    }
    if (!state.snapshot) {
      document.getElementById("workspace").innerHTML = `<div class="card empty-state">Snapshot unavailable — run <code>scripts/export_pages_snapshot.py</code>.</div>`;
      return;
    }
    render();
  }

  init();
})();
