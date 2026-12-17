const state = {
  family: "broadband",
  chartMode: "compare",
  history: {
    broadband: [],
    iiot: [],
  },
  latestRun: null,
  allCharts: [],
  animData: null,
  animPlaying: false,
  animTime: 0,
  animSpeed: 0.5,
  lastTick: null,
};

const TECH_LABELS = {
  wifi5: "Wi-Fi 5 (802.11ac)",
  wifi6: "Wi-Fi 6 (802.11ax)",
  wifi7: "Wi-Fi 7 (802.11be)",
  lte: "4G LTE",
  nr5g: "5G NR (5G-LENA)",
  zigbee: "Zigbee PRO",
  sixlowpan: "6LoWPAN (IPv6)",
  wirelesshart: "WirelessHART (TDMA+FHSS)",
};

const SHORT_LABELS = {
  wifi5: "Wi-Fi 5",
  wifi6: "Wi-Fi 6",
  wifi7: "Wi-Fi 7",
  lte: "4G LTE",
  nr5g: "5G NR",
  zigbee: "Zigbee PRO",
  sixlowpan: "6LoWPAN",
  wirelesshart: "WirelessHART",
};

const NETANIM_LABELS = {
  "broadband_5gnr_8node.xml": "Broadband — 5G NR (8 UEs + gNB)",
  "broadband_wifi6_8node.xml": "Broadband — Wi-Fi 6 (8 Clients + AP)",
  "iiot_zigbee_12node.xml": "Industrial IoT — Zigbee PRO (12 Sensors)",
  "iiot_wirelesshart_12node.xml": "Industrial IoT — WirelessHART (12 Sensors)",
};

const TAB_TITLES = {
  live: ["Live Simulation Environment", "Live NS-3 Laboratory"],
  topology: ["NS-3 AnimationInterface", "Topology & Packet Flow Player"],
  results: ["Multi-Seed Benchmarks", "Benchmark Charts & CSV Data"],
  methodology: ["Evaluation Framework", "Methodology & Exports"],
};

const CHART_META = {
  "fig1_broadband_density_throughput.png": {
    group: "broadband",
    caption: "Figure 1: Broadband Access (20 MHz Equal Spectrum) — Aggregate Throughput and Spectral Efficiency vs. Client Density",
  },
  "fig2_broadband_delay_jitter.png": {
    group: "broadband",
    caption: "Figure 2: Broadband Access — Mean End-to-End Delay and RFC 3393 Jitter vs. Client Density",
  },
  "fig3_broadband_distance_pathloss.png": {
    group: "broadband",
    caption: "Figure 3: Broadband Access — Throughput and Packet Delivery Ratio (PDR) vs. Distance",
  },
  "fig4_broadband_load_saturation_fairness.png": {
    group: "broadband",
    caption: "Figure 4: Natural-Bandwidth Saturation (Wi-Fi 80 MHz, 5G NR 100 MHz, LTE 20+20 MHz FDD) and Jain's Fairness Index",
  },
  "fig5_iiot_density_rate_pdr.png": {
    group: "iiot",
    caption: "Figure 5: Industrial IoT (Shared 802.15.4 PHY) — PDR vs. Sensor Density and Packet Generation Rate",
  },
  "fig6_iiot_p99_delay_jitter.png": {
    group: "iiot",
    caption: "Figure 6: Industrial IoT — P99 Tail Latency and RFC 3393 Jitter (Determinism) Comparison",
  },
  "fig7_iiot_24ghz_coexistence_energy.png": {
    group: "iiot",
    caption: "Figure 7: Industrial IoT — PDR and Energy per Bit under 2.4 GHz Wi-Fi Channel 1 Interference (802.15.4 Ch. 11–14)",
  },
  "fig8_synthesis_spectral_energy_pareto.png": {
    group: "synthesis",
    caption: "Figure 8: Cross-Class Synthesis — Spectral Efficiency (bps/Hz) vs. Radio Energy per Bit (µJ/bit)",
  },
};

document.addEventListener("DOMContentLoaded", async () => {
  setupNavigation();
  setupControls();
  setupTheme();
  setupModal();
  await checkHealth();
  await loadMeta();
  await loadResultsOverview();
  await loadNetAnimList();
});

