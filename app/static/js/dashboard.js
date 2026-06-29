/**
 * dashboard.js v3.5
 * Dashboard PyAFAR (Adults/Infants)
 * Com lógica condicional para Affect Detection e Glossário
 */

/* global Chart */

// ============================================================================
// ESTADO GLOBAL
// ============================================================================

// Flag global 
const affectDetectionEnabled = window.APP_CONFIG?.affectDetectionEnabled ?? false;

let dashboardData = null;
let videoPlayer = null;
let syncEnabled = true;
let currentJobId = null;
let rafUpdatePending = false;

const charts = {
  timeline: null,
  headPose: null,
  mouthAR: null,
  eyeAR: null,
  occ: new Map(), // key: auNum -> Chart
  int: new Map(), // key: auNum -> Chart
};

// ============================================================================
// GLOSSÁRIO (Modal)
// ============================================================================

// Funções para abrir e fechar o modal de glossário 
function openGlossary() {
    const modal = document.getElementById('glossaryModal');
    if (modal) modal.classList.remove('hidden');
}

function closeGlossary() {
    const modal = document.getElementById('glossaryModal');
    if (modal) modal.classList.add('hidden');
}

// Fechar modal ao clicar fora
document.addEventListener('click', (e) => {
    const modal = document.getElementById('glossaryModal');
    if (e.target === modal) closeGlossary();
});

// ============================================================================
// FEATURE CHECK (AFFECT)
// ============================================================================

function hasAffectiveData() {
  // Verifica tanto a flag global quanto a presença real dos dados
  if (!affectDetectionEnabled) return false;
  const windows = dashboardData?.affective_states?.windows;
  return Array.isArray(windows) && windows.length > 0;
}

function hideEl(id) {
  const el = document.getElementById(id);
  if (el) el.classList.add("hidden");
}

function disableEl(id) {
  const el = document.getElementById(id);
  if (!el) return;
  el.disabled = true;
  el.classList.add("opacity-50", "cursor-not-allowed");
}

function applyAffectiveVisibilityRules() {
  // Se não houver dados afetivos (ou flag desligada), esconda elementos do painel.
  if (hasAffectiveData()) return;

  // IDs mais comuns (se algum não existir, ok)
  hideEl("affectivePanel");
  hideEl("affectiveSection");
  hideEl("affectiveStatesSection");
  hideEl("stateIcon");
  hideEl("stateName");
  hideEl("stateConfidence");
  hideEl("summaryEngagement");
  hideEl("summaryFrustration");
  hideEl("summaryConfusion");
  hideEl("summaryNeutral");

  // Timeline (canvas)
  hideEl("timelineChart");

  // Ocultar botão de download de estados (em vez de desabilitar) 
  const downloadStatesBtn = document.getElementById('downloadStates');
  if (downloadStatesBtn) {
      downloadStatesBtn.classList.add('hidden');
  }
}

// ============================================================================
// METADADOS (PT-BR) DAS AUs
// ============================================================================

const AU_INFO = {
  1: { pt: "Elevação da sobrancelha interna", en: "Inner Brow Raise" },
  2: { pt: "Elevação da sobrancelha externa", en: "Outer Brow Raise" },
  3: { pt: "Tensão no canto interno da sobrancelha", en: "Inner corner Brow Tightener" },
  4: { pt: "Abaixamento da sobrancelha", en: "Brow Lowerer" },
  6: { pt: "Elevação da bochecha", en: "Cheek Raise" },
  7: { pt: "Aperto das pálpebras", en: "Lids Tight" },
  9: { pt: "Enrugamento do nariz", en: "Nose wrinkle" },
  10: { pt: "Elevação do lábio superior", en: "Upper Lip Raiser" },
  12: { pt: "Puxador do canto do lábio (sorriso)", en: "Lip Corner Puller" },
  14: { pt: "Covinhas (dimpler)", en: "Dimpler" },
  15: { pt: "Depressor do canto do lábio", en: "Lip Corner Depressor" },
  17: { pt: "Elevação do queixo", en: "Chin Raiser" },
  20: { pt: "Estiramento do lábio", en: "Lip Stretch" },
  23: { pt: "Tensionamento do lábio", en: "Lip Tightener" },
  24: { pt: "Pressão dos lábios", en: "Lip Presser" },
  28: { pt: "Sucção do lábio", en: "Lip Suck" },
};

