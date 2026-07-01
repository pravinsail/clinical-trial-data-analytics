// Clinical Trial Dashboard — frontend logic
// Data: /api/* endpoints → SQLite (21 CSV-backed tables + derived governance views)
// Chat: /api/chat → Claude/OpenAI/Kimi tool_use + governed semantic analysis

const API = "";
let chatHistory = [];
let enrollmentChart = null;
let queryChart = null;
let sfrChart = null;
let milestoneChart = null;
let regulatoryChart = null;
let startupChart = null;
let funnelChart = null;
let armChart = null;
let deviationCatChart = null;
let velocityChart = null;
let worldMapData = null;
let currentMapMode = "rag";

// ── Utility ───────────────────────────────────────────────────────────────

function debounce(fn, ms) {
  let timer;
  return function(...args) { clearTimeout(timer); timer = setTimeout(() => fn.apply(this, args), ms); };
}

// ── Chart drag-to-resize ──────────────────────────────────────────────────

function initChartResize() {
  if (!window.ResizeObserver) return;

  const allCharts = () => [
    enrollmentChart, queryChart, sfrChart, milestoneChart,
    regulatoryChart, startupChart, funnelChart, armChart,
    deviationCatChart, velocityChart,
  ];

  // Debounced handler: resize all Chart.js instances when any chart-wrap changes
  const onWrapResize = debounce(() => {
    allCharts().forEach(c => { if (c) c.resize(); });
  }, 40);

  // Separate observer for the Plotly world map card — re-render at new dimensions
  const onMapResize = debounce(() => {
    if (worldMapData) renderWorldMap(worldMapData, currentMapMode);
  }, 80);

  const wrapObs = new ResizeObserver(onWrapResize);
  document.querySelectorAll(".chart-wrap").forEach(el => wrapObs.observe(el));

  const mapCard = document.getElementById("world-map");
  if (mapCard) {
    const mapObs = new ResizeObserver(onMapResize);
    mapObs.observe(mapCard.parentElement);
  }
}

// ── Theme ─────────────────────────────────────────────────────────────────

function getCurrentTheme() {
  return localStorage.getItem("ct_theme") || "dark";
}

function applyTheme(theme) {
  document.documentElement.setAttribute("data-theme", theme);
  localStorage.setItem("ct_theme", theme);
  const icon = document.getElementById("theme-icon");
  if (icon) icon.textContent = theme === "light" ? "🌙" : "☀";

  const gridColor = theme === "light" ? "#e2e8f0" : "#1c2138";
  const tickColor = "#64748b";

  Chart.defaults.borderColor = gridColor;
  Chart.defaults.color = tickColor;

  const allCharts = [enrollmentChart, queryChart, sfrChart, milestoneChart,
    regulatoryChart, startupChart, funnelChart, armChart, deviationCatChart, velocityChart];

  for (const c of allCharts) {
    if (!c) continue;
    if (c.options.scales) {
      for (const scale of Object.values(c.options.scales)) {
        if (scale.grid)  scale.grid.color  = gridColor;
        if (scale.ticks) scale.ticks.color = tickColor;
      }
    }
    if (c.options.plugins?.legend?.labels) {
      c.options.plugins.legend.labels.color = tickColor;
    }
    c.update("none");
  }

  if (worldMapData) renderWorldMap(worldMapData, currentMapMode);
}

function toggleTheme() {
  const next = getCurrentTheme() === "dark" ? "light" : "dark";
  applyTheme(next);
}

// ── Session ID — persists for browser tab lifetime (sessionStorage) ────────

function getOrCreateSessionId() {
  let sid = sessionStorage.getItem("ct_session_id");
  if (!sid) {
    sid = "sess-" + ([1e7] + -1e3 + -4e3 + -8e3 + -1e11)
      .replace(/[018]/g, c =>
        (c ^ crypto.getRandomValues(new Uint8Array(1))[0] & 15 >> c / 4).toString(16)
      );
    sessionStorage.setItem("ct_session_id", sid);
  }
  return sid;
}

// ── Dashboard snapshot — collects current KPI values for AI context ─────────

const dashboardSnapshot = {};

function updateSnapshot(section, data) {
  dashboardSnapshot[section] = data;
}

function buildDashboardContext() {
  if (Object.keys(dashboardSnapshot).length === 0) return null;
  return dashboardSnapshot;
}

// ── Chart defaults ─────────────────────────────────────────────────────────

Chart.defaults.color = "#64748b";
Chart.defaults.borderColor = "#1c2138";
Chart.defaults.font.family = "-apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif";
Chart.defaults.font.size = 10;

// ── Bootstrap ──────────────────────────────────────────────────────────────

document.addEventListener("DOMContentLoaded", () => {
  applyTheme(getCurrentTheme());
  loadSettings();
  initResize();
  initChartResize();
  loadKPIs();
  loadExecutiveSummary();
  loadWorldMap();
  loadEnrollmentTrend();
  loadQueryAging();
  loadSites();
  loadScreenFailures();
  loadSubjectPipeline();
  loadMilestones();
  loadRegulatory();
  loadDeviationCategories();
  loadEnrollmentVelocity();
  loadStartup();
  loadProtocolAndPortfolio();
  loadProviderInfo();
});

// ══════════════════════════════════════════════════════════════════════════
// SETTINGS — stored in localStorage, sent with every chat request
// ══════════════════════════════════════════════════════════════════════════

const PROVIDER_DEFAULTS = {
  anthropic: "claude-sonnet-4-6",
  openai: "gpt-4o",
  kimi: "moonshot-v1-8k",
};

const LS = {
  PROVIDER: "ct_provider",
  API_KEY:  "ct_api_key",
  MODEL:    "ct_model",
  SPLIT:    "ct_split_px",
};

function loadSettings() {
  const provider = localStorage.getItem(LS.PROVIDER) || "anthropic";
  const apiKey   = localStorage.getItem(LS.API_KEY)  || "";
  const model    = localStorage.getItem(LS.MODEL)    || "";

  const provSel = document.getElementById("prov-select");
  const keyIn   = document.getElementById("api-key-input");
  const modelIn = document.getElementById("model-input");

  if (provSel) provSel.value = provider;
  if (keyIn)   keyIn.value   = apiKey;
  if (modelIn) {
    modelIn.value       = model;
    modelIn.placeholder = PROVIDER_DEFAULTS[provider] || "default for provider";
  }

  updateKeyStatus(apiKey);
}

function onProviderChange() {
  const prov  = document.getElementById("prov-select").value;
  const modelIn = document.getElementById("model-input");
  modelIn.placeholder = PROVIDER_DEFAULTS[prov] || "default for provider";
}