function setupNavigation() {
  const topbar = document.getElementById("topbar");
  window.addEventListener("scroll", () => {
    topbar.classList.toggle("scrolled", window.scrollY > 8);
  });

  document.querySelectorAll(".nav-item").forEach((btn) => {
    btn.addEventListener("click", () => {
      const tab = btn.dataset.tab;
      document.querySelectorAll(".nav-item").forEach((b) => b.classList.remove("active"));
      document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
      btn.classList.add("active");
      document.getElementById(`tab-${tab}`).classList.add("active");
      const [over, title] = TAB_TITLES[tab] || ["NS-3.45", "Wireless Lab"];
      document.getElementById("topbarOverline").textContent = over;
      document.getElementById("topbarTitle").textContent = title;
      document.getElementById("sidebar").classList.remove("open");
      if (tab === "topology") drawAnimFrame();
    });
  });

  document.querySelectorAll(".section-toggle").forEach((toggle) => {
    toggle.addEventListener("click", () => {
      const target = document.getElementById(toggle.dataset.collapse);
      const expanded = toggle.getAttribute("aria-expanded") === "true";
      toggle.setAttribute("aria-expanded", String(!expanded));
      target.classList.toggle("hidden", expanded);
    });
  });

  document.getElementById("mobileMenuBtn").addEventListener("click", () => {
    document.getElementById("sidebar").classList.toggle("open");
  });
}

function setupTheme() {
  const btn = document.getElementById("themeToggleBtn");
  const saved = localStorage.getItem("ember-theme");
  if (saved === "dark") {
    document.documentElement.setAttribute("data-theme", "dark");
    btn.textContent = "Light Mode";
  }
  btn.addEventListener("click", () => {
    const isDark = document.documentElement.getAttribute("data-theme") === "dark";
    if (isDark) {
      document.documentElement.removeAttribute("data-theme");
      localStorage.setItem("ember-theme", "light");
      btn.textContent = "Dark Mode";
    } else {
      document.documentElement.setAttribute("data-theme", "dark");
      localStorage.setItem("ember-theme", "dark");
      btn.textContent = "Light Mode";
    }
    renderActiveLiveChart();
    drawAnimFrame();
  });
}

function setupModal() {
  const modal = document.getElementById("chartModal");
  document.getElementById("modalCloseBtn").addEventListener("click", () => modal.classList.add("hidden"));
  modal.addEventListener("click", (e) => {
    if (e.target === modal) modal.classList.add("hidden");
  });
}

function setupControls() {
  document.querySelectorAll("#familySelector .chip-selectable").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#familySelector .chip-selectable").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.family = btn.dataset.family;
      document.getElementById("broadbandControls").classList.toggle("hidden", state.family !== "broadband");
      document.getElementById("iiotControls").classList.toggle("hidden", state.family !== "iiot");
      updateFamilyLabels();
      renderActiveLiveChart();
    });
  });

  document.querySelectorAll("#chartModeTabs .subtab").forEach((tab) => {
    tab.addEventListener("click", () => {
      document.querySelectorAll("#chartModeTabs .subtab").forEach((t) => t.classList.remove("active"));
      tab.classList.add("active");
      state.chartMode = tab.dataset.mode;
      renderActiveLiveChart();
    });
  });

  document.querySelectorAll("#galleryFilter .chip-selectable").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#galleryFilter .chip-selectable").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      renderChartsGallery(btn.dataset.filter);
    });
  });

  const bindRange = (id, labelId, suffix = "") => {
    const el = document.getElementById(id);
    const lbl = document.getElementById(labelId);
    el.addEventListener("input", () => (lbl.textContent = `${el.value}${suffix}`));
  };
  bindRange("bbNodes", "bbNodesVal", "");
  bindRange("bbDist", "bbDistVal", " m");
  bindRange("bbLoad", "bbLoadVal", " Mbps");
  bindRange("iiotNodes", "iiotNodesVal", "");
  bindRange("iiotRate", "iiotRateVal", " pkt/s");
  bindRange("iiotDist", "iiotDistVal", " m");
  bindRange("iiotPayload", "iiotPayloadVal", " B");

  document.getElementById("runSingleBtn").addEventListener("click", () => runLive(false));
  document.getElementById("runCompareBtn").addEventListener("click", () => runLive(true));
  document.getElementById("clearHistoryBtn").addEventListener("click", () => {
    state.history[state.family] = [];
    state.latestRun = null;
    resetKpis();
    renderActiveLiveChart();
  });

  document.getElementById("tableFamilySelect").addEventListener("change", (e) => loadCsvTable(e.target.value));
  document.getElementById("animFileSelect").addEventListener("change", (e) => loadAnimXml(e.target.value));
  document.getElementById("animSpeedSelect").addEventListener("change", (e) => (state.animSpeed = Number(e.target.value)));
  document.getElementById("animPlayBtn").addEventListener("click", toggleAnimPlay);
  document.getElementById("animResetBtn").addEventListener("click", resetAnim);
  document.getElementById("animScrubber").addEventListener("input", (e) => {
    if (!state.animData) return;
    const ratio = Number(e.target.value) / 1000.0;
    state.animTime = state.animData.minTime + ratio * (state.animData.maxTime - state.animData.minTime);
    drawAnimFrame();
  });
}