function getAUInfo(auNum) {
  return AU_INFO[auNum] || { pt: "Descrição não mapeada", en: `AU ${auNum}` };
}

// ============================================================================
// PLUGIN: LINHA VERTICAL (SINCRONIA COM O VÍDEO)
// ============================================================================

const verticalLinePlugin = {
  id: "verticalLine",
  afterDatasetsDraw(chart) {
    if (!syncEnabled || !videoPlayer || !dashboardData) return;

    const xScale = chart.scales?.x;
    const chartArea = chart.chartArea;
    if (!xScale || !chartArea) return;

    const currentTime = Number(videoPlayer.currentTime || 0);
    const x = xScale.getPixelForValue(currentTime);

    if (!Number.isFinite(x)) return;
    if (x < chartArea.left || x > chartArea.right) return;

    const ctx = chart.ctx;
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(x, chartArea.top);
    ctx.lineTo(x, chartArea.bottom);
    ctx.lineWidth = 2;
    ctx.strokeStyle = "rgba(239, 68, 68, 0.85)";
    ctx.setLineDash([6, 6]);
    ctx.stroke();

    ctx.beginPath();
    ctx.arc(x, chartArea.top, 4, 0, 2 * Math.PI);
    ctx.fillStyle = "rgba(239, 68, 68, 1)";
    ctx.fill();
    ctx.restore();
  },
};

if (typeof Chart !== "undefined") Chart.register(verticalLinePlugin);

// ============================================================================
// INIT
// ============================================================================

document.addEventListener("DOMContentLoaded", async () => {
  const urlParams = new URLSearchParams(window.location.search);
  currentJobId = urlParams.get("job_id");

  if (!currentJobId) {
    showError("Job ID não encontrado na URL. Use: /dashboard?job_id=SEU_ID");
    return;
  }

  await loadDashboardData(currentJobId);
});

// ============================================================================
// LOAD DATA
// ============================================================================

async function loadDashboardData(jobId) {
  try {
    const response = await fetch(`/api/dashboard/${jobId}`);
    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      throw new Error(errorData.error || "Erro ao carregar dados");
    }

    dashboardData = await response.json();

    // Aplique regras de visibilidade do painel afetivo
    applyAffectiveVisibilityRules();

    initializeVideoPlayer();
    initializeCharts();
    setupEventListeners();

    // Summary afetivo só se existir
    if (hasAffectiveData()) updateSummaryStats();

    document.getElementById("loadingScreen")?.classList.add("hidden");
    document.getElementById("dashboardMain")?.classList.remove("hidden");
  } catch (error) {
    showError(error.message || "Erro desconhecido ao carregar dashboard.");
  }
}

// ============================================================================
// VIDEO
// ============================================================================

function initializeVideoPlayer() {
  videoPlayer = document.getElementById("videoPlayer");
  const videoSource = document.getElementById("videoSource");
  if (!videoPlayer || !videoSource) throw new Error("Elementos do player não encontrados (videoPlayer/videoSource).");

  videoSource.src = dashboardData.video_url;
  videoPlayer.load();

  videoPlayer.addEventListener("loadedmetadata", () => {
    setText("totalDuration", formatTime(Number(videoPlayer.duration || 0)));
  });

  videoPlayer.addEventListener("timeupdate", () => {
    const currentTime = Number(videoPlayer.currentTime || 0);
    setText("currentTime", formatTime(currentTime));

    // Só atualiza estado afetivo se a feature estiver efetivamente ativa (há dados)
    if (hasAffectiveData()) {
      const currentState = findStateAtTime(currentTime);
      updateCurrentStateDisplay(currentState);
    }

    requestChartsUpdate();
  });
}