function saveSettings() {
  const prov  = document.getElementById("prov-select").value;
  const key   = document.getElementById("api-key-input").value.trim();
  const model = document.getElementById("model-input").value.trim();

  localStorage.setItem(LS.PROVIDER, prov);
  localStorage.setItem(LS.API_KEY,  key);
  localStorage.setItem(LS.MODEL,    model);

  updateKeyStatus(key);
  updateProviderLine(prov, model || PROVIDER_DEFAULTS[prov] || "");

  const btn = document.querySelector(".save-btn");
  btn.textContent = "Saved ✓";
  setTimeout(() => { btn.textContent = "Save & Apply"; }, 1500);
}

function clearSettings() {
  [LS.PROVIDER, LS.API_KEY, LS.MODEL].forEach(k => localStorage.removeItem(k));
  document.getElementById("prov-select").value    = "anthropic";
  document.getElementById("api-key-input").value  = "";
  document.getElementById("model-input").value    = "";
  document.getElementById("model-input").placeholder = PROVIDER_DEFAULTS["anthropic"];
  updateKeyStatus("");
  loadProviderInfo();
}

function updateKeyStatus(key) {
  const el = document.getElementById("key-status");
  if (!el) return;
  if (key && key.length > 6) {
    el.className = "key-status ok";
    el.textContent = `✓ Key saved (${key.slice(0,4)}…${key.slice(-4)})`;
  } else {
    el.className = "key-status empty";
    el.textContent = "⚠ No key saved — enter your API key above";
  }
}

function getActiveSettings() {
  return {
    provider: localStorage.getItem(LS.PROVIDER) || "",
    api_key:  localStorage.getItem(LS.API_KEY)  || "",
    model:    localStorage.getItem(LS.MODEL)    || "",
  };
}

// ── Settings panel toggle ────────────────────────────────────────────────

function toggleSettings() {
  const panel = document.getElementById("settings-panel");
  const btn   = document.getElementById("settings-btn");
  const open  = panel.classList.toggle("open");
  btn.classList.toggle("active", open);
}

// ── Coverage panel toggle ────────────────────────────────────────────────

function toggleCoverage() {
  const toggle  = document.getElementById("coverage-toggle");
  const content = document.getElementById("coverage-content");
  const open = content.classList.toggle("open");
  toggle.classList.toggle("open", open);
}

// ══════════════════════════════════════════════════════════════════════════
// DRAG-TO-RESIZE split between dashboard and chat panels
// ══════════════════════════════════════════════════════════════════════════

function initResize() {
  const divider   = document.getElementById("divider");
  const layout    = document.getElementById("layout");
  const dashPanel = document.getElementById("dashboard-panel");
  const chatPanel = document.getElementById("chat-panel");

  const savedPx = parseInt(localStorage.getItem(LS.SPLIT) || "0");
  if (savedPx > 0) {
    applyWidths(dashPanel, chatPanel, savedPx, layout.offsetWidth);
  }

  let startX      = 0;
  let startDashW  = 0;
  let isDragging  = false;

  divider.addEventListener("mousedown", (e) => {
    isDragging = true;
    startX     = e.clientX;
    startDashW = dashPanel.offsetWidth;
    divider.classList.add("dragging");
    document.body.style.cursor = "col-resize";
    document.body.style.userSelect = "none";
    e.preventDefault();
  });

  document.addEventListener("mousemove", (e) => {
    if (!isDragging) return;
    const delta    = e.clientX - startX;
    const newDashW = startDashW + delta;
    const totalW   = layout.offsetWidth;
    applyWidths(dashPanel, chatPanel, newDashW, totalW);
  });

  document.addEventListener("mouseup", () => {
    if (!isDragging) return;
    isDragging = false;
    divider.classList.remove("dragging");
    document.body.style.cursor = "";
    document.body.style.userSelect = "";
    localStorage.setItem(LS.SPLIT, dashPanel.offsetWidth);
    if (enrollmentChart)    enrollmentChart.resize();
    if (queryChart)         queryChart.resize();
    if (sfrChart)           sfrChart.resize();
    if (milestoneChart)     milestoneChart.resize();
    if (regulatoryChart)    regulatoryChart.resize();
    if (startupChart)       startupChart.resize();
    if (funnelChart)        funnelChart.resize();
    if (armChart)           armChart.resize();
    if (deviationCatChart)  deviationCatChart.resize();
    if (velocityChart)      velocityChart.resize();
    if (worldMapData) renderWorldMap(worldMapData, currentMapMode);
  });
}

function applyWidths(dashPanel, chatPanel, newDashW, totalW) {
  const DIVIDER_W = 5;
  const MIN_DASH  = 380;
  const MIN_CHAT  = 260;
  const maxDash   = totalW - DIVIDER_W - MIN_CHAT;

  const clampedDash = Math.max(MIN_DASH, Math.min(newDashW, maxDash));
  const clampedChat = totalW - DIVIDER_W - clampedDash;

  dashPanel.style.flex  = "none";
  dashPanel.style.width = clampedDash + "px";
  chatPanel.style.flex  = "none";
  chatPanel.style.width = clampedChat + "px";
}

function ragTone(value) {
  if (value === "Red" || value === "bad") return "Red";
  if (value === "Yellow" || value === "warn") return "Yellow";
  return "Green";
}

// ══════════════════════════════════════════════════════════════════════════
// DASHBOARD — data loading
// ══════════════════════════════════════════════════════════════════════════

async function loadKPIs() {
  try {
    const data = await fetchJSON("/api/kpis/summary");
    document.getElementById("refresh-ts").textContent = `Refreshed: ${data.refresh_timestamp}`;
    document.getElementById("study-status").textContent = data.study_id;

    // Store lightweight snapshot for AI context
    updateSnapshot("kpi_cards", {
      study_id: data.study_id,
      refresh_timestamp: data.refresh_timestamp,
      cards: data.cards.map(c => ({
        kpi: c.kpi, value: c.value, display: c.display,
        rag: c.rag, unit: c.unit, detail: c.detail,
      })),
    });

    const grid = document.getElementById("kpi-grid");
    grid.innerHTML = "";
    for (const card of data.cards) {
      const div = document.createElement("div");
      div.className = `kpi-card rag-${card.rag}`;
      div.title = `Click to ask why ${card.kpi} is ${card.rag}`;
      // Context-aware question: includes the visible value and RAG status
      div.onclick = () => sendSuggestion(null,
        `Explain why the ${card.kpi} is ${card.display} — why is it ${card.rag}?`);
      div.innerHTML = `
        <div class="kpi-row-top">
          <span class="kpi-label"><span class="rag-dot ${card.rag}"></span>${card.kpi}</span>
          <span class="kpi-value ${card.rag}">${card.display}</span>
        </div>
        <div class="kpi-row-bot">
          <span class="kpi-detail">${card.detail}</span>
          <span class="kpi-unit">${card.unit}</span>
        </div>
      `;
      grid.appendChild(div);
    }
  } catch (e) { console.error("KPI load failed:", e); }
}