function updateFamilyLabels() {
  const isBb = state.family === "broadband";
  document.getElementById("kpiThroughputLabel").textContent = isBb ? "Throughput" : "Goodput";
  document.getElementById("kpiSecondaryLabel").textContent = isBb ? "Jain's Fairness" : "P99 Delay";
  const runs = state.history[state.family];
  if (runs.length > 0) {
    updateKpis(runs[runs.length - 1], state.family);
  } else {
    resetKpis();
  }
}

function resetKpis() {
  ["kpiThroughput", "kpiDelay", "kpiJitter", "kpiPdr", "kpiSecondary", "kpiEnergy"].forEach((id) => {
    document.getElementById(id).textContent = "—";
  });
  document.getElementById("kpiPdrBar").style.width = "0%";
}

async function checkHealth() {
  try {
    const res = await fetch("/api/health");
    const h = await res.json();
    const ok = h.status === "ok" && h.ns3_broadband_ready && h.ns3_iiot_ready;
    document.getElementById("engineStatus").textContent = ok ? "NS-3.45 + 5G-LENA Ready" : "Building NS-3 Binaries";
    document.getElementById("engineDot").style.background = ok ? "var(--success)" : "var(--warning)";
  } catch {
    document.getElementById("engineStatus").textContent = "Connection Error";
    document.getElementById("engineDot").style.background = "var(--error)";
  }
}

async function loadMeta() {
  try {
    const res = await fetch("/api/meta");
    const meta = await res.json();
    const sum = meta.summary || {};
    const seeds = Array.isArray(sum.seeds) ? sum.seeds.join(", ") : "1–5";
    const repoHtml = meta.repository_url
      ? `<div><strong>Repository:</strong> <a href="${meta.repository_url}" target="_blank" rel="noopener noreferrer">${meta.repository_url}</a></div>`
      : "";
    document.getElementById("projectMetaBox").innerHTML = `
      <div><strong>Project:</strong> ${meta.project_name}</div>
      <div><strong>Engine:</strong> ${meta.simulator}</div>
      <div><strong>Standards Modeled:</strong> ${meta.standards_count} (5 Broadband + 3 Industrial IoT)</div>
      <div><strong>RNG Seeds:</strong> <code class="code-inline">${seeds}</code></div>
      <div><strong>Aggregated Rows:</strong> ${sum.broadbandRows || 0} Broadband • ${sum.iiotRows || 0} IIoT</div>
      <div><strong>Last Generated:</strong> ${sum.generatedAt || "—"}</div>
      <div><strong>License:</strong> ${meta.license || "MIT"}</div>
      ${repoHtml}
    `;
  } catch (e) {
    console.warn("Could not load metadata:", e);
  }
}

function buildPayload(compareAll) {
  if (state.family === "broadband") {
    return {
      family: "broadband",
      compare_all: compareAll,
      tech: document.getElementById("bbTech").value,
      n_nodes: Number(document.getElementById("bbNodes").value),
      distance: Number(document.getElementById("bbDist").value),
      offered_load_mbps: Number(document.getElementById("bbLoad").value),
      channel_bw_mhz: Number(document.getElementById("bbBw").value),
      protocol: document.getElementById("bbProto").value,
    };
  }
  return {
    family: "iiot",
    compare_all: compareAll,
    tech: document.getElementById("iiotTech").value,
    n_nodes: Number(document.getElementById("iiotNodes").value),
    distance: Number(document.getElementById("iiotDist").value),
    pkt_rate: Number(document.getElementById("iiotRate").value),
    payload_bytes: Number(document.getElementById("iiotPayload").value),
    interference_dbm: Number(document.getElementById("iiotIntf").value),
  };
}

async function runLive(compareAll) {
  const box = document.getElementById("simProgressBox");
  const statusText = document.getElementById("simStatusText");
  const timerText = document.getElementById("simTimerText");
  const btns = [document.getElementById("runSingleBtn"), document.getElementById("runCompareBtn")];
  btns.forEach((b) => (b.disabled = true));
  box.classList.remove("hidden");

  const startMs = performance.now();
  const timerId = setInterval(() => {
    timerText.textContent = `${((performance.now() - startMs) / 1000).toFixed(1)} s`;
  }, 100);

  statusText.textContent = compareAll
    ? "Running full service-class comparison via NS-3.45 in Docker..."
    : "Running selected wireless standard via NS-3.45 in Docker...";

  try {
    const payload = buildPayload(compareAll);
    const res = await fetch("/api/simulate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Simulation error");

    const runs = data.results || [];
    if (runs.length > 0) {
      if (compareAll) {
        state.history[data.family] = runs;
      } else {
        const r = runs[0];
        const list = state.history[data.family].filter((item) => item.tech !== r.tech);
        list.push(r);
        state.history[data.family] = list;
      }
      state.latestRun = runs[runs.length - 1];
      updateKpis(runs[0], data.family);
      renderActiveLiveChart();
    }
    document.getElementById("ns3Console").textContent = data.console_log || JSON.stringify(runs, null, 2);
  } catch (err) {
    document.getElementById("ns3Console").textContent = "ERROR: " + err.message;
  } finally {
    clearInterval(timerId);
    btns.forEach((b) => (b.disabled = false));
    box.classList.add("hidden");
  }
}