function seekVideoTo(time) {
  if (!videoPlayer) return;
  const t = Number(time);
  if (!Number.isFinite(t)) return;

  const dur = Number(videoPlayer.duration || dashboardData.duration || 0);
  videoPlayer.currentTime = Math.max(0, Math.min(t, dur));
}

// ============================================================================
// ESTADOS AFETIVOS (mantido, mas guardado por hasAffectiveData())
// ============================================================================

function findStateAtTime(time) {
  const windows = dashboardData?.affective_states?.windows;
  if (!Array.isArray(windows) || windows.length === 0) {
    return { dominant_state: "neutral", engagement_score: 0, frustration_score: 0, confusion_score: 0 };
  }
  const state = windows.find((w) => time >= w.time_start && time <= w.time_end);
  return state || { dominant_state: "neutral", engagement_score: 0, frustration_score: 0, confusion_score: 0 };
}

function updateCurrentStateDisplay(state) {
  if (!hasAffectiveData()) return;

  const icons = { engagement: "😊", frustration: "😤", confusion: "🤔", neutral: "😐" };
  const names = { engagement: "Engajamento", frustration: "Frustração", confusion: "Confusão", neutral: "Neutro" };

  const iconEl = document.getElementById("stateIcon");
  if (iconEl) iconEl.textContent = icons[state.dominant_state] || "😐";

  const nameEl = document.getElementById("stateName");
  if (nameEl) nameEl.textContent = names[state.dominant_state] || "Neutro";

  const maxScore = Math.max(state.engagement_score || 0, state.frustration_score || 0, state.confusion_score || 0);
  const confidence = maxScore > 0 ? Math.min(Math.round((maxScore / 5) * 100), 100) : 0;
  setText("stateConfidence", `Confiança: ${confidence}%`);
}

// ============================================================================
// CHARTS (geral)
// ============================================================================

function requestChartsUpdate() {
  if (!syncEnabled) return;
  if (rafUpdatePending) return;

  rafUpdatePending = true;
  window.requestAnimationFrame(() => {
    rafUpdatePending = false;
    for (const c of getAllCharts()) {
      try { c.update("none"); } catch (_) {}
    }
  });
}

function getAllCharts() {
  const out = [];
  if (charts.timeline) out.push(charts.timeline);
  if (charts.headPose) out.push(charts.headPose);
  if (charts.mouthAR) out.push(charts.mouthAR);
  if (charts.eyeAR) out.push(charts.eyeAR);
  for (const c of charts.occ.values()) out.push(c);
  for (const c of charts.int.values()) out.push(c);
  return out;
}

function destroyAllCharts() {
  for (const c of getAllCharts()) {
    try { c.destroy(); } catch (_) {}
  }

  charts.timeline = null;
  charts.headPose = null;
  charts.mouthAR = null;
  charts.eyeAR = null;
  charts.occ.clear();
  charts.int.clear();

  const g1 = document.getElementById("auOccChartsGrid");
  const g2 = document.getElementById("auIntChartsGrid");
  if (g1) g1.innerHTML = "";
  if (g2) g2.innerHTML = "";
}

// ============================================================================
// TIMELINE (afetivo) - só cria se hasAffectiveData()
// ============================================================================