async function loadExecutiveSummary() {
  try {
    const data = await fetchJSON("/api/executive-summary");
    document.getElementById("exec-latest-month").textContent = `Latest month ${data.latest_month.slice(0, 7)}`;

    updateSnapshot("executive_summary", {
      latest_month: data.latest_month,
      headline_cards: data.headline_cards.map(c => ({label: c.label, value: c.value, rag: c.rag})),
      worsening_countries: (data.worsening_countries || []).map(r => ({
        country: r.country, current_gap: r.current_gap, gap_delta: r.gap_delta,
      })).slice(0, 5),
    });

    const validation = data.validation || {};
    const badge = document.getElementById("validation-badge");
    if (validation.valid) {
      badge.innerHTML = `Validation <span class="status-inline ok">OK</span>`;
    } else {
      badge.innerHTML = `Validation <span class="status-inline bad">Issues</span>`;
    }

    const signalGrid = document.getElementById("exec-signal-grid");
    signalGrid.innerHTML = data.headline_cards.map(card => `
      <div class="signal-card rag-${card.rag}" onclick="sendSuggestion(null, '${escapeJs(`Explain ${card.label.toLowerCase()} — currently ${card.value} (${card.rag}). ${card.detail}`)}')">
        <div class="kpi-row-top">
          <span class="signal-label">${card.label}</span>
          <span class="signal-value ${card.rag}">${card.value}</span>
        </div>
        <div class="kpi-row-bot">
          <span class="signal-detail">${card.detail}</span>
        </div>
      </div>
    `).join("");

    const trendBody = document.getElementById("trend-watch-body");
    trendBody.innerHTML = (data.worsening_countries.length ? data.worsening_countries : data.worst_countries)
      .map(row => `
        <tr>
          <td>${row.country}</td>
          <td>${row.previous_gap !== undefined ? formatSigned(row.previous_gap) : "—"}</td>
          <td>${formatSigned(row.current_gap !== undefined ? row.current_gap : row.enrollment_gap_cumulative)}</td>
          <td style="color:var(--red)">${row.gap_delta !== undefined ? formatSigned(row.gap_delta) : "—"}</td>
          <td><span class="rag-pill ${row.country_risk_status}">${row.country_risk_status}</span></td>
        </tr>
      `).join("");

    const riskBody = document.getElementById("risk-watch-body");
    riskBody.innerHTML = data.highest_risk_sites.map(row => `
      <tr>
        <td style="font-family:monospace;font-size:10px">${row.site_id}</td>
        <td>${row.country}</td>
        <td style="color:${row.enrollment_gap < 0 ? "var(--red)" : "var(--green)"}">${formatSigned(row.enrollment_gap)}</td>
        <td>${row.open_queries}</td>
        <td>${row.median_query_age_days}d</td>
      </tr>
    `).join("");
  } catch (e) {
    console.error("Executive summary failed:", e);
    document.getElementById("exec-signal-grid").innerHTML =
      Array.from({ length: 4 }, () => `
        <div class="signal-card rag-Red">
          <div class="kpi-row-top">
            <span class="signal-label">Unavailable</span>
            <span class="signal-value Red">—</span>
          </div>
          <div class="kpi-row-bot">
            <span class="signal-detail">Executive summary endpoint unavailable. Restart the server.</span>
          </div>
        </div>
      `).join("");
    document.getElementById("trend-watch-body").innerHTML =
      `<tr><td colspan="5" style="color:var(--red);text-align:center;padding:18px">Executive summary endpoint unavailable. Restart the server.</td></tr>`;
    document.getElementById("risk-watch-body").innerHTML =
      `<tr><td colspan="5" style="color:var(--red);text-align:center;padding:18px">Risk watch unavailable. Check /api/executive-summary.</td></tr>`;
    document.getElementById("validation-badge").innerHTML = `<span class="status-inline bad">Endpoint error</span>`;
  }
}

async function loadEnrollmentTrend() {
  try {
    const data   = await fetchJSON("/api/enrollment/trend");
    const months = data.months.map(m => m.slice(0, 7));

    const latestPlanned = data.totals.planned[data.totals.planned.length - 1] || 0;
    const latestActual  = data.totals.actual[data.totals.actual.length - 1] || 0;
    updateSnapshot("enrollment_trend", {
      latest_month:  data.months[data.months.length - 1] || "",
      total_planned: latestPlanned,
      total_actual:  latestActual,
      total_gap:     latestActual - latestPlanned,
      months_count:  data.months.length,
    });

    const enrollCanvas = document.getElementById("enrollment-chart");
    const enrollCtx    = enrollCanvas.getContext("2d");

    const isLightTheme = getCurrentTheme() === "light";
    const planAlpha0   = isLightTheme ? 0.22 : 0.38;
    const actAlpha0    = isLightTheme ? 0.18 : 0.32;

    const gradPlanned = enrollCtx.createLinearGradient(0, 0, 0, 300);
    gradPlanned.addColorStop(0, `rgba(124, 92, 252, ${planAlpha0})`);
    gradPlanned.addColorStop(1, "rgba(124, 92, 252, 0.01)");

    const gradActual = enrollCtx.createLinearGradient(0, 0, 0, 300);
    gradActual.addColorStop(0, `rgba(6, 182, 212, ${actAlpha0})`);
    gradActual.addColorStop(1, "rgba(6, 182, 212, 0.01)");

    if (enrollmentChart) enrollmentChart.destroy();
    enrollmentChart = new Chart(enrollCtx, {
      type: "line",
      data: {
        labels: months,
        datasets: [
          {
            label: "Planned", data: data.totals.planned,
            borderColor: "#7c5cfc", backgroundColor: gradPlanned,
            borderWidth: 2.5, pointRadius: 4, pointHoverRadius: 6,
            tension: 0.4, fill: true,
          },
          {
            label: "Actual", data: data.totals.actual,
            borderColor: "#06b6d4", backgroundColor: gradActual,
            borderWidth: 2.5, pointRadius: 4, pointHoverRadius: 6,
            tension: 0.4, fill: true,
          },
        ],
      },
      options: {
        responsive: true, maintainAspectRatio: false,
        plugins: {
          legend: { position: "top", labels: { boxWidth: 10, padding: 12, color: "#64748b" } },
          tooltip: {
            callbacks: {
              afterBody: (items) => {
                const i   = items[0].dataIndex;
                const gap = data.totals.actual[i] - data.totals.planned[i];
                return [`Gap: ${gap >= 0 ? "+" : ""}${gap}`];
              },
            },
          },
        },
        scales: {
          x: { grid: { color: isLightTheme ? "#e2e8f0" : "#1c2138" }, ticks: { color: "#64748b" } },
          y: { grid: { color: isLightTheme ? "#e2e8f0" : "#1c2138" }, beginAtZero: true, ticks: { color: "#64748b" } },
        },
      },
    });
  } catch (e) { console.error("Enrollment trend failed:", e); }
}