function updateKpis(r, family) {
  const pdr = Math.min(100, Math.max(0, Number(r.pdrPct || 0)));
  document.getElementById("kpiPdr").textContent = `${pdr.toFixed(2)} %`;
  document.getElementById("kpiPdrBar").style.width = `${pdr}%`;
  document.getElementById("kpiDelay").textContent = `${Number(r.meanDelayMs || 0).toFixed(2)} ms`;
  document.getElementById("liveResultOverline").textContent =
    family === "broadband" ? "Broadband Access — Latest Run" : "Industrial IoT — Latest Run";
  document.getElementById("liveResultTitle").textContent = TECH_LABELS[r.tech] || r.tech;

  if (family === "broadband") {
    document.getElementById("kpiThroughputLabel").textContent = "Throughput";
    document.getElementById("kpiSecondaryLabel").textContent = "Jain's Fairness";
    document.getElementById("kpiThroughput").textContent = `${Number(r.throughputMbps || 0).toFixed(2)} Mbps`;
    document.getElementById("kpiJitter").textContent = `${Number(r.meanJitterMs || 0).toFixed(3)} ms`;
    document.getElementById("kpiSecondary").textContent = `J = ${Number(r.jainsFairnessIndex || 0).toFixed(3)}`;
    document.getElementById("kpiEnergy").textContent = `${Number(r.energyPerBitUj || 0).toFixed(3)} µJ/bit`;
  } else {
    document.getElementById("kpiThroughputLabel").textContent = "Goodput";
    document.getElementById("kpiSecondaryLabel").textContent = "P99 Delay";
    document.getElementById("kpiThroughput").textContent = `${Number(r.goodputKbps || 0).toFixed(2)} kbps`;
    document.getElementById("kpiJitter").textContent = `${Number(r.meanJitterMs || 0).toFixed(3)} ms`;
    document.getElementById("kpiSecondary").textContent = `${Number(r.p99DelayMs || 0).toFixed(2)} ms`;
    document.getElementById("kpiEnergy").textContent = `${Number(r.energyPerBitUj || 0).toFixed(2)} µJ/bit`;
  }
}

/* ZERO-DEPENDENCY EMBER STUDIO SVG CHART ENGINE */
function cssVar(name) {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}

function renderActiveLiveChart() {
  const stage = document.getElementById("liveChartStage");
  const tableWrap = document.getElementById("liveRunTableWrap");
  const runs = state.history[state.family] || [];

  if (runs.length === 0) {
    stage.innerHTML = `<div class="empty-chart"><p>No live simulation has been executed yet. Select a wireless standard on the left and click <strong>Run Selected Standard</strong> or <strong>Compare All in Class</strong>.</p></div>`;
    tableWrap.classList.add("hidden");
    return;
  }

  renderLiveRunTable(runs, state.family);

  if (state.chartMode === "profile") {
    renderProfileSvg(stage, runs[runs.length - 1], state.family);
  } else {
    renderGroupedBarSvg(stage, runs, state.family);
  }
}