function createTimelineChart() {
  if (!hasAffectiveData()) return;

  const canvas = document.getElementById("timelineChart");
  if (!canvas) return;

  const ctx = canvas.getContext("2d");
  const windows = dashboardData?.affective_states?.windows;

  if (!Array.isArray(windows) || windows.length === 0) return;

  const stateColors = {
    engagement: { bg: "rgba(16, 185, 129, 0.55)", border: "rgba(16, 185, 129, 1)" },
    frustration: { bg: "rgba(239, 68, 68, 0.55)", border: "rgba(239, 68, 68, 1)" },
    confusion: { bg: "rgba(245, 158, 11, 0.55)", border: "rgba(245, 158, 11, 1)" },
    neutral: { bg: "rgba(107, 114, 128, 0.55)", border: "rgba(107, 114, 128, 1)" },
  };

  const timePoints = [];
  const stateData = { engagement: [], frustration: [], confusion: [], neutral: [] };

  windows.forEach((w) => {
    const midTime = (Number(w.time_start) + Number(w.time_end)) / 2;
    timePoints.push(midTime);
    Object.keys(stateData).forEach((s) => {
      stateData[s].push(w.dominant_state === s ? 1 : 0);
    });
  });

  const datasets = Object.keys(stateData).map((state) => ({
    label: state.charAt(0).toUpperCase() + state.slice(1),
    data: timePoints.map((t, i) => ({ x: t, y: stateData[state][i] })),
    backgroundColor: stateColors[state].bg,
    borderColor: stateColors[state].border,
    borderWidth: 2,
    stepped: "before",
    fill: true,
    pointRadius: 0,
    tension: 0,
  }));

  charts.timeline = new Chart(ctx, {
    type: "line",
    data: { datasets },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      interaction: { mode: "nearest", intersect: false },
      scales: {
        x: { type: "linear", title: { display: true, text: "Tempo (segundos)" }, min: 0, max: Number(dashboardData.duration || 0) },
        y: { display: false, min: 0, max: 1, stacked: true },
      },
      onClick: (event, _elements, chart) => {
        const pos = Chart.helpers.getRelativePosition(event, chart);
        seekVideoTo(chart.scales.x.getValueForPixel(pos.x));
      },
      plugins: {
        legend: { position: "bottom", labels: { usePointStyle: true, padding: 15 } },
        tooltip: {
          callbacks: {
            title: (items) => `Tempo: ${formatTime(items?.[0]?.parsed?.x ?? 0)}`,
            label: (item) => (item.parsed.y > 0 ? item.dataset.label : null),
          },
        },
      },
      animation: false,
    },
  });
}

// ============================================================================
// GEOMETRIA
// ============================================================================

function createGeometryCharts() {
  const t = dashboardData?.action_units?.timestamps || [];
  const g = dashboardData?.action_units?.geometry || {};
  const meta = dashboardData?.action_units?.meta || {};

  if (!Array.isArray(t) || t.length === 0) return;

  // Head pose (3 linhas, ylims dinâmico + buffer=1)
  const headCanvas = document.getElementById("chartHeadPose");
  if (headCanvas) {
    const pitch = (g.pitch || new Array(t.length).fill(0)).map(Number);
    const yaw = (g.yaw || new Array(t.length).fill(0)).map(Number);
    const roll = (g.roll || new Array(t.length).fill(0)).map(Number);

    const minVal = Math.min(...pitch, ...yaw, ...roll);
    const maxVal = Math.max(...pitch, ...yaw, ...roll);
    const buffer = Number(meta.head_buffer ?? 1.0);

    charts.headPose = new Chart(headCanvas.getContext("2d"), {
      type: "line",
      data: {
        datasets: [
          { label: "Pitch", data: t.map((x, i) => ({ x, y: pitch[i] })), borderColor: "rgba(59,130,246,1)", borderWidth: 2, pointRadius: 0, tension: 0.2 },
          { label: "Yaw", data: t.map((x, i) => ({ x, y: yaw[i] })), borderColor: "rgba(16,185,129,1)", borderWidth: 2, pointRadius: 0, tension: 0.2 },
          { label: "Roll", data: t.map((x, i) => ({ x, y: roll[i] })), borderColor: "rgba(239,68,68,1)", borderWidth: 2, pointRadius: 0, tension: 0.2 },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: "nearest", intersect: false },
        scales: {
          x: { type: "linear", min: 0, max: Number(dashboardData.duration || t[t.length - 1] || 0), display: false },
          y: { min: minVal - buffer, max: maxVal + buffer },
        },
        onClick: (event, _elements, chart) => {
          const pos = Chart.helpers.getRelativePosition(event, chart);
          seekVideoTo(chart.scales.x.getValueForPixel(pos.x));
        },
        plugins: { legend: { position: "bottom" } },
        animation: false,
      },
    });
  }

  const arScale = Array.isArray(meta.ar_scale) ? meta.ar_scale : [0.4, 1.0];
  charts.mouthAR = createScalarChart("chartMouthAR", t, g.mouth_ar, "Mouth AR", arScale, "rgba(147,51,234,1)");
  charts.eyeAR = createScalarChart("chartEyeAR", t, g.eye_ar, "Eye AR", arScale, "rgba(99,102,241,1)");
}