async function loadQueryAging() {
  try {
    const data     = await fetchJSON("/api/queries/aging");
    const top10    = data.by_country.slice(0, 10);
    const counts   = top10.map(r => r.open_count);

    updateSnapshot("query_aging", {
      by_country: top10.map(r => ({country: r.country, open_count: r.open_count, avg_age: r.avg_age})),
      total_by_bucket: data.by_bucket,
    });

    if (queryChart) queryChart.destroy();
    queryChart = new Chart(
      document.getElementById("query-chart").getContext("2d"), {
        type: "bar",
        data: {
          labels: top10.map(r => r.country),
          datasets: [{
            label: "Open Queries", data: counts,
            backgroundColor: counts.map(c => c > 30 ? "#f43f5e66" : c > 15 ? "#f59e0b88" : "#10b98155"),
            borderColor:     counts.map(c => c > 30 ? "#f43f5e"   : c > 15 ? "#f59e0b"   : "#10b981"),
            borderWidth: 1, borderRadius: 4,
          }],
        },
        options: {
          indexAxis: "y", responsive: true, maintainAspectRatio: false,
          plugins: { legend: { display: false } },
          scales: {
            x: { grid: { color: "#1c2138" }, beginAtZero: true },
            y: { grid: { display: false } },
          },
        },
      }
    );
  } catch (e) { console.error("Query aging failed:", e); }
}

async function loadSites() {
  try {
    const data  = await fetchJSON("/api/sites");
    const tbody = document.getElementById("sites-table-body");
    const s     = data.risk_summary;

    updateSnapshot("sites", {
      risk_summary: s,
      total_sites: data.data.length,
      top_risk_sites: data.data.filter(r => r.site_risk_status === "Red").slice(0, 5)
        .map(r => ({site_id: r.site_id, country: r.country, reason: r.site_risk_reason})),
    });

    document.getElementById("site-counts").innerHTML =
      `<span style="color:var(--red)">●</span> ${s.Red} Red &nbsp;` +
      `<span style="color:var(--yellow)">●</span> ${s.Yellow} Yellow &nbsp;` +
      `<span style="color:var(--green)">●</span> ${s.Green} Green`;

    tbody.innerHTML = data.data.map(site => `
      <tr>
        <td style="font-family:monospace;font-size:10px">${site.site_id}</td>
        <td>${site.country}</td>
        <td style="color:var(--muted)">${site.region}</td>
        <td style="color:${site.activation_delay_days >= 21 ? "var(--red)" : site.activation_delay_days >= 10 ? "var(--yellow)" : "var(--muted)"}">
          ${site.activation_delay_days >= 0 ? "+" : ""}${site.activation_delay_days}d
        </td>
        <td><span class="rag-pill ${site.site_risk_status}">${site.site_risk_status}</span></td>
        <td style="color:var(--muted);font-size:10px">${site.site_risk_reason}</td>
      </tr>
    `).join("");
  } catch (e) { console.error("Sites load failed:", e); }
}

async function loadScreenFailures() {
  try {
    const data = await fetchJSON("/api/screen-failures");
    const top  = data.data.slice(0, 10);

    updateSnapshot("screen_failures", {
      overall_rate_pct: data.overall_rate_pct,
      total_screened: data.total_screened,
      total_failed: data.total_failed,
      top_countries: top.map(r => ({country: r.country, rate: r.failure_rate_pct, rag: r.rag_status})),
    });

    if (sfrChart) sfrChart.destroy();
    sfrChart = new Chart(
      document.getElementById("sfr-chart").getContext("2d"), {
        type: "bar",
        data: {
          labels: top.map(r => r.country),
          datasets: [{
            label: "Screen Failure %", data: top.map(r => r.failure_rate_pct),
            backgroundColor: top.map(r => r.failure_rate_pct > 18 ? "#f43f5e66" : r.failure_rate_pct >= 12 ? "#f59e0b88" : "#10b98155"),
            borderColor:     top.map(r => r.failure_rate_pct > 18 ? "#f43f5e"   : r.failure_rate_pct >= 12 ? "#f59e0b"   : "#10b981"),
            borderWidth: 1, borderRadius: 4,
          }],
        },
        options: {
          indexAxis: "y", responsive: true, maintainAspectRatio: false,
          plugins: {
            legend: { display: false },
            tooltip: {
              callbacks: {
                label: (ctx) => {
                  const r = top[ctx.dataIndex];
                  return ` ${ctx.parsed.x}%  (${r.screen_failures}/${r.total_screened})`;
                },
              },
            },
          },
          scales: {
            x: { grid: { color: "#1c2138" }, beginAtZero: true, max: 40 },
            y: { grid: { display: false } },
          },
        },
      }
    );
  } catch (e) { console.error("SFR chart failed:", e); }
}

async function loadMilestones() {
  try {
    const data = await fetchJSON("/api/milestones");
    const statusRows = data.status_summary || [];
    const delayed = data.delayed || [];

    updateSnapshot("milestones", {
      status_summary: statusRows,
      delayed_count: delayed.length,
      delayed: delayed.slice(0, 5).map(r => ({name: r.milestone_name, delay_days: r.delay_days, status: r.status})),
    });

    if (milestoneChart) milestoneChart.destroy();
    milestoneChart = new Chart(
      document.getElementById("milestone-chart").getContext("2d"), {
        type: "doughnut",
        data: {
          labels: statusRows.map(r => r.status),
          datasets: [{
            data: statusRows.map(r => r.count),
            backgroundColor: ["#10b98155", "#f59e0b88", "#f43f5e66", "#7c5cfc55"],
            borderColor: ["#10b981", "#f59e0b", "#f43f5e", "#7c5cfc"],
            borderWidth: 1,
          }],
        },
        options: {
          responsive: true, maintainAspectRatio: false,
          plugins: { legend: { position: "bottom" } },
        },
      }
    );

    document.getElementById("milestone-delayed-list").innerHTML = (delayed.length ? delayed : data.upcoming)
      .map(row => `
        <div class="detail-item">
          <strong>${row.milestone_name}</strong>
          <span class="status-inline ${row.delay_days > 0 ? "bad" : "warn"}">${row.status}</span>
          <small>${row.milestone_type} · planned ${row.planned_date || "—"} · delay ${formatSigned(row.delay_days || 0)}d</small>
        </div>
      `).join("");
  } catch (e) {
    console.error("Milestones failed:", e);
    document.getElementById("milestone-delayed-list").innerHTML =
      `<div class="detail-item"><strong>Milestone panel unavailable</strong><small>Check the running server and /api/milestones endpoint.</small></div>`;
  }
}