function renderGroupedBarSvg(container, runs, family) {
  const isBb = family === "broadband";
  const W = 680;
  const H = 265;
  const pad = { top: 28, right: 64, bottom: 44, left: 60 };
  const plotW = W - pad.left - pad.right;
  const plotH = H - pad.top - pad.bottom;

  const primVals = runs.map((r) => Number(isBb ? r.throughputMbps : r.pdrPct) || 0);
  const secVals = runs.map((r) => Number(r.meanDelayMs) || 0);

  const maxP = Math.max(isBb ? 10 : 100, ...primVals) * (isBb ? 1.15 : 1.05);
  const maxS = Math.max(1, ...secVals) * 1.18;

  const cText = cssVar("--text-secondary") || "#57534E";
  const cGrid = cssVar("--border") || "#D6D3D1";
  const cPrimary = cssVar("--primary") || "#C2410C";
  const cAccent = cssVar("--accent") || "#F59E0B";

  let gridSvg = "";
  for (let i = 0; i <= 4; i++) {
    const y = pad.top + (plotH * i) / 4;
    const pTick = (maxP * (4 - i)) / 4;
    const sTick = (maxS * (4 - i)) / 4;
    gridSvg += `<line x1="${pad.left}" y1="${y}" x2="${W - pad.right}" y2="${y}" stroke="${cGrid}" stroke-dasharray="3 3" stroke-width="1"/>`;
    gridSvg += `<text x="${pad.left - 8}" y="${y + 4}" text-anchor="end" font-size="11" fill="${cPrimary}" font-family="Fira Code, monospace">${pTick.toFixed(0)}</text>`;
    gridSvg += `<text x="${W - pad.right + 8}" y="${y + 4}" text-anchor="start" font-size="11" fill="${cText}" font-family="Fira Code, monospace">${sTick.toFixed(1)}</text>`;
  }

  const groupW = plotW / runs.length;
  const barW = Math.min(34, Math.max(16, groupW * 0.28));
  const gap = 8;

  let barsSvg = "";
  runs.forEach((r, idx) => {
    const cx = pad.left + groupW * idx + groupW / 2;
    const pVal = primVals[idx];
    const sVal = secVals[idx];
    const pH = Math.max(2, (pVal / maxP) * plotH);
    const sH = Math.max(2, (sVal / maxS) * plotH);
    const pY = pad.top + plotH - pH;
    const sY = pad.top + plotH - sH;

    barsSvg += `
      <rect x="${cx - barW - gap / 2}" y="${pY}" width="${barW}" height="${pH}" rx="4" fill="${cPrimary}">
        <title>${TECH_LABELS[r.tech] || r.tech}: ${pVal.toFixed(2)} ${isBb ? "Mbps" : "%"}</title>
      </rect>
      <text x="${cx - barW / 2 - gap / 2}" y="${pY - 6}" text-anchor="middle" font-size="11" font-weight="600" fill="${cPrimary}" font-family="Fira Code, monospace">${pVal.toFixed(1)}</text>

      <rect x="${cx + gap / 2}" y="${sY}" width="${barW}" height="${sH}" rx="4" fill="${cAccent}">
        <title>${TECH_LABELS[r.tech] || r.tech}: ${sVal.toFixed(2)} ms</title>
      </rect>
      <text x="${cx + barW / 2 + gap / 2}" y="${sY - 6}" text-anchor="middle" font-size="11" font-weight="600" fill="${cText}" font-family="Fira Code, monospace">${sVal.toFixed(1)}</text>

      <text x="${cx}" y="${H - 14}" text-anchor="middle" font-size="12" font-weight="600" fill="${cText}" font-family="Source Sans 3, sans-serif">${SHORT_LABELS[r.tech] || r.tech}</text>
    `;
  });

  const leftAxisLabel = isBb ? "Throughput (Mbps)" : "PDR (%)";
  container.innerHTML = `
    <svg class="svg-chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="Live NS-3 comparison chart">
      ${gridSvg}
      <line x1="${pad.left}" y1="${pad.top + plotH}" x2="${W - pad.right}" y2="${pad.top + plotH}" stroke="${cText}" stroke-width="1.2"/>
      ${barsSvg}
      <text x="${pad.left}" y="14" font-size="11" font-weight="600" fill="${cPrimary}" font-family="Source Sans 3, sans-serif">${leftAxisLabel}</text>
      <text x="${W - pad.right}" y="14" text-anchor="end" font-size="11" font-weight="600" fill="${cText}" font-family="Source Sans 3, sans-serif">Mean Delay (ms)</text>
    </svg>
    <div class="chart-legend">
      <span class="legend-item"><i class="legend-swatch" style="background:${cPrimary}"></i>${leftAxisLabel}</span>
      <span class="legend-item"><i class="legend-swatch" style="background:${cAccent}"></i>Mean End-to-End Delay (ms)</span>
      <span class="legend-item" style="margin-left:auto;">Running standards individually automatically accumulates them side-by-side here.</span>
    </div>
  `;
}