function createScalarChart(canvasId, t, series, label, ylims, color) {
  const canvas = document.getElementById(canvasId);
  if (!canvas) return null;

  const y = (Array.isArray(series) ? series : new Array(t.length).fill(0)).map(Number);

  return new Chart(canvas.getContext("2d"), {
    type: "line",
    data: {
      datasets: [
        {
          label,
          data: t.map((x, i) => ({ x, y: y[i] })),
          borderColor: color,
          backgroundColor: "rgba(99,102,241,0.12)",
          borderWidth: 2,
          pointRadius: 0,
          tension: 0.2,
          fill: true,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      interaction: { mode: "nearest", intersect: false },
      scales: {
        x: { type: "linear", min: 0, max: Number(dashboardData.duration || t[t.length - 1] || 0), display: false },
        y: { min: Number(ylims[0]), max: Number(ylims[1]) },
      },
      onClick: (event, _elements, chart) => {
        const pos = Chart.helpers.getRelativePosition(event, chart);
        seekVideoTo(chart.scales.x.getValueForPixel(pos.x));
      },
      plugins: { legend: { display: false } },
      animation: false,
    },
  });
}

// ============================================================================
// AUs (OCC / INT)
// ============================================================================

function buildAndCreateAUGroupCharts({ groupKey, mountId, gridId, scaleDefault, style }) {
  const t = dashboardData?.action_units?.timestamps || [];
  if (!Array.isArray(t) || t.length === 0) return;

  const mount = document.getElementById(mountId);
  const grid = document.getElementById(gridId);
  if (!mount || !grid) return;

  mount.innerHTML = "";
  grid.innerHTML = "";

  const meta = dashboardData?.action_units?.meta || {};
  const ylims = (style === "occurrence")
    ? (Array.isArray(meta.occ_scale) ? meta.occ_scale : scaleDefault)
    : (Array.isArray(meta.int_scale) ? meta.int_scale : scaleDefault);

  const auMap = dashboardData?.action_units?.[groupKey] || {};
  const auNums = (dashboardData?.action_units?.[groupKey === "occ" ? "available_aus_occ" : "available_aus_int"] || []).map(Number);

  // dropdown
  const selection = {};
  auNums.forEach((n) => (selection[n] = true));
  buildDropdown(mount, auNums, (sel) => {
    for (const k of Object.keys(sel)) {
      const au = Number(k);
      const card = document.getElementById(`${gridId}-card-au${au}`);
      if (card) card.style.display = sel[au] ? "block" : "none";
    }
    requestChartsUpdate();
  });

  // cards + charts
  auNums.forEach((auNum) => {
    const info = getAUInfo(auNum);
    const series = Array.isArray(auMap[auNum]) ? auMap[auNum] : new Array(t.length).fill(0);

    const card = document.createElement("div");
    card.className = "border rounded-lg p-3";
    card.id = `${gridId}-card-au${auNum}`;

    const title = document.createElement("h3");
    title.className = "text-sm font-medium text-gray-700 mb-2";
    title.textContent = `${style === "occurrence" ? "Occ" : "Int"} AU${auNum} — ${info.pt}`;

    const subtitle = document.createElement("p");
    subtitle.className = "text-xs text-gray-500 leading-snug mb-2";
    subtitle.textContent = info.en;

    const chartBox = document.createElement("div");
    chartBox.style.height = "140px";

    const canvas = document.createElement("canvas");
    canvas.id = `${gridId}-chart-au${auNum}`;
    chartBox.appendChild(canvas);

    card.appendChild(title);
    card.appendChild(subtitle);
    card.appendChild(chartBox);
    grid.appendChild(card);

    const points = t.map((x, i) => ({ x: Number(x), y: Number(series[i] ?? 0) }));

    const isIntensity = style === "intensity";
    const colors = isIntensity
      ? { border: "rgba(99, 102, 241, 1)", bg: "rgba(99, 102, 241, 0.15)" }
      : { border: "rgba(147, 51, 234, 1)", bg: "rgba(147, 51, 234, 0.15)" };

    const datasets = [];

    // baseline y=0 (similar ao renderer-base para Occ)
    if (!isIntensity) {
      datasets.push({
        label: "_baseline",
        data: t.map((x) => ({ x: Number(x), y: 0 })),
        borderColor: "rgba(107,114,128,0.6)",
        borderWidth: 1,
        pointRadius: 0,
        borderDash: [4, 4],
      });
    }

    datasets.push({
      label: `${isIntensity ? "Intensidade" : "Ocorrência"} AU${auNum}`,
      data: points,
      borderColor: colors.border,
      backgroundColor: colors.bg,
      borderWidth: 2,
      pointRadius: 0,
      tension: 0.2,
      fill: true,
    });

    const chart = new Chart(canvas.getContext("2d"), {
      type: "line",
      data: { datasets },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: "nearest", intersect: false },
        scales: {
          x: { type: "linear", min: 0, max: Number(dashboardData.duration || t[t.length - 1] || 0), display: false },
          y: { min: Number(ylims[0]), max: Number(ylims[1]) },
        },
        onClick: (event, _elements, chart) => {
          const pos = Chart.helpers.getRelativePosition(event, chart);
          seekVideoTo(chart.scales.x.getValueForPixel(pos.x));
        },
        plugins: {
          legend: { display: false },
          tooltip: {
            callbacks: {
              title: (items) => `Tempo: ${formatTime(items?.[0]?.parsed?.x ?? 0)}`,
              label: (item) => {
                if (item.dataset.label === "_baseline") return null;
                const v = Number(item.parsed.y || 0);
                return `${isIntensity ? "Intensidade" : "Ocorrência"}: ${v.toFixed(4)} | ${info.pt}`;
              },
            },
          },
        },
        animation: false,
      },
    });

    if (isIntensity) charts.int.set(auNum, chart);
    else charts.occ.set(auNum, chart);
  });

  // aplica default (tudo visível)
  for (const auNum of auNums) {
    const card = document.getElementById(`${gridId}-card-au${auNum}`);
    if (card) card.style.display = "block";
  }
}