async function loadRegulatory() {
  try {
    const data = await fetchJSON("/api/regulatory");
    const top = data.countries.slice(0, 8);

    updateSnapshot("regulatory", {
      delayed_countries: data.countries.filter(r => r.delayed_milestones > 0)
        .map(r => ({country: r.country, delayed: r.delayed_milestones, max_delay: r.max_delay_days})).slice(0, 5),
    });

    if (regulatoryChart) regulatoryChart.destroy();
    regulatoryChart = new Chart(
      document.getElementById("regulatory-chart").getContext("2d"), {
        type: "bar",
        data: {
          labels: top.map(r => r.country),
          datasets: [{
            label: "Delayed Milestones",
            data: top.map(r => r.delayed_milestones),
            backgroundColor: top.map(r => r.delayed_milestones > 0 ? "#f43f5e66" : "#10b98155"),
            borderColor: top.map(r => r.delayed_milestones > 0 ? "#f43f5e" : "#10b981"),
            borderWidth: 1,
            borderRadius: 4,
          }],
        },
        options: {
          responsive: true, maintainAspectRatio: false,
          plugins: { legend: { display: false } },
          scales: {
            x: { grid: { color: "#1c2138" } },
            y: { beginAtZero: true, grid: { color: "#1c2138" } },
          },
        },
      }
    );

    document.getElementById("regulatory-delay-list").innerHTML = data.delayed_items.slice(0, 5).map(row => `
      <div class="detail-item">
        <strong>${row.country}</strong> · ${row.milestone_name}
        <small>${row.status} · delay ${formatSigned(row.delay_days)}d</small>
      </div>
    `).join("") || `<div class="detail-item"><strong>No delayed regulatory items</strong><small>All current regulatory milestones are on or ahead of plan.</small></div>`;
  } catch (e) {
    console.error("Regulatory failed:", e);
    document.getElementById("regulatory-delay-list").innerHTML =
      `<div class="detail-item"><strong>Regulatory panel unavailable</strong><small>Check the running server and /api/regulatory endpoint.</small></div>`;
  }
}

async function loadStartup() {
  try {
    const data = await fetchJSON("/api/startup");
    const top = data.averages_by_country.slice(0, 8);

    updateSnapshot("startup", {
      averages_by_country: top.map(r => ({country: r.country, avg_days: r.avg_days})),
      longest_site: data.longest_sites[0] ? {
        site: data.longest_sites[0].site_name, days: data.longest_sites[0].days_selection_to_activation
      } : null,
    });

    if (startupChart) startupChart.destroy();
    startupChart = new Chart(
      document.getElementById("startup-chart").getContext("2d"), {
        type: "bar",
        data: {
          labels: top.map(r => r.country),
          datasets: [{
            label: "Avg Days",
            data: top.map(r => r.avg_days),
            backgroundColor: top.map(r => r.avg_days >= 140 ? "#f43f5e66" : r.avg_days >= 110 ? "#f59e0b88" : "#10b98155"),
            borderColor: top.map(r => r.avg_days >= 140 ? "#f43f5e" : r.avg_days >= 110 ? "#f59e0b" : "#10b981"),
            borderWidth: 1,
            borderRadius: 4,
          }],
        },
        options: {
          indexAxis: "y",
          responsive: true, maintainAspectRatio: false,
          plugins: { legend: { display: false } },
          scales: {
            x: { beginAtZero: true, grid: { color: "#1c2138" } },
            y: { grid: { display: false } },
          },
        },
      }
    );

    document.getElementById("startup-longest-list").innerHTML = data.longest_sites.map(row => `
      <div class="detail-item">
        <strong>${row.site_name}</strong>
        <small>${row.country} · ${row.days_selection_to_activation}d selection→activation · activation delay ${formatSigned(row.activation_delay_days)}d</small>
      </div>
    `).join("");
  } catch (e) {
    console.error("Startup failed:", e);
    document.getElementById("startup-longest-list").innerHTML =
      `<div class="detail-item"><strong>Startup panel unavailable</strong><small>Check the running server and /api/startup endpoint.</small></div>`;
  }
}

async function loadProtocolAndPortfolio() {
  try {
    const [protocol, portfolio, validation] = await Promise.all([
      fetchJSON("/api/protocol"),
      fetchJSON("/api/portfolio"),
      fetchJSON("/api/validation"),
    ]);

    updateSnapshot("protocol_portfolio", {
      current_version: protocol.current_version,
      amendment_count: protocol.amendment_count,
      program: (portfolio.data || {}).program,
      platform: (portfolio.data || {}).platform,
      validation_valid: validation.valid,
    });

    document.getElementById("protocol-history-list").innerHTML = protocol.data.map(row => `
      <div class="detail-item">
        <strong>${row.version_number}</strong>
        <span class="status-inline ${row.version_status === "Current" ? "ok" : "warn"}">${row.version_status}</span>
        <small>Version date ${row.version_date} · amendment ${row.amendment_number}</small>
      </div>
    `).join("");

    const p = portfolio.data || {};
    const milestones = portfolio.participant_milestones || [];
    const validClass = validation.valid ? "ok" : "bad";
    const validText = validation.valid ? "Healthy" : "Issues";

    document.getElementById("portfolio-facts").innerHTML = `
      <div class="fact-box">
        <div class="label">Program</div>
        <div class="value">${p.program || "—"}</div>
        <div class="sub">${p.program_name || ""}</div>
      </div>
      <div class="fact-box">
        <div class="label">Platform</div>
        <div class="value">${p.platform || "—"}</div>
        <div class="sub">${p.performing_trials || 0} performing trial(s)</div>
      </div>
      <div class="fact-box">
        <div class="label">Participant Milestones</div>
        <div class="value">${milestones.length}</div>
        <div class="sub">${milestones.slice(0, 2).map(m => m.milestone_name).join(" · ") || "No milestones"}</div>
      </div>
      <div class="fact-box">
        <div class="label">Validation</div>
        <div class="value">${validation.checked_tables || 0}</div>
        <div class="sub"><span class="status-inline ${validClass}">${validText}</span> · ${validation.checked_metrics || 0} metrics checked</div>
      </div>
    `;
  } catch (e) {
    console.error("Protocol/portfolio failed:", e);
    document.getElementById("protocol-history-list").innerHTML =
      `<div class="detail-item"><strong>Protocol/portfolio panel unavailable</strong><small>Check the running server and the expanded v1 endpoints.</small></div>`;
    document.getElementById("portfolio-facts").innerHTML = `
      <div class="fact-box">
        <div class="label">Status</div>
        <div class="value">Error</div>
        <div class="sub">Protocol/portfolio endpoints unavailable.</div>
      </div>
    `;
  }
}