function renderProfileSvg(container, r, family) {
  const isBb = family === "broadband";
  const items = isBb
    ? [
        { label: "Achieved Throughput", value: `${Number(r.throughputMbps).toFixed(2)} Mbps`, pct: Math.min(100, (Number(r.throughputMbps) / Math.max(1, Number(r.offeredLoadMbps))) * 100), color: "var(--primary)" },
        { label: "Packet Delivery Ratio (PDR)", value: `${Number(r.pdrPct).toFixed(2)} %`, pct: Math.min(100, Number(r.pdrPct)), color: "var(--success)" },
        { label: "Jain's Fairness Index (J)", value: `${Number(r.jainsFairnessIndex).toFixed(3)}`, pct: Math.min(100, Number(r.jainsFairnessIndex) * 100), color: "var(--accent)" },
        { label: "Spectral Efficiency", value: `${Number(r.spectralEfficiencyBpsHz).toFixed(3)} bps/Hz`, pct: Math.min(100, (Number(r.spectralEfficiencyBpsHz) / 5.0) * 100), color: "var(--primary-hover)" },
        { label: "Mean / P95 Delay", value: `${Number(r.meanDelayMs).toFixed(2)} / ${Number(r.p95DelayMs).toFixed(2)} ms`, pct: Math.min(100, (Number(r.meanDelayMs) / Math.max(20, Number(r.p95DelayMs) || 50)) * 100), color: "var(--neutral)" },
      ]
    : [
        { label: "Packet Delivery Ratio (PDR)", value: `${Number(r.pdrPct).toFixed(2)} %`, pct: Math.min(100, Number(r.pdrPct)), color: "var(--primary)" },
        { label: "Effective Goodput", value: `${Number(r.goodputKbps).toFixed(2)} kbps`, pct: Math.min(100, (Number(r.goodputKbps) / 40.0) * 100), color: "var(--accent)" },
        { label: "Mean / P99 Delay", value: `${Number(r.meanDelayMs).toFixed(2)} / ${Number(r.p99DelayMs).toFixed(2)} ms`, pct: Math.min(100, (Number(r.meanDelayMs) / Math.max(20, Number(r.p99DelayMs) || 100)) * 100), color: "var(--neutral)" },
        { label: "RFC 3393 Jitter", value: `${Number(r.meanJitterMs).toFixed(3)} ms`, pct: Math.min(100, (Number(r.meanJitterMs) / 50.0) * 100), color: "var(--warning)" },
        { label: "Energy Efficiency (Lower = Better)", value: `${Number(r.energyPerBitUj).toFixed(2)} µJ/bit`, pct: Math.min(100, Math.max(8, 100 - Number(r.energyPerBitUj))), color: "var(--success)" },
      ];

  container.innerHTML = `
    <div style="display:flex; flex-direction:column; gap:14px;">
      <div style="display:flex; justify-content:space-between; align-items:center;">
        <strong>${TECH_LABELS[r.tech] || r.tech} — Detailed Metric Profile</strong>
        <span class="caption">Wall time: ${r.wallTimeSec || "—"} s</span>
      </div>
      ${items
        .map(
          (it) => `
        <div>
          <div style="display:flex; justify-content:space-between; font-size:13px; margin-bottom:5px;">
            <span>${it.label}</span>
            <span class="code-inline">${it.value}</span>
          </div>
          <div class="progress-track">
            <div class="progress-fill" style="width:${Math.max(2, it.pct).toFixed(1)}%; background:${it.color};"></div>
          </div>
        </div>`
        )
        .join("")}
    </div>
  `;
}

function renderLiveRunTable(runs, family) {
  const wrap = document.getElementById("liveRunTableWrap");
  const thead = document.querySelector("#liveRunTable thead");
  const tbody = document.querySelector("#liveRunTable tbody");
  wrap.classList.remove("hidden");

  if (family === "broadband") {
    thead.innerHTML = `<tr><th>Standard</th><th>BW</th><th>Throughput</th><th>Delay</th><th>Jitter</th><th>PDR</th><th>Jain (J)</th><th>Energy</th></tr>`;
    tbody.innerHTML = runs
      .map(
        (r) => `<tr>
          <td><strong>${SHORT_LABELS[r.tech] || r.tech}</strong></td>
          <td>${r.channelBwMhz} MHz</td>
          <td>${Number(r.throughputMbps).toFixed(2)} Mbps</td>
          <td>${Number(r.meanDelayMs).toFixed(2)} ms</td>
          <td>${Number(r.meanJitterMs).toFixed(3)} ms</td>
          <td>${Number(r.pdrPct).toFixed(2)} %</td>
          <td>${Number(r.jainsFairnessIndex).toFixed(3)}</td>
          <td>${Number(r.energyPerBitUj).toFixed(3)} µJ/bit</td>
        </tr>`
      )
      .join("");
  } else {
    thead.innerHTML = `<tr><th>Protocol</th><th>PDR</th><th>Goodput</th><th>Mean Delay</th><th>P99</th><th>Jitter</th><th>Energy</th></tr>`;
    tbody.innerHTML = runs
      .map(
        (r) => `<tr>
          <td><strong>${SHORT_LABELS[r.tech] || r.tech}</strong></td>
          <td>${Number(r.pdrPct).toFixed(2)} %</td>
          <td>${Number(r.goodputKbps).toFixed(2)} kbps</td>
          <td>${Number(r.meanDelayMs).toFixed(2)} ms</td>
          <td>${Number(r.p99DelayMs).toFixed(2)} ms</td>
          <td>${Number(r.meanJitterMs).toFixed(3)} ms</td>
          <td>${Number(r.energyPerBitUj).toFixed(2)} µJ/bit</td>
        </tr>`
      )
      .join("");
  }
}

/* RESULTS GALLERY & CSV */
async function loadResultsOverview() {
  try {
    const res = await fetch("/api/results");
    const data = await res.json();
    state.allCharts = data.charts || [];
    renderChartsGallery("all");
    await loadCsvTable("broadband");
  } catch (e) {
    console.warn("Failed to load results:", e);
  }
}