// ============================================================================
// DROPDOWN genérico
// ============================================================================

function buildDropdown(mountEl, auNums, onChange) {
  const wrapper = document.createElement("div");
  wrapper.className = "relative";

  const btn = document.createElement("button");
  btn.type = "button";
  btn.className = "px-3 py-1 text-xs rounded-full bg-gray-100 text-gray-700 hover:bg-gray-200";
  btn.textContent = "Filtrar";

  const menu = document.createElement("div");
  menu.className = "hidden absolute right-0 mt-2 w-80 bg-white border border-gray-200 rounded-lg shadow-lg p-3 z-50";

  const selection = {};
  auNums.forEach((n) => (selection[n] = true));

  const allRow = document.createElement("label");
  allRow.className = "flex items-center justify-between text-sm font-medium text-gray-800 cursor-pointer";

  const allLeft = document.createElement("div");
  allLeft.className = "flex items-center gap-2";

  const allCb = document.createElement("input");
  allCb.type = "checkbox";
  allCb.checked = true;
  allCb.className = "w-4 h-4";

  const allText = document.createElement("span");
  allText.textContent = "Selecionar todas";

  allLeft.appendChild(allCb);
  allLeft.appendChild(allText);

  const allHint = document.createElement("span");
  allHint.className = "text-xs text-gray-500";
  allHint.textContent = `${auNums.length} AUs`;

  allRow.appendChild(allLeft);
  allRow.appendChild(allHint);
  menu.appendChild(allRow);

  const hr = document.createElement("div");
  hr.className = "my-2 border-t border-gray-200";
  menu.appendChild(hr);

  const list = document.createElement("div");
  list.className = "max-h-72 overflow-auto pr-1 space-y-1";

  auNums.forEach((auNum) => {
    const info = getAUInfo(auNum);

    const row = document.createElement("label");
    row.className = "flex items-start gap-2 cursor-pointer p-2 rounded hover:bg-gray-50";

    const cb = document.createElement("input");
    cb.type = "checkbox";
    cb.className = "w-4 h-4 mt-0.5";
    cb.checked = true;

    cb.addEventListener("change", () => {
      selection[auNum] = cb.checked;
      allCb.checked = auNums.every((x) => selection[x]);
      onChange({ ...selection });
    });

    const textBox = document.createElement("div");
    textBox.className = "leading-tight";

    const line1 = document.createElement("div");
    line1.className = "text-sm text-gray-800";
    line1.textContent = `AU${auNum} — ${info.pt}`;

    const line2 = document.createElement("div");
    line2.className = "text-xs text-gray-500";
    line2.textContent = info.en;

    textBox.appendChild(line1);
    textBox.appendChild(line2);

    row.appendChild(cb);
    row.appendChild(textBox);
    list.appendChild(row);
  });

  menu.appendChild(list);

  btn.addEventListener("click", (e) => {
    e.preventDefault();
    menu.classList.toggle("hidden");
  });

  document.addEventListener("click", (e) => {
    if (!wrapper.contains(e.target)) menu.classList.add("hidden");
  });

  menu.addEventListener("click", (e) => e.stopPropagation());

  allCb.addEventListener("change", () => {
    const checked = allCb.checked;
    auNums.forEach((n) => (selection[n] = checked));

    // atualiza checkboxes individuais
    const inputs = Array.from(list.querySelectorAll('input[type="checkbox"]'));
    inputs.forEach((x) => (x.checked = checked));

    onChange({ ...selection });
  });

  wrapper.appendChild(btn);
  wrapper.appendChild(menu);
  mountEl.appendChild(wrapper);

  onChange({ ...selection });
}