// ── Provider info line (in chat header) ───────────────────────────────────

async function loadProviderInfo() {
  const s = getActiveSettings();
  if (s.provider || s.api_key) {
    const prov  = s.provider || "anthropic";
    const model = s.model || PROVIDER_DEFAULTS[prov] || "";
    updateProviderLine(prov, model);
    return;
  }
  try {
    const data = await fetchJSON("/api/provider");
    const a = data.active;
    updateProviderLine(a.provider, a.model);
  } catch (e) { /* non-fatal */ }
}

function updateProviderLine(provider, model) {
  const el = document.getElementById("provider-line");
  if (!el) return;
  el.textContent = "I answer questions using pre-approved database queries only — every response cites the source table, filters applied, and data refresh timestamp.";
}

// ══════════════════════════════════════════════════════════════════════════
// CHAT
// ══════════════════════════════════════════════════════════════════════════

function sendSuggestion(el, text) {
  const q = text || (el && el.textContent);
  if (!q) return;
  document.getElementById("chat-input").value = q;
  sendMessage();
}

function handleKey(e) {
  if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sendMessage(); }
}

async function sendMessage() {
  const input   = document.getElementById("chat-input");
  const sendBtn = document.getElementById("send-btn");
  const text    = input.value.trim();
  if (!text) return;

  const settings = getActiveSettings();
  if (!settings.api_key) {
    appendMessage("assistant",
      "⚙ No API key configured. Click the ⚙ button in the header to enter your API key.",
      [], "", "", []);
    return;
  }

  sendBtn.disabled = true;
  input.value = "";

  chatHistory.push({ role: "user", content: text });
  appendMessage("user", text, [], "", "", []);
  showTyping(true);

  try {
    const res = await fetch(`${API}/api/chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        messages:          chatHistory,
        api_key:           settings.api_key  || undefined,
        provider:          settings.provider || undefined,
        model:             settings.model    || undefined,
        session_id:        getOrCreateSessionId(),
        dashboard_context: buildDashboardContext() || undefined,
      }),
    });

    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || `HTTP ${res.status}`);
    }

    const data = await res.json();
    chatHistory.push({ role: "assistant", content: data.response });
    appendMessage("assistant", data.response, data.tool_calls || [], data.provider, data.model, data.evidence || []);

  } catch (e) {
    appendMessage("assistant", `⚠ Error: ${e.message}`, [], "", "", []);
  } finally {
    showTyping(false);
    sendBtn.disabled = false;
  }
}

function appendMessage(role, text, toolCalls, provider, model, evidence) {
  const container = document.getElementById("chat-messages");
  const div = document.createElement("div");
  div.className = `msg ${role}`;

  const roleLabel = document.createElement("span");
  roleLabel.className = "msg-role";
  roleLabel.textContent = role === "user" ? "You" : "Assistant";

  const bubble = document.createElement("div");
  bubble.className = "msg-bubble";
  if (role === "assistant" && typeof marked !== "undefined" && typeof DOMPurify !== "undefined") {
    bubble.innerHTML = DOMPurify.sanitize(marked.parse(text || ""));
  } else {
    bubble.textContent = text || "";
  }

  div.appendChild(roleLabel);
  div.appendChild(bubble);

  // Structured evidence citation block (replaces plain tool chips)
  if (evidence && evidence.length > 0) {
    const evBlock = document.createElement("div");
    evBlock.className = "evidence-block";

    const header = document.createElement("div");
    header.className = "evidence-header";
    header.textContent = "Data provenance";
    evBlock.appendChild(header);

    const items = document.createElement("div");
    items.className = "evidence-items";

    for (const ev of evidence) {
      const item = document.createElement("div");
      item.className = "evidence-item";
      const tables  = (ev.source_tables || []).join(", ") || "—";
      const filters = Object.entries(ev.filters_applied || {})
        .filter(([, v]) => v !== null && v !== undefined)
        .map(([k, v]) => `${k}=${v}`)
        .join(" · ");
      const ts = ev.refresh_timestamp || "";
      item.innerHTML =
        `<span class="ev-tool">${ev.tool}</span>` +
        (ev.kpi && ev.kpi !== ev.tool ? ` · ${ev.kpi}` : "") +
        ` · <span class="ev-tables">${tables}</span>` +
        (filters ? ` · ${filters}` : "") +
        (ts ? ` · <span class="ev-ts">${ts}</span>` : "");
      items.appendChild(item);
    }
    evBlock.appendChild(items);
    div.appendChild(evBlock);

  } else if (toolCalls && toolCalls.length > 0) {
    // Fallback: plain tool chips if no evidence packages (older responses)
    const chips = document.createElement("div");
    chips.className = "tool-calls";
    for (const tc of toolCalls) {
      const chip  = document.createElement("span");
      chip.className = "tool-chip";
      const params = Object.entries(tc.input || {})
        .filter(([, v]) => v !== null && v !== undefined)
        .map(([k, v]) => `${k}=${v}`)
        .join(", ");
      chip.textContent = `⚙ ${tc.tool}(${params})`;
      chip.title = "Pre-approved database query executed";
      chips.appendChild(chip);
    }
    div.appendChild(chips);
  }

  container.appendChild(div);
  container.scrollTop = container.scrollHeight;
}

function showTyping(visible) {
  document.getElementById("typing").className =
    `typing-indicator${visible ? " visible" : ""}`;
}

// ══════════════════════════════════════════════════════════════════════════
// UTILITY
// ══════════════════════════════════════════════════════════════════════════

async function fetchJSON(url) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`HTTP ${res.status}: ${url}`);
  return res.json();
}

function formatSigned(value) {
  return `${value >= 0 ? "+" : ""}${value}`;
}

function escapeJs(text) {
  return String(text).replace(/\\/g, "\\\\").replace(/'/g, "\\'");
}

// ══════════════════════════════════════════════════════════════════════════
// WORLD MAP — choropleth via Plotly
// ══════════════════════════════════════════════════════════════════════════

function setMapMode(mode) {
  currentMapMode = mode;
  const btnRag   = document.getElementById("map-btn-rag");
  const btnSites = document.getElementById("map-btn-sites");
  if (btnRag)   { btnRag.style.borderColor   = mode === "rag"   ? "var(--accent)" : ""; btnRag.style.color   = mode === "rag"   ? "var(--accent)" : ""; }
  if (btnSites) { btnSites.style.borderColor = mode === "sites" ? "var(--accent)" : ""; btnSites.style.color = mode === "sites" ? "var(--accent)" : ""; }
  if (worldMapData) renderWorldMap(worldMapData, mode);
}

function renderWorldMap(data, mode) {
  const countries = data.countries || [];
  if (typeof Plotly === "undefined") {
    const el = document.getElementById("world-map");
    if (el) el.innerHTML = '<div style="color:var(--yellow);padding:24px;text-align:center;font-size:11px">Plotly library not yet loaded — refresh the page</div>';
    return;
  }
  if (!countries.length) return;

  const mapEl  = document.getElementById("world-map");
  const mapW   = mapEl.offsetWidth  || 800;
  const mapH   = Math.round(mapW * 0.46);  // equirectangular full-world ~2.17:1; fill container exactly
  mapEl.style.height = mapH + "px";

  const isoList = countries.map(c => c.iso3).filter(Boolean);
  const ragVal  = { Red: 1, Yellow: 2, Green: 3 };

  let zValues, colorscale;
  if (mode === "rag") {
    zValues     = countries.map(c => ragVal[c.rag] || 2);
    colorscale  = [[0, "#f43f5e"], [0.5, "#f59e0b"], [1, "#10b981"]];
  } else {
    zValues     = countries.map(c => c.site_count || 0);
    colorscale  = [[0, "#1c2540"], [1, "#7c5cfc"]];
  }

  const customdata = countries.map(c => [
    c.country, c.rag, c.enrollment_gap >= 0 ? `+${c.enrollment_gap}` : `${c.enrollment_gap}`,
    c.site_count, c.red_sites, c.yellow_sites, c.green_sites,
  ]);

  const hovertemplate = mode === "rag"
    ? "<b>%{customdata[0]}</b><br>Risk: %{customdata[1]}<br>Enrollment gap: %{customdata[2]}<br>Sites: %{customdata[3]}  (%{customdata[4]}R · %{customdata[5]}Y · %{customdata[6]}G)<extra></extra>"
    : "<b>%{customdata[0]}</b><br>Active sites: %{customdata[3]}<br>Red: %{customdata[4]} · Yellow: %{customdata[5]} · Green: %{customdata[6]}<br>Enrollment gap: %{customdata[2]}<extra></extra>";

  const isLight  = document.documentElement.getAttribute("data-theme") === "light";
  const mapBg    = isLight ? "#f8fafc" : "#0e1220";
  const landCol  = isLight ? "#e2e8f4" : "#1a2240";
  const oceanCol = isLight ? "#d0ddf0" : "#07090f";
  const cntryCol = isLight ? "#c4cede" : "#2a3355";
  const fontCol  = isLight ? "#94a3b8" : "#64748b";

  const layout = {
    paper_bgcolor: mapBg,
    plot_bgcolor:  mapBg,
    width:  mapW,
    height: mapH,
    dragmode: false,
    margin: { t: 0, b: 0, l: 0, r: 0, pad: 0 },
    geo: {
      showframe: false,
      showcoastlines: true, coastlinecolor: cntryCol,
      showland: true,       landcolor:      landCol,
      showocean: true,      oceancolor:     oceanCol,
      showcountries: true,  countrycolor:   cntryCol,
      bgcolor: mapBg,
      projection: { type: "equirectangular" },
      domain: { x: [0, 1], y: [0, 1] },
    },
    font: { color: fontCol, size: 10 },
  };

  Plotly.react("world-map", [{
    type: "choropleth",
    locationmode: "ISO-3",
    locations: isoList,
    z: zValues,
    zmin: mode === "rag" ? 1 : 0,
    zmax: mode === "rag" ? 3 : Math.max(1, ...zValues),
    colorscale,
    showscale: false,
    customdata,
    hovertemplate,
    marker: { line: { color: isLight ? "#e2e8f4" : "#07090f", width: 0.8 } },
  }], layout, {
    displayModeBar: false,
    scrollZoom: false,
    doubleClick: false,
    showTips: false,
  });
}

async function loadWorldMap() {
  try {
    const data = await fetchJSON("/api/map/country-rag");
    worldMapData = data;
    updateSnapshot("world_map", {
      countries: (data.countries || []).map(c => ({
        country: c.country, rag: c.rag, site_count: c.site_count, enrollment_gap: c.enrollment_gap,
      })),
    });
    renderWorldMap(data, currentMapMode);
  } catch (e) {
    console.error("World map failed:", e);
    const el = document.getElementById("world-map");
    if (el) el.innerHTML = '<div style="color:var(--red);padding:24px;text-align:center;font-size:11px">Map unavailable — check /api/map/country-rag</div>';
  }
}

// ══════════════════════════════════════════════════════════════════════════
// SUBJECT PIPELINE — funnel + arm balance
// ══════════════════════════════════════════════════════════════════════════

async function loadSubjectPipeline() {
  try {
    const data = await fetchJSON("/api/subjects/pipeline");
    const { funnel, screen_failure_reasons, arms, age_bands } = data;

    updateSnapshot("subject_pipeline", {
      total_screened: data.total_screened,
      funnel: funnel.map(f => ({ stage: f.stage, count: f.count })),
      arm_balance: arms.map(a => ({ arm: a.arm, count: a.count })),
    });

    const typeColor  = { total: "#7c5cfc55", active: "#10b98155", followup: "#f59e0b88", loss: "#f43f5e66" };
    const typeBorder = { total: "#7c5cfc",   active: "#10b981",   followup: "#f59e0b",   loss: "#f43f5e"   };

    if (funnelChart) funnelChart.destroy();
    funnelChart = new Chart(document.getElementById("funnel-chart").getContext("2d"), {
      type: "bar",
      data: {
        labels: funnel.map(f => f.stage),
        datasets: [{
          label: "Subjects",
          data: funnel.map(f => f.count),
          backgroundColor: funnel.map(f => typeColor[f.type]),
          borderColor:     funnel.map(f => typeBorder[f.type]),
          borderWidth: 1, borderRadius: 4,
        }],
      },
      options: {
        indexAxis: "y", responsive: true, maintainAspectRatio: false,
        plugins: {
          legend: { display: false },
          tooltip: {
            callbacks: {
              label: (ctx) => {
                const n   = ctx.parsed.x;
                const pct = data.total_screened > 0 ? ` (${Math.round(100 * n / data.total_screened)}% of screened)` : "";
                return ` ${n} subjects${pct}`;
              },
            },
          },
        },
        scales: {
          x: { beginAtZero: true, grid: { color: "#1c2138" } },
          y: { grid: { display: false } },
        },
      },
    });

    document.getElementById("sfr-reasons-list").innerHTML = screen_failure_reasons.length
      ? screen_failure_reasons.map(r => `
          <div class="detail-item">
            <strong>${r.reason}</strong>
            <small>${r.count} subject${r.count !== 1 ? "s" : ""} · ${Math.round(100 * r.count / (data.total_screened || 1))}% of screened</small>
          </div>`).join("")
      : '<div class="detail-item"><strong>No screen failure reason data</strong></div>';

    const armColors  = ["#7c5cfc55", "#10b98155", "#f59e0b88"];
    const armBorders = ["#7c5cfc",   "#10b981",   "#f59e0b"];
    const totalArms  = arms.reduce((s, a) => s + a.count, 0);

    if (armChart) armChart.destroy();
    armChart = new Chart(document.getElementById("arm-chart").getContext("2d"), {
      type: "doughnut",
      data: {
        labels: arms.map(a => a.arm),
        datasets: [{
          data: arms.map(a => a.count),
          backgroundColor: armColors.slice(0, arms.length),
          borderColor:     armBorders.slice(0, arms.length),
          borderWidth: 1,
        }],
      },
      options: {
        responsive: true, maintainAspectRatio: false,
        plugins: {
          legend: { position: "bottom", labels: { boxWidth: 10, padding: 8, font: { size: 9 } } },
          tooltip: {
            callbacks: {
              label: (ctx) => {
                const pct = totalArms > 0 ? Math.round(100 * ctx.parsed / totalArms) : 0;
                return ` ${ctx.label}: ${ctx.parsed} (${pct}%)`;
              },
            },
          },
        },
      },
    });

    document.getElementById("arm-details-list").innerHTML =
      arms.map(a => `
        <div class="detail-item">
          <strong>${a.arm}</strong>
          <small>${a.count} subjects · ${totalArms > 0 ? Math.round(100 * a.count / totalArms) : 0}%</small>
        </div>`).join("")
      + (age_bands.length ? `
        <div class="detail-item" style="margin-top:4px">
          <strong>Age distribution</strong>
          <small>${age_bands.map(b => `${b.age_band}: ${b.count}`).join("  ·  ")}</small>
        </div>` : "");

  } catch (e) {
    console.error("Subject pipeline failed:", e);
    document.getElementById("sfr-reasons-list").innerHTML =
      '<div class="detail-item"><strong>Subject pipeline unavailable</strong><small>Check /api/subjects/pipeline</small></div>';
    document.getElementById("arm-details-list").innerHTML =
      '<div class="detail-item"><strong>Arm balance unavailable</strong></div>';
  }
}

// ══════════════════════════════════════════════════════════════════════════
// DEVIATION CATEGORIES — stacked bar by severity
// ══════════════════════════════════════════════════════════════════════════

async function loadDeviationCategories() {
  try {
    const data = await fetchJSON("/api/deviations/categories");
    const cats = data.by_category || [];

    updateSnapshot("deviation_categories", {
      categories: cats.map(c => ({ category: c.category, total: c.total, critical: c.critical, major: c.major })),
    });

    if (deviationCatChart) deviationCatChart.destroy();
    deviationCatChart = new Chart(document.getElementById("deviation-cat-chart").getContext("2d"), {
      type: "bar",
      data: {
        labels: cats.map(c => c.category),
        datasets: [
          { label: "Critical", data: cats.map(c => c.critical), backgroundColor: "#f43f5e66", borderColor: "#f43f5e", borderWidth: 1, borderRadius: 4 },
          { label: "Major",    data: cats.map(c => c.major),    backgroundColor: "#f59e0b88", borderColor: "#f59e0b", borderWidth: 1, borderRadius: 4 },
          { label: "Minor",    data: cats.map(c => c.minor),    backgroundColor: "#7c5cfc55", borderColor: "#7c5cfc", borderWidth: 1, borderRadius: 4 },
        ],
      },
      options: {
        indexAxis: "y", responsive: true, maintainAspectRatio: false,
        plugins: { legend: { position: "top", labels: { boxWidth: 10, padding: 8 } } },
        scales: {
          x: { stacked: true, beginAtZero: true, grid: { color: "#1c2138" } },
          y: { stacked: true, grid: { display: false } },
        },
      },
    });
  } catch (e) { console.error("Deviation categories failed:", e); }
}

// ══════════════════════════════════════════════════════════════════════════
// ENROLLMENT VELOCITY — monthly pace bars + planned line
// ══════════════════════════════════════════════════════════════════════════

async function loadEnrollmentVelocity() {
  try {
    const data    = await fetchJSON("/api/enrollment/velocity");
    const monthly = data.monthly || [];
    const labels  = monthly.map(r => r.month_start.slice(0, 7));
    const actuals = monthly.map(r => r.monthly_actual);
    const planned = monthly.map(r => r.monthly_planned);
    const avgRate = data.avg_planned_rate || 0;

    updateSnapshot("enrollment_velocity", {
      avg_planned_rate: avgRate,
      latest_gap:       data.latest_gap,
      monthly_count:    monthly.length,
    });

    if (velocityChart) velocityChart.destroy();
    velocityChart = new Chart(document.getElementById("velocity-chart").getContext("2d"), {
      type: "bar",
      data: {
        labels,
        datasets: [
          {
            label: "Actual enrolled",
            data: actuals,
            backgroundColor: actuals.map((v, i) => v >= planned[i] ? "#10b98155" : "#f43f5e66"),
            borderColor:     actuals.map((v, i) => v >= planned[i] ? "#10b981"   : "#f43f5e"),
            borderWidth: 1, borderRadius: 3,
          },
          {
            type: "line",
            label: "Planned",
            data: planned,
            borderColor: "#7c5cfc", backgroundColor: "transparent",
            borderWidth: 2, pointRadius: 2, tension: 0.3,
          },
        ],
      },
      options: {
        responsive: true, maintainAspectRatio: false,
        plugins: {
          legend: { position: "top", labels: { boxWidth: 10, padding: 8 } },
          tooltip: {
            callbacks: {
              afterBody: (items) => {
                const i    = items[0].dataIndex;
                const diff = actuals[i] - planned[i];
                return [`Month delta: ${diff >= 0 ? "+" : ""}${diff}`];
              },
            },
          },
        },
        scales: {
          x: { grid: { color: "#1c2138" } },
          y: { beginAtZero: true, grid: { color: "#1c2138" } },
        },
      },
    });
  } catch (e) { console.error("Enrollment velocity failed:", e); }
}