function renderChartsGallery(filter) {
  const gallery = document.getElementById("chartsGallery");
  const list = state.allCharts.filter((name) => {
    if (filter === "all") return true;
    const meta = CHART_META[name];
    return meta && meta.group === filter;
  });

  if (list.length === 0) {
    gallery.innerHTML = `<p class="body-muted">No charts found for this filter.</p>`;
    return;
  }

  gallery.innerHTML = list
    .map((name) => {
      const cap = (CHART_META[name] && CHART_META[name].caption) || name;
      const src = `/results/charts/${name}?t=${Date.now()}`;
      return `
        <article class="gallery-card" data-src="${src}" data-cap="${cap.replace(/"/g, "&quot;")}">
          <img src="${src}" alt="${cap}" loading="lazy" />
          <div class="gallery-caption">${cap}</div>
        </article>`;
    })
    .join("");

  gallery.querySelectorAll(".gallery-card").forEach((card) => {
    card.addEventListener("click", () => {
      document.getElementById("modalImg").src = card.dataset.src;
      document.getElementById("modalCaption").textContent = card.dataset.cap;
      document.getElementById("chartModal").classList.remove("hidden");
    });
  });
}

async function loadCsvTable(family) {
  try {
    const res = await fetch(`/api/csv/${family}`);
    const data = await res.json();
    const thead = document.querySelector("#resultsTable thead");
    const tbody = document.querySelector("#resultsTable tbody");
    if (!data.rows || data.rows.length === 0) {
      thead.innerHTML = "";
      tbody.innerHTML = `<tr><td>No data available.</td></tr>`;
      return;
    }
    const preferredCols =
      family === "broadband"
        ? ["experiment", "tech", "nNodes", "distance", "offeredLoadMbps", "channelBwMhz", "throughputMbps", "meanDelayMs", "meanJitterMs", "pdrPct", "jainsFairnessIndex", "spectralEfficiencyBpsHz", "energyPerBitUj"]
        : ["experiment", "tech", "nNodes", "pktRate", "interferenceDbm", "pdrPct", "goodputKbps", "meanDelayMs", "p99DelayMs", "meanJitterMs", "energyPerBitUj"];
    const cols = preferredCols.filter((c) => c in data.rows[0]);
    thead.innerHTML = `<tr>${cols.map((c) => `<th>${c}</th>`).join("")}</tr>`;
    tbody.innerHTML = data.rows
      .map((row) => `<tr>${cols.map((c) => `<td>${row[c]}</td>`).join("")}</tr>`)
      .join("");
  } catch (e) {
    console.warn("CSV table error:", e);
  }
}

/* NETANIM TOPOLOGY & PACKET ANIMATION */
async function loadNetAnimList() {
  try {
    const res = await fetch("/api/netanim/list");
    const data = await res.json();
    const sel = document.getElementById("animFileSelect");
    if (!data.files || data.files.length === 0) {
      sel.innerHTML = `<option value="">No NetAnim XML files found</option>`;
      return;
    }
    sel.innerHTML = data.files
      .map((f) => `<option value="${f}">${NETANIM_LABELS[f] || f}</option>`)
      .join("");
    await loadAnimXml(data.files[0]);
  } catch (e) {
    console.warn("Failed to load NetAnim list:", e);
  }
}

async function loadAnimXml(filename) {
  if (!filename) return;
  document.getElementById("animDownloadLink").href = `/results/netanim/${filename}`;
  const res = await fetch(`/api/netanim/parse/${filename}`);
  state.animData = await res.json();
  state.animTime = state.animData.minTime || 0;
  state.animPlaying = false;
  document.getElementById("animPlayBtn").textContent = "Play";
  document.getElementById("animScrubber").value = "0";
  document.getElementById("animNodesLabel").textContent = (state.animData.nodes || []).length;
  document.getElementById("animPacketsLabel").textContent = (state.animData.packets || []).length;
  drawAnimFrame();
}

function toggleAnimPlay() {
  if (!state.animData) return;
  state.animPlaying = !state.animPlaying;
  document.getElementById("animPlayBtn").textContent = state.animPlaying ? "Pause" : "Play";
  state.lastTick = performance.now();
  if (state.animPlaying) requestAnimationFrame(stepAnim);
}

function resetAnim() {
  if (!state.animData) return;
  state.animPlaying = false;
  document.getElementById("animPlayBtn").textContent = "Play";
  state.animTime = state.animData.minTime || 0;
  document.getElementById("animScrubber").value = "0";
  drawAnimFrame();
}

function stepAnim(now) {
  if (!state.animPlaying || !state.animData) return;
  const dt = (now - state.lastTick) / 1000.0;
  state.lastTick = now;
  const span = Math.max(0.1, state.animData.maxTime - state.animData.minTime);
  state.animTime += dt * state.animSpeed * Math.min(1.5, Math.max(0.25, span / 8));
  if (state.animTime > state.animData.maxTime) {
    state.animTime = state.animData.minTime;
  }
  const ratio = (state.animTime - state.animData.minTime) / span;
  document.getElementById("animScrubber").value = String(Math.round(ratio * 1000));
  drawAnimFrame();
  requestAnimationFrame(stepAnim);
}