// ============================================================================
// INIT charts
// ============================================================================

function initializeCharts() {
  destroyAllCharts();

  // Timeline afetivo só se existir (senão some)
  createTimelineChart();

  createGeometryCharts();

  buildAndCreateAUGroupCharts({
    groupKey: "occ",
    mountId: "auOccFilterMount",
    gridId: "auOccChartsGrid",
    scaleDefault: [-0.05, 1.05],
    style: "occurrence",
  });

  buildAndCreateAUGroupCharts({
    groupKey: "int",
    mountId: "auIntFilterMount",
    gridId: "auIntChartsGrid",
    scaleDefault: [-0.25, 5.25],
    style: "intensity",
  });
}

// ============================================================================
// DOWNLOADS / EVENTOS
// ============================================================================

function setupEventListeners() {
  const syncCheckbox = document.getElementById("syncCharts");
  if (syncCheckbox) {
    syncCheckbox.addEventListener("change", (e) => {
      syncEnabled = !!e.target.checked;
      requestChartsUpdate();
    });
  }
  setupDownloadButtons();
}

function setupDownloadButtons() {
  const links = dashboardData.download_links || {};

  const pyafarBtn = document.getElementById("downloadPyAFAR");
  if (pyafarBtn && links.pyafar_csv) pyafarBtn.onclick = () => (window.location.href = links.pyafar_csv);

  // Botão de download de estados - verifica flag 
  const statesBtn = document.getElementById("downloadStates");
  if (statesBtn) {
    if (hasAffectiveData() && links.states_csv) {
      statesBtn.classList.remove('hidden');
      statesBtn.onclick = () => (window.location.href = links.states_csv);
    } else {
      statesBtn.classList.add('hidden');
    }
  }

  // Botão de download de vídeo - esconde se não tiver vídeo (em vez de desabilitar) 
  const videoBtn = document.getElementById("downloadVideo");
  if (videoBtn) {
    if (links.video && dashboardData.video_rendering_completed) {
      videoBtn.classList.remove('hidden');
      videoBtn.onclick = () => (window.location.href = links.video);
    } else {
      videoBtn.classList.add('hidden');
    }
  }

  const renderBtn = document.getElementById("requestRender");
  if (renderBtn) {
    if (!dashboardData.video_rendering_completed) {
      renderBtn.onclick = async () => {
        await requestVideoRendering();
      };
    } else {
      renderBtn.disabled = true;
      renderBtn.textContent = "✅ Vídeo já renderizado";
      renderBtn.classList.add("opacity-50", "cursor-not-allowed");
    }
  }
}

async function requestVideoRendering() {
  const renderBtn = document.getElementById("requestRender");
  if (!renderBtn) return;

  try {
    renderBtn.disabled = true;
    renderBtn.textContent = "⏳ Solicitando...";

    const response = await fetch(`/api/render/${currentJobId}`, { method: "POST" });
    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      throw new Error(errorData.error || "Erro ao solicitar renderização");
    }

    alert("Renderização iniciada! Atualize a página depois para baixar o vídeo.");
  } catch (error) {
    alert(`Erro ao solicitar renderização: ${error.message}`);
    renderBtn.disabled = false;
    renderBtn.textContent = "Gerar Vídeo";
  }
}

// ============================================================================
// SUMMARY (afetivo) - só se hasAffectiveData()
// ============================================================================

function updateSummaryStats() {
  if (!hasAffectiveData()) return;

  const windows = dashboardData?.affective_states?.windows;
  if (!Array.isArray(windows) || windows.length === 0) return;

  const total = windows.length;
  const counts = { engagement: 0, frustration: 0, confusion: 0, neutral: 0 };

  windows.forEach((w) => {
    const s = w.dominant_state || "neutral";
    if (counts[s] !== undefined) counts[s] += 1;
  });

  setText("summaryEngagement", `${Math.round((counts.engagement / total) * 100)}%`);
  setText("summaryFrustration", `${Math.round((counts.frustration / total) * 100)}%`);
  setText("summaryConfusion", `${Math.round((counts.confusion / total) * 100)}%`);
  setText("summaryNeutral", `${Math.round((counts.neutral / total) * 100)}%`);
}

// ============================================================================
// HELPERS
// ============================================================================

function setText(id, text) {
  const el = document.getElementById(id);
  if (el) el.textContent = text;
}

function formatTime(seconds) {
  const s = Number(seconds);
  if (!Number.isFinite(s) || s < 0) return "00:00";
  const mins = Math.floor(s / 60);
  const secs = Math.floor(s % 60);
  return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
}

function showError(message) {
  document.getElementById("loadingScreen")?.classList.add("hidden");
  const err = document.getElementById("errorMessage");
  if (err) err.textContent = message || "Erro desconhecido.";
  document.getElementById("errorScreen")?.classList.remove("hidden");
}