function drawAnimFrame() {
  const canvas = document.getElementById("topoCanvas");
  if (!canvas) return;
  const ctx = canvas.getContext("2d");
  const data = state.animData;

  const bg = cssVar("--bg") || "#FAFAF9";
  const border = cssVar("--border") || "#D6D3D1";
  const textPrimary = cssVar("--text-primary") || "#1C1917";
  const textSecondary = cssVar("--text-secondary") || "#57534E";
  const primary = cssVar("--primary") || "#C2410C";
  const accent = cssVar("--accent") || "#F59E0B";

  ctx.fillStyle = bg;
  ctx.fillRect(0, 0, canvas.width, canvas.height);

  // Subtle architectural grid
  ctx.strokeStyle = border;
  ctx.globalAlpha = 0.35;
  ctx.lineWidth = 1;
  for (let gx = 40; gx < canvas.width; gx += 60) {
    ctx.beginPath();
    ctx.moveTo(gx, 0);
    ctx.lineTo(gx, canvas.height);
    ctx.stroke();
  }
  for (let gy = 40; gy < canvas.height; gy += 60) {
    ctx.beginPath();
    ctx.moveTo(0, gy);
    ctx.lineTo(canvas.width, gy);
    ctx.stroke();
  }
  ctx.globalAlpha = 1.0;

  if (!data || !data.nodes || data.nodes.length === 0) return;

  document.getElementById("animTimeLabel").textContent = `${state.animTime.toFixed(3)} s`;

  const xs = data.nodes.map((n) => n.x);
  const ys = data.nodes.map((n) => n.y);
  const minX = Math.min(...xs) - 10;
  const maxX = Math.max(...xs) + 10;
  const minY = Math.min(...ys) - 10;
  const maxY = Math.max(...ys) + 10;
  const spanX = Math.max(maxX - minX, 1);
  const spanY = Math.max(maxY - minY, 1);

  const mapX = (x) => 85 + ((x - minX) / spanX) * (canvas.width - 170);
  const mapY = (y) => 60 + ((y - minY) / spanY) * (canvas.height - 120);

  const nodeMap = {};
  data.nodes.forEach((n) => {
    nodeMap[n.id] = { px: mapX(n.x), py: mapY(n.y), ...n };
  });

  // Coverage rings around central node 0
  if (nodeMap[0]) {
    ctx.strokeStyle = primary;
    ctx.globalAlpha = 0.2;
    ctx.setLineDash([6, 6]);
    [110, 210].forEach((r) => {
      ctx.beginPath();
      ctx.arc(nodeMap[0].px, nodeMap[0].py, r, 0, Math.PI * 2);
      ctx.stroke();
    });
    ctx.setLineDash([]);
    ctx.globalAlpha = 1.0;
  }

  // Active packet transmissions
  const t = state.animTime;
  const windowSec = Math.max(0.06, (data.maxTime - data.minTime) * 0.025);
  (data.packets || []).forEach((p) => {
    if (t >= p.fbTx && t <= p.lbRx + windowSec) {
      const src = nodeMap[p.from];
      const dst = nodeMap[p.to];
      if (!src || !dst) return;
      const denom = Math.max(p.lbRx + windowSec - p.fbTx, 0.01);
      const frac = Math.min(1, Math.max(0, (t - p.fbTx) / denom));

      ctx.strokeStyle = accent;
      ctx.globalAlpha = 0.55;
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.moveTo(src.px, src.py);
      ctx.lineTo(dst.px, dst.py);
      ctx.stroke();
      ctx.globalAlpha = 1.0;

      const mx = src.px + (dst.px - src.px) * frac;
      const my = src.py + (dst.py - src.py) * frac;
      ctx.fillStyle = accent;
      ctx.beginPath();
      ctx.arc(mx, my, 5.5, 0, Math.PI * 2);
      ctx.fill();
      ctx.strokeStyle = primary;
      ctx.lineWidth = 1.2;
      ctx.stroke();
    }
  });

  // Draw nodes
  data.nodes.forEach((n) => {
    const { px, py } = nodeMap[n.id];
    const isCoord = n.id === 0;
    ctx.fillStyle = isCoord ? primary : textSecondary;
    ctx.beginPath();
    ctx.arc(px, py, isCoord ? 12 : 8, 0, Math.PI * 2);
    ctx.fill();
    ctx.strokeStyle = bg;
    ctx.lineWidth = 2.2;
    ctx.stroke();

    ctx.fillStyle = textPrimary;
    ctx.font = '600 12px "Source Sans 3", sans-serif';
    ctx.fillText(n.desc || `N${n.id}`, px + 13, py + 4);
  });
}
