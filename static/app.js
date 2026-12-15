/**
 * Section 1 Guided Flow Client Application
 */

const SQM_TO_SQFT = 10.7639;
const SQM_TO_ACRES = 1 / 4046.8564224;

const PRESETS = {
  bandra_redev: {
    scenario: "redevelopment",
    location_id: "MUM_BANDRA_W",
    project_name: "Pali Hill Society Redevelopment",
    plot_area_sqm: 2400,
    road_width_m: 18.3,
    zoning: "Residential",
    existing_members_count: 28,
    existing_carpet_sqft: 21500,
    society_category: "Old / Dilapidated (>30 yrs)",
  },
  thane_jv: {
    scenario: "greenfield",
    location_id: "MMR_THANE_W",
    project_name: "Pokhran Road Mixed-Use JV",
    plot_area_sqm: 6500,
    road_width_m: 24.0,
    zoning: "Mixed",
    acquisition_structure: "jv_revenue_share",
    landowner_share_pct: 28,
    refundable_deposit_cr: 12.0,
  },
  kothrud_outright: {
    scenario: "greenfield",
    location_id: "PUN_KOTHRUD",
    project_name: "Kothrud Residential Parcel",
    plot_area_sqm: 3200,
    road_width_m: 15.0,
    zoning: "Residential",
    acquisition_structure: "outright",
    land_cost_cr: null,
    land_stamp_duty_pct: 7.0,
  },
};

const state = {
  scenario: "redevelopment",
  location_id: "MUM_BANDRA_W",
  project_name: "",
  plot_area_sqm: 2400,
  area_unit: "sqm", // "sqm" | "sqft"
  road_width_m: 18.3,
  zoning: "Residential",
  acquisition_structure: "outright",
  land_cost_cr: null,
  land_stamp_duty_pct: 6.0,
  landowner_share_pct: 32.0,
  refundable_deposit_cr: null,
  existing_members_count: 28,
  existing_carpet_sqft: 21500,
  society_category: "Standard CHSL",
  marketContext: null,
  lastEvaluation: null,
  explorerTab: "igr",
  activeStep: 1,
  s1Signature: null,
  s12Signature: null,
  s2: {},
  s2Caps: null,
  s2Rates: null,
  s2Evaluation: null,
  s3: {},
  s3Evaluation: null,
  s123LocSignature: null,
  s4: {},
  s4Evaluation: null,
  s1234LocSignature: null,
  s5: {},
  s5Evaluation: null,
  s6Evaluation: null,
  sensMetric: "equity_irr_pct",
};

let evalTimer = null;
let s2EvalTimer = null;
let s3EvalTimer = null;
let s4EvalTimer = null;
let s5EvalTimer = null;

// ---------------------------------------------------------------------------
// Formatting Helpers
// ---------------------------------------------------------------------------

function fmtNum(n, digits = 0) {
  if (n === null || n === undefined || Number.isNaN(Number(n))) return "—";
  return Number(n).toLocaleString("en-IN", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

function fmtInr(n) {
  if (n === null || n === undefined || Number.isNaN(Number(n))) return "—";
  return "₹" + Math.round(Number(n)).toLocaleString("en-IN");
}

function showToast(msg) {
  const el = document.getElementById("toastBanner");
  document.getElementById("toastMessage").textContent = msg;
  el.classList.remove("hidden");
  clearTimeout(el._hideTimer);
  el._hideTimer = setTimeout(() => el.classList.add("hidden"), 3400);
}

function setSourceBadge(id, type, label) {
  const el = document.getElementById(id);
  if (!el) return;
  el.className = `badge ${type} ml-1`;
  el.textContent = label;
}

// ---------------------------------------------------------------------------
// API Calls
// ---------------------------------------------------------------------------

async function fetchJson(url, options = {}) {
  const res = await fetch(url, options);
  const data = await res.json();
  if (!res.ok) {
    throw new Error(data.error || `HTTP ${res.status}`);
  }
  return data;
}

async function checkHealth() {
  try {
    const data = await fetchJson("/api/health");
    const dot = document.getElementById("groqStatusDot");
    const txt = document.getElementById("groqStatusText");
    if (data.groq_configured) {
      dot.className = "w-2 h-2 rounded-full bg-emerald-500";
      txt.textContent = "Groq AI Ready";
    } else {
      dot.className = "w-2 h-2 rounded-full bg-amber-500";
      txt.textContent = "Offline Fallback";
    }
  } catch {
    document.getElementById("groqStatusDot").className = "w-2 h-2 rounded-full bg-rose-500";
    document.getElementById("groqStatusText").textContent = "API Error";
  }
}

async function loadMarketContext(locId) {
  const ctx = await fetchJson(`/api/market-context/${locId}`);
  state.marketContext = ctx;
  renderMarketCards(ctx);
}

function scheduleEvaluate() {
  clearTimeout(evalTimer);
  evalTimer = setTimeout(runEvaluate, 90);
}

async function runEvaluate() {
  const payload = buildPayload();
  try {
    const res = await fetchJson("/api/section1/evaluate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    state.lastEvaluation = res;
    renderEvaluation(res);
  } catch (err) {
    console.error("Evaluate failed:", err);
  }
}

function buildPayload() {
  return {
    scenario: state.scenario,
    location_id: state.location_id,
    project_name: state.project_name,
    plot_area_sqm: state.plot_area_sqm,
    road_width_m: state.road_width_m,
    zoning: state.zoning,
    acquisition_structure: state.acquisition_structure,
    land_cost_cr: state.land_cost_cr,
    land_stamp_duty_pct: state.land_stamp_duty_pct,
    landowner_share_pct: state.landowner_share_pct,
    refundable_deposit_cr: state.refundable_deposit_cr,
    existing_members_count: state.existing_members_count,
    existing_carpet_sqft: state.existing_carpet_sqft,
    society_category: state.society_category,
  };
}

// ---------------------------------------------------------------------------
// Rendering Functions
// ---------------------------------------------------------------------------

function syncUiFromState() {
  // Track cards
  document.getElementById("cardTrackGreenfield").classList.toggle("active", state.scenario === "greenfield");
  document.getElementById("cardTrackRedevelopment").classList.toggle("active", state.scenario === "redevelopment");
  document.getElementById("branchGreenfield").classList.toggle("hidden", state.scenario !== "greenfield");
  document.getElementById("branchRedevelopment").classList.toggle("hidden", state.scenario !== "redevelopment");

  // Location cards
  document.querySelectorAll("#locationCards [data-loc]").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.loc === state.location_id);
  });

  // Project name
  document.getElementById("projectName").value = state.project_name || "";

  // Plot area in active display unit
  const plotEl = document.getElementById("plotAreaInput");
  if (state.plot_area_sqm !== null && state.plot_area_sqm !== "") {
    plotEl.value =
      state.area_unit === "sqm"
        ? Math.round(state.plot_area_sqm * 100) / 100
        : Math.round(state.plot_area_sqm * SQM_TO_SQFT);
  }
  updatePlotConversionNote();

  // Zoning
  document.querySelectorAll("[data-zoning]").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.zoning === state.zoning);
  });
  const zoningHints = {
    Residential: "Residential fungible cap applies; IGR residential transactions prioritized.",
    Mixed: "Blended 85% Residential / 15% Commercial fungible cap; includes ground-floor retail potential.",
    Commercial: "Commercial fungible cap & higher commercial Ready Reckoner rates apply.",
  };
  document.getElementById("zoningHint").textContent = zoningHints[state.zoning] || "";

  // Road width
  document.getElementById("roadWidthInput").value = state.road_width_m ?? "";
  document.querySelectorAll(".road-pill").forEach((btn) => {
    btn.classList.toggle("active", Math.abs(Number(btn.dataset.road) - Number(state.road_width_m)) < 0.05);
  });

  // Acquisition structure
  document.querySelectorAll("[data-acq]").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.acq === state.acquisition_structure);
  });
  document.getElementById("acqOutrightFields").classList.toggle("hidden", state.acquisition_structure !== "outright");
  document.getElementById("acqJvFields").classList.toggle("hidden", state.acquisition_structure === "outright");

  if (state.acquisition_structure === "jv_area_share") {
    document.getElementById("lblLandownerShare").textContent = "Landowner Area Share (% of Carpet)";
  } else {
    document.getElementById("lblLandownerShare").textContent = "Landowner Revenue Share (%)";
  }

  document.getElementById("landCostCr").value = state.land_cost_cr ?? "";
  document.getElementById("landStampDutyPct").value = state.land_stamp_duty_pct ?? "";
  document.getElementById("landownerSharePct").value = state.landowner_share_pct ?? "";
  document.getElementById("refundableDepositCr").value = state.refundable_deposit_cr ?? "";

  // Redevelopment fields
  document.getElementById("existingMembersInput").value = state.existing_members_count ?? "";
  document.getElementById("existingCarpetInput").value = state.existing_carpet_sqft ?? "";
  document.getElementById("societyCategory").value = state.society_category || "Standard CHSL";
}

function updatePlotConversionNote() {
  const sqm = Number(state.plot_area_sqm) || 0;
  const sqft = sqm * SQM_TO_SQFT;
  const acres = sqm * SQM_TO_ACRES;
  document.getElementById("plotAreaConversion").textContent =
    state.area_unit === "sqm"
      ? `= ${fmtNum(sqft, 0)} sq. ft. · ${acres.toFixed(3)} Acres`
      : `= ${fmtNum(sqm, 1)} sq. m. · ${acres.toFixed(3)} Acres`;
}

function renderMarketCards(ctx) {
  const igr = ctx.igr_summary;
  const rera = ctx.rera_summary;

  document.getElementById("cpRegimeBadge").textContent = ctx.regime_short;
  document.getElementById("igrTxnSub").textContent = `${igr.total_transactions} IGR records (${igr.primary_count} Primary · ${igr.resale_count} Resale)`;
  document.getElementById("igrPrimaryMed").textContent = `${fmtInr(igr.primary_res_median_sqft)}/sf`;
  document.getElementById("igrPrimaryIqr").textContent = `IQR: ${fmtInr(igr.primary_res_p25_sqft)} – ${fmtInr(igr.primary_res_p75_sqft)}`;
  document.getElementById("igrRrRate").textContent = `${fmtInr(igr.latest_rr_res_sqft)}/sf`;
  document.getElementById("igrRrMultiple").textContent = `Market / RR: ${igr.market_to_rr_multiple}x`;
  document.getElementById("igrResaleMed").textContent = `${fmtInr(igr.resale_res_median_sqft)}/sf`;
  document.getElementById("igrYoyEsc").textContent = `+${igr.yoy_escalation_pct}% p.a.`;
  document.getElementById("igrCommMed").textContent = `Retail Med: ${fmtInr(igr.primary_comm_median_sqft)}/sf`;

  renderSparkline(igr.quarterly_trend);

  document.getElementById("reraSub").textContent = `${rera.total_projects} MahaRERA projects (${rera.redevelopment_count} Redev · ${rera.greenfield_count} Greenfield)`;
  document.getElementById("reraEff").textContent = `${(rera.mean_efficiency_ratio * 100).toFixed(1)}%`;
  document.getElementById("reraAbs").textContent = `${rera.mean_quarterly_absorption_pct}%`;
  document.getElementById("reraDur").textContent = `${rera.mean_duration_quarters} Qtrs`;
}

function renderSparkline(trend) {
  const container = document.getElementById("igrSparkline");
  const pts = trend.filter((t) => t.primary_median !== null);
  if (pts.length < 2) {
    container.innerHTML = `<span class="text-[10px] text-slate-400">Insufficient points</span>`;
    return;
  }
  const vals = pts.map((p) => p.primary_median);
  const minV = Math.min(...vals) * 0.97;
  const maxV = Math.max(...vals) * 1.03;
  const w = 280;
  const h = 38;
  const coords = pts.map((p, i) => {
    const x = (i / (pts.length - 1)) * (w - 16) + 8;
    const y = h - 6 - ((p.primary_median - minV) / (maxV - minV || 1)) * (h - 12);
    return [x, y, p];
  });
  const polyline = coords.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(" ");
  const dots = coords
    .map(
      ([x, y, p]) =>
        `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="2.5" fill="#1e40af"><title>${p.quarter}: ${fmtInr(p.primary_median)}/sf</title></circle>`
    )
    .join("");

  container.innerHTML = `
    <svg viewBox="0 0 ${w} ${h}" class="w-full h-10 overflow-visible">
      <polyline fill="none" stroke="#2563eb" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" points="${polyline}" />
      ${dots}
    </svg>
  `;
}

function renderEvaluation(res) {
  const cp = res.checkpoint;
  const defs = res.resolved_defaults;
  if (!cp) return;

  const fsi = cp.fsi_preview;
  const bm = cp.branch_metrics;

  document.getElementById("roadSlabLabel").textContent = `Slab: ${cp.road_slab_label}`;
  document.getElementById("cpMaxFsi").textContent = `${fsi.max_potential_fsi.toFixed(2)}x`;
  document.getElementById("cpMaxBua").textContent = `${fmtNum(fsi.est_max_bua_sqft, 0)} sf`;
  document.getElementById("cpBaseFsi").textContent = fsi.base_fsi.toFixed(2);
  document.getElementById("cpPaidLabel").textContent =
    cp.scenario === "redevelopment" ? "Redevelopment Incentive FSI" : "Premium / Paid FSI";
  document.getElementById("cpPaidFsi").textContent = fsi.paid_or_incentive_fsi.toFixed(2);
  document.getElementById("cpRoadSlab").textContent = cp.road_slab_label;
  document.getElementById("cpTdrFsi").textContent = fsi.max_tdr_fsi.toFixed(2);
  document.getElementById("cpFungiblePct").textContent = `${fsi.fungible_pct}%`;
  document.getElementById("cpFungibleFsi").textContent = fsi.fungible_fsi.toFixed(2);

  // Greenfield hints & checkpoint summary
  const summaryEl = document.getElementById("cpBranchSummary");
  if (cp.scenario === "greenfield") {
    document.getElementById("landBenchmarkHint").textContent =
      `IGR RR Benchmark Land Value: ₹${defs.benchmark_land_cost_cr} Cr`;
    if (state.land_cost_cr === null || state.land_cost_cr === "") {
      document.getElementById("landCostCr").placeholder = `${defs.benchmark_land_cost_cr} (auto)`;
      setSourceBadge("badge_land_cost", "badge-igr", "IGR Benchmark");
    }
    if (state.refundable_deposit_cr === null || state.refundable_deposit_cr === "") {
      document.getElementById("refundableDepositCr").placeholder = `${defs.jv_deposit_cr} (auto)`;
    }

    if (bm.acquisition_structure === "outright") {
      document.getElementById("landEffectiveSummary").textContent =
        `Stamp Duty: ₹${bm.stamp_duty_cr} Cr · Total Acq: ₹${bm.total_acquisition_cr} Cr`;
      summaryEl.innerHTML = `
        <div class="flex justify-between py-0.5"><span class="text-slate-600">Total Land Outflow (incl. SD)</span><strong class="text-slate-900">₹${bm.total_acquisition_cr} Cr</strong></div>
        <div class="flex justify-between py-0.5"><span class="text-slate-600">Land Cost / Max Permissible BUA</span><strong class="text-slate-900">${fmtInr(bm.land_cost_per_max_bua_sqft)}/sf</strong></div>
        <div class="flex justify-between py-0.5"><span class="text-slate-600">Implied Land / GDV %</span><strong class="${bm.land_to_gdv_pct > 48 ? "text-rose-700" : "text-emerald-700"}">${bm.land_to_gdv_pct}%</strong></div>
      `;
    } else {
      summaryEl.innerHTML = `
        <div class="flex justify-between py-0.5"><span class="text-slate-600">Developer Retained Share</span><strong class="text-slate-900">${bm.developer_share_pct}%</strong></div>
        <div class="flex justify-between py-0.5"><span class="text-slate-600">Refundable Deposit (Q0)</span><strong class="text-slate-900">₹${bm.refundable_deposit_cr} Cr</strong></div>
        <div class="flex justify-between py-0.5"><span class="text-slate-600">Upfront Capital Saved vs. Outright</span><strong class="text-emerald-700">₹${bm.upfront_savings_vs_outright_cr} Cr</strong></div>
      `;
    }
  } else {
    // Redevelopment sanity strip + checkpoint summary
    document.getElementById("metricAvgMemberCarpet").textContent = `${fmtNum(bm.avg_carpet_per_member_sqft, 0)} sq.ft`;
    document.getElementById("metricExistingFsi").textContent = `${bm.existing_consumed_fsi.toFixed(2)}x`;
    document.getElementById("lblExtraAreaAssumed").textContent = `Est. Rehab FSI (w/ ${bm.assumed_extra_area_pct}% extra)`;
    document.getElementById("metricEstRehabFsi").textContent = `${bm.est_rehab_fsi_with_extra.toFixed(2)}x`;

    const badgeClasses = {
      healthy: "bg-emerald-100 text-emerald-800",
      tight: "bg-amber-100 text-amber-800",
      critical: "bg-rose-100 text-rose-800",
    };
    const labelMap = {
      healthy: `Healthy (${bm.free_sale_headroom_pct}%)`,
      tight: `Tight (${bm.free_sale_headroom_pct}%)`,
      critical: `Critical (${bm.free_sale_headroom_pct}%)`,
    };
    document.getElementById("metricHeadroomBadge").innerHTML =
      `<span class="inline-flex px-2 py-0.5 rounded-full text-[11px] font-bold ${badgeClasses[bm.viability_status]}">${labelMap[bm.viability_status]}</span>`;

    summaryEl.innerHTML = `
      <div class="flex justify-between py-0.5"><span class="text-slate-600">Est. Rehab BUA (w/ ${bm.assumed_extra_area_pct}% extra)</span><strong class="text-slate-900">${fmtNum(bm.est_rehab_bua_with_extra_sqft, 0)} sf</strong></div>
      <div class="flex justify-between py-0.5"><span class="text-slate-600">Est. Developer Free-Sale BUA</span><strong class="${bm.est_free_sale_bua_sqft <= 0 ? "text-rose-700" : "text-emerald-700"}">${fmtNum(bm.est_free_sale_bua_sqft, 0)} sf</strong></div>
    `;
  }

  // Warnings & Validation Errors
  const warnBox = document.getElementById("warningsBox");
  if (res.warnings && res.warnings.length > 0) {
    warnBox.classList.remove("hidden");
    warnBox.innerHTML = res.warnings
      .map(
        (w) => `<div class="p-2.5 rounded-lg bg-amber-50 border border-amber-200 text-xs text-amber-900"><strong>Note:</strong> ${w}</div>`
      )
      .join("");
  } else {
    warnBox.classList.add("hidden");
  }

  const errBox = document.getElementById("errorsBox");
  if (res.errors && res.errors.length > 0) {
    errBox.classList.remove("hidden");
    errBox.innerHTML = res.errors
      .map((e) => `<div class="p-2 rounded-lg bg-rose-50 border border-rose-200 text-xs text-rose-800">${e.message}</div>`)
      .join("");
  } else {
    errBox.classList.add("hidden");
  }
}

// ---------------------------------------------------------------------------
// Groq AI Handlers
// ---------------------------------------------------------------------------

async function handleParseBrief() {
  const text = document.getElementById("aiBriefInput").value.trim();
  if (!text) {
    showToast("Please enter a site description or select one of the example prompts.");
    return;
  }

  const btn = document.getElementById("btnParseBrief");
  const btnTxt = document.getElementById("aiParseBtnText");
  const icon = document.getElementById("aiParseIcon");
  const statusEl = document.getElementById("aiParseStatus");

  btn.disabled = true;
  btnTxt.textContent = "Extracting...";
  icon.classList.add("animate-spin-fast");

  try {
    const parsed = await fetchJson("/api/ai/parse-brief", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ brief: text }),
    });

    const locChanged = parsed.location_id && parsed.location_id !== state.location_id;

    state.scenario = parsed.scenario || state.scenario;
    state.location_id = parsed.location_id || state.location_id;
    if (parsed.project_name) state.project_name = parsed.project_name;
    if (parsed.plot_area_sqm) {
      state.plot_area_sqm = parsed.plot_area_sqm;
      state.area_unit = "sqm";
      setSourceBadge("badge_plot_area", "badge-ai", "AI Extracted");
    }
    if (parsed.road_width_m) {
      state.road_width_m = parsed.road_width_m;
      setSourceBadge("badge_road_width", "badge-ai", "AI Extracted");
    }
    if (parsed.zoning) {
      state.zoning = parsed.zoning;
      setSourceBadge("badge_zoning", "badge-ai", "AI Extracted");
    }
    setSourceBadge("badge_scenario", "badge-ai", "AI Extracted");
    setSourceBadge("badge_location_id", "badge-ai", "AI Extracted");

    if (state.scenario === "greenfield") {
      if (parsed.acquisition_structure) {
        state.acquisition_structure = parsed.acquisition_structure;
        setSourceBadge("badge_acq_structure", "badge-ai", "AI Extracted");
      }
      state.land_cost_cr = parsed.land_cost_cr ?? null;
      if (parsed.landowner_share_pct) {
        state.landowner_share_pct = parsed.landowner_share_pct;
        setSourceBadge("badge_jv_share", "badge-ai", "AI Extracted");
      }
    } else {
      if (parsed.existing_members_count) {
        state.existing_members_count = parsed.existing_members_count;
        setSourceBadge("badge_members", "badge-ai", "AI Extracted");
      }
      if (parsed.existing_carpet_sqft) {
        state.existing_carpet_sqft = parsed.existing_carpet_sqft;
        setSourceBadge("badge_carpet", "badge-ai", "AI Extracted");
      }
      if (parsed.society_category) state.society_category = parsed.society_category;
    }

    syncUiFromState();
    if (locChanged) {
      await loadMarketContext(state.location_id);
      const sd = state.marketContext.regulatory.greenfield_defaults.land_stamp_duty_pct * 100;
      state.land_stamp_duty_pct = sd;
      document.getElementById("landStampDutyPct").value = sd;
    }
    await runEvaluate();

    statusEl.classList.remove("hidden");
    statusEl.innerHTML = `<span class="badge badge-ai">${parsed.ai_provider}</span> ${parsed.extraction_notes || "Fields extracted."}`;
    showToast("Site details extracted and populated into Section 1.");
  } catch (err) {
    showToast(`Extraction error: ${err.message}`);
  } finally {
    btn.disabled = false;
    btnTxt.textContent = "Extract & Auto-Fill";
    icon.classList.remove("animate-spin-fast");
  }
}

async function handleRunPrecheck() {
  const btn = document.getElementById("btnRunPrecheck");
  const btnTxt = document.getElementById("precheckBtnText");
  const body = document.getElementById("aiPrecheckBody");
  const verdictEl = document.getElementById("aiVerdictBadge");

  btn.disabled = true;
  btnTxt.textContent = "Analyzing with Groq...";

  try {
    const res = await fetchJson("/api/ai/site-precheck", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(buildPayload()),
    });
    const pc = res.precheck;
    const badgeColor =
      pc.verdict_badge === "Strong Fit"
        ? "bg-emerald-100 text-emerald-800"
        : pc.verdict_badge === "High Risk"
        ? "bg-rose-100 text-rose-800"
        : "bg-amber-100 text-amber-800";

    verdictEl.className = `badge ${badgeColor}`;
    verdictEl.textContent = pc.verdict_badge;
    verdictEl.classList.remove("hidden");

    body.innerHTML = `
      <ul class="space-y-1.5 list-disc pl-4 text-slate-700">
        <li><strong>Site &amp; Market Fit:</strong> ${pc.site_fit}</li>
        <li><strong>Regulatory Headroom:</strong> ${pc.regulatory_headroom}</li>
        <li><strong>Key Risk / Lever:</strong> ${pc.commercial_risk}</li>
      </ul>
      <div class="pt-1 text-[10px] text-slate-400">Source: ${pc.ai_provider}</div>
    `;
  } catch (err) {
    showToast(`Sanity check failed: ${err.message}`);
  } finally {
    btn.disabled = false;
    btnTxt.textContent = "Refresh Groq Site Sanity Check";
  }
}

// ---------------------------------------------------------------------------
// Step Navigation & Section 2 Engine
// ---------------------------------------------------------------------------

function currentS1Signature() {
  return `${state.scenario}|${state.location_id}|${state.road_width_m}|${state.zoning}`;
}

function currentS12Signature() {
  return `${state.scenario}|${state.location_id}|${state.zoning}|${state.acquisition_structure}`;
}

async function goToStep(step) {
  if (step >= 2) {
    await runEvaluate();
    if (!state.lastEvaluation || !state.lastEvaluation.valid) {
      showToast("Please complete all required Section 1 inputs before proceeding.");
      return;
    }
    const sig1 = currentS1Signature();
    if (!state.s2Caps || state.s1Signature !== sig1) {
      await loadSection2Defaults(step === 2);
      state.s1Signature = sig1;
    } else {
      syncS2Ui();
    }
    await runSection2Evaluate();
  }

  if (step >= 3) {
    if (!state.s2Evaluation || !state.s2Evaluation.valid) {
      showToast("Please resolve Section 2 FSI/Entitlement errors before proceeding.");
      return;
    }
    const sig12 = currentS12Signature();
    if (!state.s3.unit_mix || state.s12Signature !== sig12) {
      await loadSection3Defaults(step === 3);
      state.s12Signature = sig12;
    } else {
      syncS3Ui();
    }
    await runSection3Evaluate();
  }

  if (step >= 4) {
    if (!state.s3Evaluation || !state.s3Evaluation.valid) {
      showToast("Please resolve Section 3 Product Mix errors before proceeding.");
      return;
    }
    if (!state.s4.sale_res_hard_cost_sqft || state.s123LocSignature !== state.location_id) {
      await loadSection4Defaults(step === 4);
      state.s123LocSignature = state.location_id;
    } else {
      syncS4Ui();
    }
    await runSection4Evaluate();
  }

  if (step >= 5) {
    if (!state.s4Evaluation || !state.s4Evaluation.valid) {
      showToast("Please resolve Section 4 Cost errors before proceeding.");
      return;
    }
    if (!state.s5.base_res_price_sqft || state.s1234LocSignature !== state.location_id) {
      await loadSection5Defaults(step === 5);
      state.s1234LocSignature = state.location_id;
    } else {
      syncS5Ui();
    }
    await runSection5Evaluate();
  }

  if (step === 6) {
    if (!state.s5Evaluation || !state.s5Evaluation.valid) {
      showToast("Please resolve Section 5 errors before opening Section 6.");
      return;
    }
    await runSection6Evaluate();
  }

  state.activeStep = step;
  document.getElementById("section1View").classList.toggle("hidden", step !== 1);
  document.getElementById("section2View").classList.toggle("hidden", step !== 2);
  document.getElementById("section3View").classList.toggle("hidden", step !== 3);
  document.getElementById("section4View").classList.toggle("hidden", step !== 4);
  document.getElementById("section5View").classList.toggle("hidden", step !== 5);
  document.getElementById("section6View").classList.toggle("hidden", step !== 6);

  const btn1 = document.getElementById("stepBtn1");
  const btn2 = document.getElementById("stepBtn2");
  const btn3 = document.getElementById("stepBtn3");
  const btn4 = document.getElementById("stepBtn4");
  const btn5 = document.getElementById("stepBtn5");
  const btn6 = document.getElementById("stepBtn6");
  btn1.className = `step-item cursor-pointer ${step === 1 ? "active" : "upcoming hover:bg-slate-100"}`;
  btn2.className = `step-item cursor-pointer ${step === 2 ? "active" : "upcoming hover:bg-slate-100"}`;
  btn3.className = `step-item cursor-pointer ${step === 3 ? "active" : "upcoming hover:bg-slate-100"}`;
  btn4.className = `step-item cursor-pointer ${step === 4 ? "active" : "upcoming hover:bg-slate-100"}`;
  btn5.className = `step-item cursor-pointer ${step === 5 ? "active" : "upcoming hover:bg-slate-100"}`;
  btn6.className = `step-item cursor-pointer ${step === 6 ? "active" : "upcoming hover:bg-slate-100"}`;
  window.scrollTo({ top: 0, behavior: "smooth" });
}

async function loadSection2Defaults(notifyIfReset = false) {
  const res = await fetchJson("/api/section2/defaults", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(buildPayload()),
  });
  state.s2Caps = res.caps;
  state.s2Rates = res.statutory_unit_rates;
  state.s2 = { ...res.defaults };
  syncS2Ui();
  if (notifyIfReset && state.activeStep === 2) {
    showToast("Section 2 loaded with regulatory defaults for current site.");
  }
}

function scheduleSection2Evaluate() {
  clearTimeout(s2EvalTimer);
  s2EvalTimer = setTimeout(runSection2Evaluate, 80);
}

async function runSection2Evaluate() {
  try {
    const res = await fetchJson("/api/section2/evaluate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        section1: buildPayload(),
        section2: state.s2,
      }),
    });
    state.s2Evaluation = res;
    renderSection2Evaluation(res);
  } catch (err) {
    console.error("Section 2 evaluate failed:", err);
  }
}

function syncS2Ui() {
  const s2 = state.s2;
  const caps = state.s2Caps;
  const rates = state.s2Rates;
  if (!caps || !rates) return;

  const isRedev = state.scenario === "redevelopment";
  const cp1 = state.lastEvaluation?.checkpoint;
  if (cp1) {
    const extraInfo = isRedev
      ? `${cp1.branch_metrics.existing_members_count} members · ${fmtNum(cp1.branch_metrics.existing_carpet_sqft)} sf existing carpet`
      : `${cp1.branch_metrics.acquisition_structure.replace(/_/g, " ").toUpperCase()}`;
    document.getElementById("s2ContextSummary").textContent =
      `${isRedev ? "Redevelopment" : "Greenfield"} · ${cp1.micro_market} · ${fmtNum(cp1.plot_area_sqm)} sq.m (${fmtNum(cp1.plot_area_sqft)} sf) · ${cp1.road_width_m}m road · ${cp1.zoning} · ${extraInfo}`;
  }

  document.getElementById("s2RegimeTag").textContent = caps.regime_short;
  document.getElementById("s2RoadSlabTag").textContent = caps.road_slab_label;
  document.getElementById("capBaseFsi").textContent = `Default: ${caps.base_fsi_default.toFixed(2)}`;
  document.getElementById("capIncentiveFsi").textContent = `Cap: ${caps.incentive_fsi_max.toFixed(2)}`;
  document.getElementById("capPaidFsi").textContent = `Cap: ${caps.paid_fsi_max.toFixed(2)}`;
  document.getElementById("capTdrFsi").textContent = `Cap: ${caps.tdr_fsi_max.toFixed(2)}`;
  document.getElementById("capFungiblePct").textContent = `Cap: ${caps.fungible_pct_max.toFixed(1)}%`;

  document.getElementById("s2IncentiveGroup").classList.toggle("hidden", !isRedev);
  document.getElementById("s2ConcessionalBox").classList.toggle("hidden", !isRedev);
  document.getElementById("s2MemberCard").classList.toggle("hidden", !isRedev);
  document.getElementById("s2PaidLabel").textContent = isRedev ? "Additional Paid FSI (Opt.)" : "Premium / Paid FSI";

  // Slider bounds
  document.getElementById("s2IncentiveRange").max = Math.max(1.0, caps.incentive_fsi_max * 1.5);
  document.getElementById("s2PaidRange").max = Math.max(1.0, caps.paid_fsi_max * 1.5);
  document.getElementById("s2TdrRange").max = Math.max(1.0, caps.tdr_fsi_max * 1.5);
  document.getElementById("s2FungibleRange").max = Math.max(80, caps.fungible_pct_max);

  document.getElementById("s2BaseFsi").value = s2.base_fsi ?? 1.0;
  document.getElementById("s2IncentiveFsi").value = s2.incentive_fsi ?? 0;
  document.getElementById("s2IncentiveRange").value = s2.incentive_fsi ?? 0;
  document.getElementById("s2PaidFsi").value = s2.paid_fsi ?? 0;
  document.getElementById("s2PaidRange").value = s2.paid_fsi ?? 0;
  document.getElementById("s2TdrFsi").value = s2.tdr_fsi ?? 0;
  document.getElementById("s2TdrRange").value = s2.tdr_fsi ?? 0;
  document.getElementById("s2FungiblePct").value = s2.fungible_pct ?? 35;
  document.getElementById("s2FungibleRange").value = s2.fungible_pct ?? 35;
  document.getElementById("s2RehabConcessional").checked = Boolean(s2.rehab_fungible_concessional);

  // Unit rates strip
  document.getElementById("s2RateRr").textContent = `${fmtInr(rates.blended_rr_sqft)}/sf`;
  document.getElementById("s2RatePaid").textContent = `${fmtInr(rates.paid_fsi_rate_sqft)}/sf (${rates.paid_fsi_pct_rr}%)`;
  document.getElementById("s2RateTdr").textContent = `${fmtInr(rates.tdr_rate_sqft)}/sf (${rates.tdr_pct_rr}%)`;
  document.getElementById("s2RateFungible").textContent = `${fmtInr(rates.sale_fungible_rate_sqft)}/sf (${rates.sale_fungible_pct_rr}%)`;

  if (isRedev) {
    document.getElementById("s2ExtraAreaPct").value = s2.extra_area_pct ?? 35;
    document.getElementById("s2ExtraAreaRange").value = s2.extra_area_pct ?? 35;
    const isPerSqft = (s2.corpus_mode || "per_sqft") === "per_sqft";
    document.getElementById("btnCorpusSqft").className = isPerSqft ? "px-2 py-0.5 bg-blue-800 text-white" : "px-2 py-0.5 bg-white text-slate-600";
    document.getElementById("btnCorpusMember").className = !isPerSqft ? "px-2 py-0.5 bg-blue-800 text-white" : "px-2 py-0.5 bg-white text-slate-600";
    document.getElementById("s2CorpusInput").value = isPerSqft ? s2.corpus_per_sqft : s2.corpus_per_member_lakhs;
    document.getElementById("s2CorpusUpfrontPct").value = s2.corpus_upfront_pct ?? 50;
    document.getElementById("s2MonthlyRent").value = s2.monthly_rent_per_sqft ?? 100;
    document.getElementById("s2RentEscPct").value = s2.rent_escalation_pa_pct ?? 6;
    document.getElementById("s2RentDuration").value = s2.rent_duration_months ?? 45;
    document.getElementById("s2UpfrontRentMonths").value = s2.upfront_rent_months ?? 12;
    document.getElementById("s2ShiftingBrokerage").value = s2.shifting_brokerage_per_member ?? 150000;
    document.getElementById("s2PaaaStampDuty").value = s2.rehab_paaa_stamp_duty_pct ?? 5;
    document.getElementById("s2RehabEff").value = s2.rehab_efficiency ?? 0.72;
  }
}

function renderSection2Evaluation(res) {
  const cp = res.checkpoint;
  if (!cp) return;
  const isRedev = cp.scenario === "redevelopment";
  const aw = cp.area_waterfall;
  const fs = cp.fsi_stack;
  const stat = cp.statutory_outflows;
  const mem = cp.member_outflows;

  document.getElementById("s2TotalFsiBadge").textContent = `Total FSI: ${fs.total_sanctioned_fsi.toFixed(2)}x`;

  const rehabPct = Math.max(0, Math.min(100, aw.rehab_share_pct));
  const salePct = Math.max(0, Math.min(100, aw.sale_share_pct));
  document.getElementById("s2BarRehab").style.width = `${rehabPct}%`;
  document.getElementById("s2BarSale").style.width = `${salePct}%`;
  document.getElementById("s2LblRehabShare").textContent = `Rehab: ${rehabPct}%`;
  document.getElementById("s2LblSaleShare").textContent = `Developer Sale: ${salePct}%`;

  const grossBeforeFung = aw.base_bua_sqft + aw.incentive_bua_sqft + aw.paid_bua_sqft + aw.tdr_bua_sqft;
  document.getElementById("wfPlotArea").textContent = `${fmtNum(aw.plot_area_sqft, 0)} sf`;
  document.getElementById("wfGrossBua").textContent = `${fmtNum(grossBeforeFung, 0)} sf`;
  document.getElementById("wfFungibleBua").textContent = `${fmtNum(aw.fungible_bua_sqft, 0)} sf`;
  document.getElementById("wfTotalBua").textContent = `${fmtNum(aw.total_permissible_bua_sqft, 0)} sf`;

  document.getElementById("wfRehabRow").classList.toggle("hidden", !isRedev);
  document.getElementById("wfRehabBua").textContent = `− ${fmtNum(aw.rehab_bua_sqft, 0)} sf`;
  const saleBuaEl = document.getElementById("wfNetSaleBua");
  saleBuaEl.textContent = `${fmtNum(aw.net_sale_bua_sqft, 0)} sf`;
  saleBuaEl.className = aw.net_sale_bua_sqft <= 0 ? "text-rose-700" : "text-emerald-700";
  document.getElementById("wfEstSaleCarpet").textContent = `${fmtNum(aw.est_sale_rera_carpet_sqft, 0)} sf (@ ${(aw.mean_rera_efficiency * 100).toFixed(1)}%)`;

  if (isRedev) {
    const oldAvg = (state.existing_carpet_sqft || 0) / Math.max(state.existing_members_count || 1, 1);
    document.getElementById("s2NewMemberCarpetNote").textContent =
      `Avg/member: ${fmtNum(oldAvg, 0)} → ${fmtNum(aw.new_carpet_per_member_sqft, 0)} sq.ft (${fmtNum(aw.rehab_carpet_sqft, 0)} sf total rehab carpet)`;
  }

  // Tradeoff table
  const tbBox = document.getElementById("s2TradeoffBox");
  tbBox.classList.toggle("hidden", !isRedev);
  if (isRedev && cp.tradeoff_table) {
    document.getElementById("s2TradeoffTbody").innerHTML = cp.tradeoff_table
      .map(
        (r) => `
      <tr class="${r.is_current ? "bg-blue-50 font-semibold text-blue-950" : "text-slate-700"}">
        <td class="py-1">${r.extra_area_pct}%${r.is_current ? " (cur)" : ""}</td>
        <td class="py-1 text-right">${fmtNum(r.net_sale_bua_sqft, 0)} sf</td>
        <td class="py-1 text-right">${fmtNum(r.est_sale_carpet_sqft, 0)} sf</td>
        <td class="py-1 text-right">₹${r.member_outflows_cr.toFixed(2)} Cr</td>
      </tr>`
      )
      .join("");
  }

  // Outflows
  document.getElementById("outPaidPrem").textContent = `₹${stat.paid_fsi_premium_cr.toFixed(2)} Cr`;
  document.getElementById("outTdrCost").textContent = `₹${stat.tdr_purchase_cr.toFixed(2)} Cr`;
  document.getElementById("outFungiblePrem").textContent = `₹${stat.sale_fungible_premium_cr.toFixed(2)} Cr`;
  document.getElementById("outConcessionRow").classList.toggle("hidden", !isRedev || stat.rehab_fungible_saved_cr <= 0);
  document.getElementById("outConcessionSaved").textContent = `₹${stat.rehab_fungible_saved_cr.toFixed(2)} Cr`;

  document.getElementById("outMemberGroup").classList.toggle("hidden", !isRedev);
  if (isRedev) {
    document.getElementById("outCorpus").textContent = `₹${mem.corpus_total_cr.toFixed(2)} Cr (₹${mem.corpus_q0_cr.toFixed(2)} Q0)`;
    document.getElementById("outRentTotal").textContent = `₹${mem.rent_total_cr.toFixed(2)} Cr (₹${mem.rent_advance_q0_cr.toFixed(2)} Adv)`;
    const ss = mem.shifting_brokerage_cr + mem.rehab_paaa_stamp_duty_cr;
    document.getElementById("outShiftStamp").textContent = `₹${ss.toFixed(2)} Cr`;
    document.getElementById("outQ0Member").textContent = `₹${mem.q0_upfront_member_outflows_cr.toFixed(2)} Cr`;
  }

  document.getElementById("outCombinedCr").textContent = `₹${cp.combined_commitment_cr.toFixed(2)} Cr`;
  document.getElementById("outPerSaleBua").textContent = `${fmtInr(cp.commitment_per_sale_bua_sqft)} / sq.ft Sale BUA`;

  const wBox = document.getElementById("s2WarningsBox");
  if (res.warnings && res.warnings.length > 0) {
    wBox.classList.remove("hidden");
    wBox.innerHTML = res.warnings
      .map((w) => `<div class="p-2.5 rounded-lg bg-amber-50 border border-amber-200 text-xs text-amber-900"><strong>Note:</strong> ${w}</div>`)
      .join("");
  } else {
    wBox.classList.add("hidden");
  }

  const eBox = document.getElementById("s2ErrorsBox");
  if (res.errors && res.errors.length > 0) {
    eBox.classList.remove("hidden");
    eBox.innerHTML = res.errors
      .map((e) => `<div class="p-2 rounded-lg bg-rose-50 border border-rose-200 text-xs text-rose-800">${e.message}</div>`)
      .join("");
  } else {
    eBox.classList.add("hidden");
  }
}

async function handleRunS2Check() {
  const btn = document.getElementById("btnRunS2Check");
  const btnTxt = document.getElementById("s2AiBtnText");
  const body = document.getElementById("s2AiBody");
  const verdictEl = document.getElementById("s2AiVerdict");

  btn.disabled = true;
  btnTxt.textContent = "Analyzing with Groq...";

  try {
    const res = await fetchJson("/api/ai/section2-check", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ section1: buildPayload(), section2: state.s2 }),
    });
    const a = res.analysis;
    const badgeColor =
      a.verdict_badge === "Optimal FSI Stack"
        ? "bg-emerald-100 text-emerald-800"
        : a.verdict_badge === "Over-Committed"
        ? "bg-rose-100 text-rose-800"
        : "bg-amber-100 text-amber-800";

    verdictEl.className = `badge ${badgeColor}`;
    verdictEl.textContent = a.verdict_badge;
    verdictEl.classList.remove("hidden");

    body.innerHTML = `
      <ul class="space-y-1.5 list-disc pl-4 text-slate-700">
        <li><strong>FSI Efficiency:</strong> ${a.fsi_efficiency}</li>
        <li><strong>Entitlement &amp; BUA Impact:</strong> ${a.entitlement_impact}</li>
        <li><strong>Recommended Lever:</strong> ${a.recommended_lever}</li>
      </ul>
      <div class="pt-1 text-[10px] text-slate-400">Source: ${a.ai_provider}</div>
    `;
  } catch (err) {
    showToast(`Section 2 AI check failed: ${err.message}`);
  } finally {
    btn.disabled = false;
    btnTxt.textContent = "Refresh Groq FSI Analysis";
  }
}

// ---------------------------------------------------------------------------
// Section 3: Product Mix Engine
// ---------------------------------------------------------------------------

async function loadSection3Defaults(notifyIfLoaded = false) {
  const res = await fetchJson("/api/section3/defaults", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ section1: buildPayload(), section2: state.s2 }),
  });
  state.s3 = JSON.parse(JSON.stringify(res.defaults));
  syncS3Ui();
  if (notifyIfLoaded && state.activeStep === 3) {
    showToast("Section 3 loaded with local RERA product mix & IGR price benchmarks.");
  }
}

function scheduleSection3Evaluate() {
  clearTimeout(s3EvalTimer);
  s3EvalTimer = setTimeout(runSection3Evaluate, 80);
}

async function runSection3Evaluate() {
  try {
    const res = await fetchJson("/api/section3/evaluate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        section1: buildPayload(),
        section2: state.s2,
        section3: state.s3,
      }),
    });
    state.s3Evaluation = res;
    renderSection3Evaluation(res);
  } catch (err) {
    console.error("Section 3 evaluate failed:", err);
  }
}

function syncS3SplitReadout() {
  const resPct = Number(state.s3.residential_bua_pct ?? 100);
  const commPct = Number(state.s3.commercial_bua_pct ?? 0);
  document.getElementById("s3SplitReadout").textContent = `${resPct}% Res / ${commPct}% Comm`;
  document.getElementById("s3CommEffGroup").classList.toggle("hidden", commPct <= 0);
}

function syncS3Ui() {
  const s3 = state.s3;
  if (!s3 || !s3.unit_mix) return;

  const cp2 = state.s2Evaluation?.checkpoint;
  if (cp2) {
    document.getElementById("s3ContextSummary").textContent =
      `${cp2.scenario === "redevelopment" ? "Redevelopment" : "Greenfield"} · ${cp2.micro_market} · Total BUA ${fmtNum(cp2.area_waterfall.total_permissible_bua_sqft)} sf · Net Developer Sale BUA ${fmtNum(cp2.area_waterfall.net_sale_bua_sqft)} sf`;
  }

  document.getElementById("s3ZoningBadge").textContent = state.zoning;
  document.getElementById("s3ResPct").value = s3.residential_bua_pct;
  document.getElementById("s3ResRange").value = s3.residential_bua_pct;
  syncS3SplitReadout();

  document.getElementById("s3ResEff").value = s3.res_efficiency;
  document.getElementById("s3ResEffRange").value = s3.res_efficiency;
  document.getElementById("s3ResEffPctNote").textContent = `${(s3.res_efficiency * 100).toFixed(1)}%`;

  document.getElementById("s3CommEff").value = s3.comm_efficiency;
  document.getElementById("s3CommEffRange").value = s3.comm_efficiency;
  document.getElementById("s3CommEffPctNote").textContent = `${(s3.comm_efficiency * 100).toFixed(1)}%`;

  renderS3UnitMixInputs();
}

function renderS3UnitMixInputs() {
  const tbody = document.getElementById("s3UnitMixTbody");
  const rows = state.s3.unit_mix || [];

  tbody.innerHTML = rows
    .map((r, idx) => {
      const isRes = r.asset_class === "Residential";
      const enabledBySplit = isRes ? state.s3.residential_bua_pct > 0 : state.s3.commercial_bua_pct > 0;
      const rowDisabled = !enabledBySplit;
      return `
      <tr class="${rowDisabled ? "opacity-45 bg-slate-50" : "hover:bg-slate-50"}">
        <td class="p-2">
          <input type="checkbox" class="s3-mix-active h-4 w-4 rounded border-slate-300 text-blue-800" data-idx="${idx}" ${r.active && enabledBySplit ? "checked" : ""} ${rowDisabled ? "disabled" : ""} />
        </td>
        <td class="p-2 font-semibold text-slate-900">
          ${r.config}
          <div class="text-[10px] font-normal text-slate-500">${isRes ? "Res" : "Comm"}</div>
        </td>
        <td class="p-2 text-right">
          <input type="number" min="0" max="100" step="0.5" data-idx="${idx}" class="s3-mix-share form-input py-1 px-2 w-16 text-right tabular-nums inline-block" value="${r.share_pct}" ${!r.active || rowDisabled ? "disabled" : ""} />
        </td>
        <td class="p-2 text-right">
          <input type="number" min="100" max="10000" step="10" data-idx="${idx}" class="s3-mix-size form-input py-1 px-2 w-20 text-right tabular-nums inline-block" value="${r.avg_carpet_sqft}" ${!r.active || rowDisabled ? "disabled" : ""} />
        </td>
        <td class="p-2 text-right font-semibold text-slate-900" data-s3-units="${idx}">—</td>
        <td class="p-2 text-right text-slate-700" data-s3-carpet="${idx}">—</td>
        <td class="p-2 text-right text-emerald-800 font-medium">${fmtInr(r.igr_rate_sqft)}</td>
        <td class="p-2 text-right text-slate-700" data-s3-ticket="${idx}">—</td>
      </tr>`;
    })
    .join("");

  tbody.querySelectorAll(".s3-mix-active").forEach((cb) => {
    cb.addEventListener("change", (e) => {
      const idx = Number(e.target.dataset.idx);
      const row = state.s3.unit_mix[idx];
      row.active = e.target.checked;
      if (!row.active) {
        row.share_pct = 0;
      } else if (row.share_pct <= 0) {
        row.share_pct = row.asset_class === "Commercial/Retail" ? 100 : 20;
      }
      renderS3UnitMixInputs();
      scheduleSection3Evaluate();
    });
  });

  tbody.querySelectorAll(".s3-mix-share").forEach((inp) => {
    inp.addEventListener("input", (e) => {
      const idx = Number(e.target.dataset.idx);
      const v = parseFloat(e.target.value);
      state.s3.unit_mix[idx].share_pct = Number.isNaN(v) ? 0 : v;
      scheduleSection3Evaluate();
    });
  });

  tbody.querySelectorAll(".s3-mix-size").forEach((inp) => {
    inp.addEventListener("input", (e) => {
      const idx = Number(e.target.dataset.idx);
      const v = parseFloat(e.target.value);
      if (!Number.isNaN(v) && v >= 100) {
        state.s3.unit_mix[idx].avg_carpet_sqft = v;
        scheduleSection3Evaluate();
      }
    });
  });
}

function normalizeS3UnitMix() {
  for (const ac of ["Residential", "Commercial/Retail"]) {
    const activeRows = state.s3.unit_mix.filter((r) => r.active && r.asset_class === ac);
    if (!activeRows.length) continue;
    const tot = activeRows.reduce((acc, r) => acc + (Number(r.share_pct) || 0), 0);
    if (tot <= 0) {
      const eq = Math.round((100 / activeRows.length) * 10) / 10;
      activeRows.forEach((r) => { r.share_pct = eq; });
    } else {
      activeRows.forEach((r) => {
        r.share_pct = Math.round(((Number(r.share_pct) || 0) / tot) * 1000) / 10;
      });
    }
    const diff = Math.round((100 - activeRows.reduce((a, r) => a + r.share_pct, 0)) * 10) / 10;
    if (diff !== 0) {
      const biggest = activeRows.reduce((a, b) => (a.share_pct >= b.share_pct ? a : b));
      biggest.share_pct = Math.round((biggest.share_pct + diff) * 10) / 10;
    }
  }
  renderS3UnitMixInputs();
}

function renderSection3Evaluation(res) {
  const cp = res.checkpoint;
  if (!cp) return;
  const area = cp.area_statement;
  const ms = cp.mix_summary;
  const isRedev = cp.scenario === "redevelopment";
  const isJvArea = area.landowner_area_share_pct > 0;

  // Update calculated cells in unit mix table without rebuilding inputs
  (cp.unit_mix || []).forEach((r, idx) => {
    const uEl = document.querySelector(`[data-s3-units="${idx}"]`);
    const cEl = document.querySelector(`[data-s3-carpet="${idx}"]`);
    const tEl = document.querySelector(`[data-s3-ticket="${idx}"]`);
    if (uEl) uEl.textContent = r.active ? fmtNum(r.units) : "—";
    if (cEl) cEl.textContent = r.active ? fmtNum(r.reconciled_carpet_sqft, 0) : "—";
    if (tEl) tEl.textContent = r.active ? `₹${r.avg_ticket_cr.toFixed(2)} Cr` : "—";
  });

  // Share sum badge
  const sumBadge = document.getElementById("s3ShareSumBadge");
  const resOk = area.res_sale_bua_sqft <= 0 || Math.abs(ms.res_active_share_sum - 100) <= 0.5;
  const commOk = area.comm_sale_bua_sqft <= 0 || Math.abs(ms.comm_active_share_sum - 100) <= 0.5;
  sumBadge.className = `badge ${resOk && commOk ? "badge-igr" : "bg-rose-100 text-rose-800"}`;
  const parts = [];
  if (area.res_sale_bua_sqft > 0) parts.push(`Res: ${ms.res_active_share_sum}%`);
  if (area.comm_sale_bua_sqft > 0) parts.push(`Comm: ${ms.comm_active_share_sum}%`);
  sumBadge.textContent = parts.join(" · ") || "0%";

  // JV Area Share banner
  const jvBox = document.getElementById("s3JvAreaBox");
  jvBox.classList.toggle("hidden", !isJvArea);
  if (isJvArea) {
    document.getElementById("s3JvAreaNote").textContent =
      `Landowner takes ${area.landowner_area_share_pct}% of gross RERA carpet area before developer unit mix.`;
    document.getElementById("s3JvAreaCarpetDeducted").textContent =
      `− ${fmtNum(area.landowner_total_carpet_sqft, 0)} sf`;
  }

  // Area Statement Waterfall
  document.getElementById("asPlotArea").textContent = `${fmtNum(area.plot_area_sqft, 0)} sf`;
  document.getElementById("asFsi").textContent = `${area.total_sanctioned_fsi.toFixed(2)}x`;
  document.getElementById("asTotalBua").textContent = `${fmtNum(area.total_permissible_bua_sqft, 0)} sf`;
  document.getElementById("asRehabRow").classList.toggle("hidden", !isRedev);
  document.getElementById("asRehabBua").textContent = `− ${fmtNum(area.rehab_bua_sqft, 0)} sf`;
  document.getElementById("asSaleBua").textContent = `${fmtNum(area.developer_sale_bua_sqft, 0)} sf`;
  document.getElementById("asCommonBua").textContent = `− ${fmtNum(area.non_carpet_common_bua_sqft, 0)} sf`;
  document.getElementById("asGrossCarpet").textContent = `${fmtNum(area.total_gross_sale_carpet_sqft, 0)} sf`;
  document.getElementById("asLandownerRow").classList.toggle("hidden", !isJvArea);
  document.getElementById("asLandownerCarpet").textContent = `− ${fmtNum(area.landowner_total_carpet_sqft, 0)} sf`;
  document.getElementById("asNetDevCarpet").textContent = `${fmtNum(area.net_dev_saleable_carpet_sqft, 0)} sf`;
  document.getElementById("asReconciledCarpet").textContent = `${fmtNum(area.reconciled_dev_carpet_sqft, 0)} sf`;

  // Mix Bar & GDV Preview
  const colors = {
    "1BHK": "#0284c7",
    "2BHK": "#1e40af",
    "3BHK": "#059669",
    "4BHK": "#7c3aed",
    Retail: "#d97706",
  };
  const activeRows = (cp.unit_mix || []).filter((r) => r.active && r.reconciled_carpet_sqft > 0);
  const totRec = activeRows.reduce((a, r) => a + r.reconciled_carpet_sqft, 0) || 1;
  document.getElementById("s3MixBar").innerHTML = activeRows
    .map(
      (r) =>
        `<div style="width:${((r.reconciled_carpet_sqft / totRec) * 100).toFixed(1)}%;background:${colors[r.config] || "#64748b"}" title="${r.config}: ${r.units} units"></div>`
    )
    .join("");
  document.getElementById("s3MixLegend").innerHTML = activeRows
    .map(
      (r) =>
        `<span class="inline-flex items-center gap-1"><span class="w-2 h-2 rounded-full" style="background:${colors[r.config] || "#64748b"}"></span>${r.config}: <strong>${r.units}</strong></span>`
    )
    .join("");

  document.getElementById("msTotalUnits").textContent = fmtNum(ms.total_units);
  document.getElementById("msAvgTicket").textContent = `Avg Ticket: ₹${ms.avg_ticket_cr.toFixed(2)} Cr`;
  document.getElementById("msBaseGdv").textContent = `₹${ms.indicative_gdv_cr.toFixed(2)} Cr`;
  document.getElementById("msBlendedPrice").textContent = `Blended: ${fmtInr(ms.blended_price_sqft)}/sf`;

  const wBox = document.getElementById("s3WarningsBox");
  if (res.warnings && res.warnings.length > 0) {
    wBox.classList.remove("hidden");
    wBox.innerHTML = res.warnings
      .map((w) => `<div class="p-2.5 rounded-lg bg-amber-50 border border-amber-200 text-xs text-amber-900"><strong>Note:</strong> ${w}</div>`)
      .join("");
  } else {
    wBox.classList.add("hidden");
  }

  const eBox = document.getElementById("s3ErrorsBox");
  if (res.errors && res.errors.length > 0) {
    eBox.classList.remove("hidden");
    eBox.innerHTML = res.errors
      .map((e) => `<div class="p-2 rounded-lg bg-rose-50 border border-rose-200 text-xs text-rose-800">${e.message}</div>`)
      .join("");
  } else {
    eBox.classList.add("hidden");
  }
}

async function handleRunS3Check() {
  const btn = document.getElementById("btnRunS3Check");
  const btnTxt = document.getElementById("s3AiBtnText");
  const body = document.getElementById("s3AiBody");
  const verdictEl = document.getElementById("s3AiVerdict");

  btn.disabled = true;
  btnTxt.textContent = "Analyzing with Groq...";

  try {
    const res = await fetchJson("/api/ai/section3-check", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        section1: buildPayload(),
        section2: state.s2,
        section3: state.s3,
      }),
    });
    const a = res.analysis;
    const badgeColor =
      a.verdict_badge === "Market Aligned"
        ? "bg-emerald-100 text-emerald-800"
        : a.verdict_badge === "Ticket Size Stretch"
        ? "bg-amber-100 text-amber-800"
        : "bg-rose-100 text-rose-800";

    verdictEl.className = `badge ${badgeColor}`;
    verdictEl.textContent = a.verdict_badge;
    verdictEl.classList.remove("hidden");

    body.innerHTML = `
      <ul class="space-y-1.5 list-disc pl-4 text-slate-700">
        <li><strong>Mix &amp; Absorption:</strong> ${a.mix_alignment}</li>
        <li><strong>Efficiency &amp; Carpet:</strong> ${a.efficiency_note}</li>
        <li><strong>Pricing Outlook:</strong> ${a.pricing_outlook}</li>
      </ul>
      <div class="pt-1 text-[10px] text-slate-400">Source: ${a.ai_provider}</div>
    `;
  } catch (err) {
    showToast(`Section 3 AI check failed: ${err.message}`);
  } finally {
    btn.disabled = false;
    btnTxt.textContent = "Refresh Groq Product Mix Advisor";
  }
}

// ---------------------------------------------------------------------------
// Section 4: Cost Structure & Statutory Outflows
// ---------------------------------------------------------------------------

async function loadSection4Defaults(notifyIfLoaded = false) {
  const res = await fetchJson("/api/section4/defaults", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      section1: buildPayload(),
      section2: state.s2,
      section3: state.s3,
    }),
  });
  state.s4 = { ...res.defaults };
  syncS4Ui();
  if (notifyIfLoaded && state.activeStep === 4) {
    showToast("Section 4 loaded with regional construction & approval benchmarks.");
  }
}

function scheduleSection4Evaluate() {
  clearTimeout(s4EvalTimer);
  s4EvalTimer = setTimeout(runSection4Evaluate, 80);
}

async function runSection4Evaluate() {
  try {
    const res = await fetchJson("/api/section4/evaluate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        section1: buildPayload(),
        section2: state.s2,
        section3: state.s3,
        section4: state.s4,
      }),
    });
    state.s4Evaluation = res;
    renderSection4Evaluation(res);
  } catch (err) {
    console.error("Section 4 evaluate failed:", err);
  }
}

function syncS4Ui() {
  const s4 = state.s4;
  const cp3 = state.s3Evaluation?.checkpoint;
  const cp2 = state.s2Evaluation?.checkpoint;
  const cp1 = state.lastEvaluation?.checkpoint;
  if (!cp3 || !cp2 || !cp1) return;

  const isRedev = cp1.scenario === "redevelopment";
  const acq = cp1.branch_metrics.acquisition_structure;
  const area = cp3.area_statement;
  const ms = cp3.mix_summary;

  document.getElementById("s4ContextSummary").textContent =
    `${isRedev ? "Redevelopment" : "Greenfield"} · ${cp1.micro_market} · Total BUA ${fmtNum(area.total_permissible_bua_sqft)} sf · Dev Sale Carpet ${fmtNum(area.net_dev_saleable_carpet_sqft)} sf · Base GDV ₹${ms.indicative_gdv_cr.toFixed(2)} Cr`;

  if (isRedev) {
    document.getElementById("s4InheritedLand").textContent = "₹0.00 Cr (Society Redevelopment)";
  } else if (acq === "outright") {
    document.getElementById("s4InheritedLand").textContent = `₹${cp1.branch_metrics.total_acquisition_cr.toFixed(2)} Cr (Outright incl. SD)`;
  } else {
    document.getElementById("s4InheritedLand").textContent =
      `JV Deposit ₹${cp1.branch_metrics.refundable_deposit_cr.toFixed(2)} Cr (${cp1.branch_metrics.landowner_share_pct}% share)`;
  }

  document.getElementById("s4InheritedFsiPrem").textContent =
    `₹${cp2.statutory_outflows.total_fsi_tdr_premium_cr.toFixed(2)} Cr (Paid FSI + TDR + Fungible)`;

  document.getElementById("s4JdaSdGroup").classList.toggle("hidden", isRedev || acq === "outright");
  document.getElementById("s4RehabHardGroup").classList.toggle("hidden", !isRedev);
  document.getElementById("s4SaleCommHardGroup").classList.toggle("hidden", area.comm_sale_bua_sqft <= 0);
  document.getElementById("s4MemberSummaryBox").classList.toggle("hidden", !isRedev);

  document.getElementById("s4RehabBuaTag").textContent = `On ${fmtNum(area.rehab_bua_sqft)} sf Rehab BUA`;
  document.getElementById("s4ResBuaTag").textContent = `On ${fmtNum(area.res_sale_bua_sqft)} sf Res BUA`;
  document.getElementById("s4CommBuaTag").textContent = `On ${fmtNum(area.comm_sale_bua_sqft)} sf Comm BUA`;

  if (isRedev) {
    const m = cp2.member_outflows;
    document.getElementById("s4MemberLine").textContent =
      `Total ₹${m.total_member_outflows_cr.toFixed(2)} Cr (Corpus ₹${m.corpus_total_cr.toFixed(2)} Cr · Transit Rent ₹${m.rent_total_cr.toFixed(2)} Cr · Shifting & PAAA SD ₹${(m.shifting_brokerage_cr + m.rehab_paaa_stamp_duty_cr).toFixed(2)} Cr) — ₹${m.q0_upfront_member_outflows_cr.toFixed(2)} Cr upfront at Q0.`;
  }

  document.getElementById("s4JdaStampDuty").value = s4.jda_stamp_duty_pct ?? 5.0;
  document.getElementById("s4ApprovalFees").value = s4.approval_fees_sqft_bua ?? 300;
  document.getElementById("s4StatUpfrontPct").value = s4.statutory_upfront_pct ?? 50;
  document.getElementById("s4RehabHardCost").value = s4.rehab_hard_cost_sqft ?? 3000;
  document.getElementById("s4SaleResHardCost").value = s4.sale_res_hard_cost_sqft ?? 3500;
  document.getElementById("s4SaleCommHardCost").value = s4.sale_comm_hard_cost_sqft ?? 4000;
  document.getElementById("s4SoftCostPct").value = s4.soft_cost_pct ?? 10;
  document.getElementById("s4ContingencyPct").value = s4.contingency_pct ?? 5;
  document.getElementById("s4MarketingPct").value = s4.marketing_pct ?? 3.5;
}

function renderSection4Evaluation(res) {
  const cp = res.checkpoint;
  if (!cp) return;
  const cb = cp.cost_breakdown;
  const q0 = cp.q0_cash_breakdown;
  const ue = cp.unit_economics;
  const isRedev = cp.scenario === "redevelopment";

  document.getElementById("s4MarketingPreview").textContent =
    `₹${cb.est_marketing_cr.toFixed(2)} Cr (${state.s4.marketing_pct}% of ₹${ue.gross_base_gdv_cr.toFixed(2)} Cr Base GDV)`;

  const slices = [
    { label: "Land/JDA", val: cb.land_or_jda_cr, pct: cb.land_or_jda_pct, color: "#4f46e5" },
    { label: "Approvals/FSI", val: cb.total_statutory_cr, pct: cb.total_statutory_pct, color: "#0284c7" },
    { label: "Members", val: cb.member_outflows_cr, pct: cb.member_outflows_pct, color: "#d97706" },
    { label: "Rehab Const", val: cb.rehab_total_const_cr, pct: cb.rehab_total_const_pct, color: "#f59e0b" },
    { label: "Sale Const", val: cb.sale_total_const_cr, pct: cb.sale_total_const_pct, color: "#1e40af" },
    { label: "Mktg", val: cb.est_marketing_cr, pct: cb.est_marketing_pct, color: "#059669" },
  ].filter((x) => x.val > 0);

  document.getElementById("s4CostBar").innerHTML = slices
    .map((x) => `<div style="width:${x.pct}%;background:${x.color}" title="${x.label}: ₹${x.val.toFixed(2)} Cr (${x.pct}%)"></div>`)
    .join("");
  document.getElementById("s4CostLegend").innerHTML = slices
    .map((x) => `<span class="inline-flex items-center gap-1"><span class="w-2 h-2 rounded-full" style="background:${x.color}"></span>${x.label} ${x.pct}%</span>`)
    .join("");

  document.getElementById("cbLandRow").classList.toggle("hidden", isRedev);
  document.getElementById("cbLand").textContent = `₹${cb.land_or_jda_cr.toFixed(2)} Cr (${cb.land_or_jda_pct}%)`;
  document.getElementById("cbStat").textContent = `₹${cb.total_statutory_cr.toFixed(2)} Cr (${cb.total_statutory_pct}%)`;
  document.getElementById("cbMemberRow").classList.toggle("hidden", !isRedev);
  document.getElementById("cbMember").textContent = `₹${cb.member_outflows_cr.toFixed(2)} Cr (${cb.member_outflows_pct}%)`;
  document.getElementById("cbRehabConstRow").classList.toggle("hidden", !isRedev);
  document.getElementById("cbRehabConst").textContent = `₹${cb.rehab_total_const_cr.toFixed(2)} Cr (${cb.rehab_total_const_pct}%)`;
  document.getElementById("cbSaleConst").textContent = `₹${cb.sale_total_const_cr.toFixed(2)} Cr (${cb.sale_total_const_pct}%)`;
  document.getElementById("cbMktg").textContent = `₹${cb.est_marketing_cr.toFixed(2)} Cr (${cb.est_marketing_pct}%)`;
  document.getElementById("cbTotalCost").textContent = `₹${cb.total_unlevered_cost_cr.toFixed(2)} Cr`;

  document.getElementById("ueCostPerCarpet").textContent = `${fmtInr(ue.all_in_cost_per_dev_carpet_sqft)}/sf`;
  document.getElementById("ueConstPerBua").textContent = `Const/BUA: ${fmtInr(ue.const_cost_per_total_bua_sqft)}/sf`;
  const mEl = document.getElementById("ueMarginPct");
  mEl.textContent = `${ue.pre_finance_margin_pct.toFixed(1)}%`;
  mEl.className = `text-sm font-bold mt-0.5 ${ue.pre_finance_margin_pct < 15 ? "text-rose-700" : "text-emerald-950"}`;
  document.getElementById("ueMarginCr").textContent = `₹${ue.pre_finance_margin_cr.toFixed(2)} Cr (pre-Esc/IDC)`;

  document.getElementById("q0TotalCash").textContent = `₹${q0.q0_upfront_cash_cr.toFixed(2)} Cr`;
  const q0Parts = [];
  if (q0.q0_land_or_deposit_cr > 0) q0Parts.push(`Land/Deposit ₹${q0.q0_land_or_deposit_cr.toFixed(2)} Cr`);
  if (q0.q0_statutory_cr > 0) q0Parts.push(`Approvals ₹${q0.q0_statutory_cr.toFixed(2)} Cr`);
  if (q0.q0_member_cr > 0) q0Parts.push(`Members ₹${q0.q0_member_cr.toFixed(2)} Cr`);
  document.getElementById("q0CashDetail").textContent = q0Parts.join(" + ") || "Minimal Q0 cash";

  const wBox = document.getElementById("s4WarningsBox");
  if (res.warnings && res.warnings.length > 0) {
    wBox.classList.remove("hidden");
    wBox.innerHTML = res.warnings
      .map((w) => `<div class="p-2.5 rounded-lg bg-amber-50 border border-amber-200 text-xs text-amber-900"><strong>Note:</strong> ${w}</div>`)
      .join("");
  } else {
    wBox.classList.add("hidden");
  }

  const eBox = document.getElementById("s4ErrorsBox");
  if (res.errors && res.errors.length > 0) {
    eBox.classList.remove("hidden");
    eBox.innerHTML = res.errors
      .map((e) => `<div class="p-2 rounded-lg bg-rose-50 border border-rose-200 text-xs text-rose-800">${e.message}</div>`)
      .join("");
  } else {
    eBox.classList.add("hidden");
  }
}

async function handleRunS4Check() {
  const btn = document.getElementById("btnRunS4Check");
  const btnTxt = document.getElementById("s4AiBtnText");
  const body = document.getElementById("s4AiBody");
  const verdictEl = document.getElementById("s4AiVerdict");

  btn.disabled = true;
  btnTxt.textContent = "Auditing with Groq...";

  try {
    const res = await fetchJson("/api/ai/section4-check", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        section1: buildPayload(),
        section2: state.s2,
        section3: state.s3,
        section4: state.s4,
      }),
    });
    const a = res.analysis;
    const badgeColor =
      a.verdict_badge === "Healthy Cushion"
        ? "bg-emerald-100 text-emerald-800"
        : a.verdict_badge === "Cost Heavy"
        ? "bg-rose-100 text-rose-800"
        : "bg-amber-100 text-amber-800";

    verdictEl.className = `badge ${badgeColor}`;
    verdictEl.textContent = a.verdict_badge;
    verdictEl.classList.remove("hidden");

    body.innerHTML = `
      <ul class="space-y-1.5 list-disc pl-4 text-slate-700">
        <li><strong>Cost vs. Realization:</strong> ${a.cost_cushion}</li>
        <li><strong>Cash Intensity:</strong> ${a.cash_intensity}</li>
        <li><strong>Financing Prep:</strong> ${a.financing_prep}</li>
      </ul>
      <div class="pt-1 text-[10px] text-slate-400">Source: ${a.ai_provider}</div>
    `;
  } catch (err) {
    showToast(`Section 4 AI audit failed: ${err.message}`);
  } finally {
    btn.disabled = false;
    btnTxt.textContent = "Refresh Groq Cost Audit";
  }
}

// ---------------------------------------------------------------------------
// Section 5: Revenue, Phasing, Sales Velocity & Financing
// ---------------------------------------------------------------------------

async function loadSection5Defaults(notifyIfLoaded = false) {
  const res = await fetchJson("/api/section5/defaults", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      section1: buildPayload(),
      section2: state.s2,
      section3: state.s3,
      section4: state.s4,
    }),
  });
  state.s5 = { ...res.defaults };
  syncS5Ui();
  if (notifyIfLoaded && state.activeStep === 5) {
    showToast("Section 5 loaded with IGR pricing/escalation & RERA velocity defaults.");
  }
}

function scheduleSection5Evaluate() {
  clearTimeout(s5EvalTimer);
  s5EvalTimer = setTimeout(runSection5Evaluate, 90);
}

async function runSection5Evaluate() {
  try {
    const res = await fetchJson("/api/section5/evaluate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        section1: buildPayload(),
        section2: state.s2,
        section3: state.s3,
        section4: state.s4,
        section5: state.s5,
      }),
    });
    state.s5Evaluation = res;
    renderSection5Evaluation(res);
  } catch (err) {
    console.error("Section 5 evaluate failed:", err);
  }
}

function syncS5Ui() {
  const s5 = state.s5;
  const cp4 = state.s4Evaluation?.checkpoint;
  const cp3 = state.s3Evaluation?.checkpoint;
  if (!cp4 || !cp3) return;

  const area = cp3.area_statement;
  document.getElementById("s5ContextSummary").textContent =
    `${cp4.scenario === "redevelopment" ? "Redevelopment" : "Greenfield"} · ${cp4.micro_market} · Dev Carpet ${fmtNum(area.net_dev_saleable_carpet_sqft)} sf · Pre-Finance Cost ₹${cp4.cost_breakdown.total_unlevered_cost_cr.toFixed(2)} Cr · Q0 Cash ₹${cp4.q0_cash_breakdown.q0_upfront_cash_cr.toFixed(2)} Cr`;

  document.getElementById("s5ResPriceGroup").classList.toggle("hidden", area.dev_res_carpet_sqft <= 0);
  document.getElementById("s5CommPriceGroup").classList.toggle("hidden", area.dev_comm_carpet_sqft <= 0);

  document.getElementById("s5BaseResPrice").value = s5.base_res_price_sqft ?? 20000;
  document.getElementById("s5BaseCommPrice").value = s5.base_comm_price_sqft ?? 28000;
  document.getElementById("s5PriceEsc").value = s5.price_escalation_pa_pct ?? 6.0;
  document.getElementById("s5ConstQtrs").value = s5.construction_quarters ?? 14;
  document.getElementById("s5LaunchPct").value = s5.launch_presales_pct ?? 15;
  document.getElementById("s5QtrAbsPct").value = s5.quarterly_absorption_pct ?? 8.0;
  document.getElementById("s5DebtRatio").value = s5.debt_ratio_pct ?? 45;
  document.getElementById("s5IntRate").value = s5.interest_rate_pa_pct ?? 12.0;
  document.getElementById("s5Wacc").value = s5.wacc_hurdle_pa_pct ?? 15.0;
  document.getElementById("s5TaxRate").value = s5.tax_rate_pct ?? 25.17;

  document.querySelectorAll("[data-coll]").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.coll === (s5.collection_mode || "milestone"));
  });
}

function renderSection5Evaluation(res) {
  const cp = res.checkpoint;
  if (!cp) return;
  const hor = cp.horizon;
  const rev = cp.revenue_summary;
  const cm = cp.cost_and_margin;
  const rf = cp.returns_and_funding;
  const isJvRev = cp.acquisition_structure === "jv_revenue_share";

  document.getElementById("s5HorizonBadge").textContent = `${hor.total_quarters} Qtrs`;
  document.getElementById("s5HorizonNote").textContent =
    `Construction: ${hor.construction_quarters} Qtrs (${(hor.construction_quarters / 4).toFixed(1)} yrs) · 100% Sellout: Q${hor.sellout_quarters}`;

  document.getElementById("s5GrossGdv").textContent =
    `₹${rev.gross_escalated_gdv_cr.toFixed(2)} Cr (+₹${rev.escalation_lift_cr.toFixed(2)} Cr esc.)`;
  document.getElementById("s5DevShareRow").classList.toggle("hidden", !isJvRev);
  document.getElementById("s5DevRev").textContent = `₹${rev.dev_escalated_rev_cr.toFixed(2)} Cr`;
  document.getElementById("s5UnlevCost").textContent = `₹${cm.total_unlevered_cost_cr.toFixed(2)} Cr`;
  document.getElementById("s5Idc").textContent = `₹${cm.total_idc_cr.toFixed(2)} Cr`;
  document.getElementById("s5Tax").textContent = `₹${cm.total_tax_cr.toFixed(2)} Cr`;

  document.getElementById("s5GrossMargin").textContent = `${cm.gross_margin_pct.toFixed(1)}% (₹${cm.gross_profit_cr.toFixed(1)} Cr)`;
  const nmEl = document.getElementById("s5NetMargin");
  nmEl.textContent = `${cm.net_margin_pct.toFixed(1)}% (₹${cm.net_profit_cr.toFixed(1)} Cr)`;
  nmEl.className = `text-sm font-bold ${cm.net_margin_pct < 12 ? "text-rose-700" : "text-emerald-950"}`;

  document.getElementById("s5ProjIrr").textContent =
    rf.project_irr_pct !== null ? `${rf.project_irr_pct.toFixed(1)}%` : "N/A";
  document.getElementById("s5EqIrr").textContent =
    rf.equity_irr_pct !== null ? `${rf.equity_irr_pct.toFixed(1)}%` : "N/A";
  const npvEl = document.getElementById("s5Npv");
  npvEl.textContent = `₹${rf.project_npv_cr.toFixed(2)} Cr`;
  npvEl.className = `text-sm font-bold mt-0.5 ${rf.project_npv_cr < 0 ? "text-rose-700" : "text-emerald-800"}`;

  document.getElementById("s5Payback").textContent =
    rf.payback_quarters !== null ? `Q${rf.payback_quarters} (${rf.payback_years} yrs)` : "Beyond Horizon";
  document.getElementById("s5PeakEq").textContent =
    `₹${rf.peak_equity_funding_cr.toFixed(2)} Cr (${rf.equity_peak_quarter})`;
  document.getElementById("s5PeakDebt").textContent =
    `₹${rf.peak_debt_cr.toFixed(2)} Cr (Cap ₹${rf.max_debt_facility_cr.toFixed(1)})`;
  document.getElementById("s5UnlevPeakNote").textContent =
    `Unlev Peak: ₹${rf.peak_unlevered_funding_cr.toFixed(1)} Cr (${rf.unlevered_peak_quarter})`;

  // Render mini quarterly equity cash flow bars
  const sched = cp.schedule || [];
  const maxAbs = Math.max(...sched.map((r) => Math.abs(r.equity_cf_cr)), 1);
  document.getElementById("s5CfBars").innerHTML = sched
    .map((r) => {
      const hPct = Math.max(8, Math.round((Math.abs(r.equity_cf_cr) / maxAbs) * 100));
      const color = r.equity_cf_cr >= 0 ? "bg-emerald-600" : "bg-rose-500";
      return `<div class="flex-1 h-full flex items-end justify-center" title="${r.label}: Equity CF ₹${r.equity_cf_cr.toFixed(2)} Cr | Cum ₹${r.cum_equity_cr.toFixed(2)} Cr">
        <div class="w-full rounded-t-sm ${color}" style="height:${hPct}%"></div>
      </div>`;
    })
    .join("");

  const wBox = document.getElementById("s5WarningsBox");
  if (res.warnings && res.warnings.length > 0) {
    wBox.classList.remove("hidden");
    wBox.innerHTML = res.warnings
      .map((w) => `<div class="p-2.5 rounded-lg bg-amber-50 border border-amber-200 text-xs text-amber-900"><strong>Note:</strong> ${w}</div>`)
      .join("");
  } else {
    wBox.classList.add("hidden");
  }

  const eBox = document.getElementById("s5ErrorsBox");
  if (res.errors && res.errors.length > 0) {
    eBox.classList.remove("hidden");
    eBox.innerHTML = res.errors
      .map((e) => `<div class="p-2 rounded-lg bg-rose-50 border border-rose-200 text-xs text-rose-800">${e.message}</div>`)
      .join("");
  } else {
    eBox.classList.add("hidden");
  }
}

async function handleRunS5Check() {
  const btn = document.getElementById("btnRunS5Check");
  const btnTxt = document.getElementById("s5AiBtnText");
  const body = document.getElementById("s5AiBody");
  const verdictEl = document.getElementById("s5AiVerdict");

  btn.disabled = true;
  btnTxt.textContent = "Analyzing with Groq...";

  try {
    const res = await fetchJson("/api/ai/section5-check", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        section1: buildPayload(),
        section2: state.s2,
        section3: state.s3,
        section4: state.s4,
        section5: state.s5,
      }),
    });
    const a = res.analysis;
    const badgeColor =
      a.verdict_badge === "Investable"
        ? "bg-emerald-100 text-emerald-800"
        : a.verdict_badge === "Sub-Hurdle"
        ? "bg-rose-100 text-rose-800"
        : "bg-amber-100 text-amber-800";

    verdictEl.className = `badge ${badgeColor}`;
    verdictEl.textContent = a.verdict_badge;
    verdictEl.classList.remove("hidden");

    body.innerHTML = `
      <ul class="space-y-1.5 list-disc pl-4 text-slate-700">
        <li><strong>Returns &amp; NPV:</strong> ${a.return_profile}</li>
        <li><strong>Velocity &amp; Debt:</strong> ${a.velocity_and_debt}</li>
        <li><strong>Optimization Tip:</strong> ${a.optimization_tip}</li>
      </ul>
      <div class="pt-1 text-[10px] text-slate-400">Source: ${a.ai_provider}</div>
    `;
  } catch (err) {
    showToast(`Section 5 AI check failed: ${err.message}`);
  } finally {
    btn.disabled = false;
    btnTxt.textContent = "Refresh Groq Financing Analysis";
  }
}

// ---------------------------------------------------------------------------
// Section 6: Executive Dashboard, Sensitivity & Quick-Analysis
// ---------------------------------------------------------------------------

async function runSection6Evaluate() {
  const res = await fetchJson("/api/section6/evaluate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      section1: buildPayload(),
      section2: state.s2,
      section3: state.s3,
      section4: state.s4,
      section5: state.s5,
    }),
  });
  state.s6Evaluation = res;
  renderSection6Dashboard(res);
}

async function handleQuickAnalyze() {
  const text = document.getElementById("aiBriefInput").value.trim();
  if (!text) {
    showToast("Enter a site brief or click one of the example prompts first.");
    return;
  }
  const btn = document.getElementById("btnQuickAnalyze");
  const txt = document.getElementById("quickAnalyzeBtnText");
  btn.disabled = true;
  txt.textContent = "Running Full Model...";

  try {
    const res = await fetchJson("/api/quick-analyze", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ brief: text }),
    });
    const s6 = res.section6;
    const ri = s6.resolved_inputs;
    Object.assign(state, ri.section1);
    state.s2 = { ...ri.section2 };
    state.s3 = JSON.parse(JSON.stringify(ri.section3));
    state.s4 = { ...ri.section4 };
    state.s5 = { ...ri.section5 };
    state.s1Signature = currentS1Signature();
    state.s12Signature = currentS12Signature();
    state.s123LocSignature = state.location_id;
    state.s1234LocSignature = state.location_id;

    syncUiFromState();
    await loadMarketContext(state.location_id);
    await runEvaluate();
    const defs2 = await fetchJson("/api/section2/defaults", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(buildPayload()),
    });
    state.s2Caps = defs2.caps;
    state.s2Rates = defs2.statutory_unit_rates;
    await runSection2Evaluate();
    await runSection3Evaluate();
    await runSection4Evaluate();
    await runSection5Evaluate();

    state.s6Evaluation = s6;
    renderSection6Dashboard(s6);

    state.activeStep = 6;
    document.getElementById("section1View").classList.add("hidden");
    document.getElementById("section2View").classList.add("hidden");
    document.getElementById("section3View").classList.add("hidden");
    document.getElementById("section4View").classList.add("hidden");
    document.getElementById("section5View").classList.add("hidden");
    document.getElementById("section6View").classList.remove("hidden");
    ["stepBtn1", "stepBtn2", "stepBtn3", "stepBtn4", "stepBtn5", "stepBtn6"].forEach((id, idx) => {
      document.getElementById(id).className =
        `step-item cursor-pointer ${idx === 5 ? "active" : "upcoming hover:bg-slate-100"}`;
    });
    window.scrollTo({ top: 0, behavior: "smooth" });
    showToast(`Quick-Analysis complete (${res.parsed_brief.ai_provider}).`);
  } catch (err) {
    showToast(`Quick-Analysis failed: ${err.message}`);
  } finally {
    btn.disabled = false;
    txt.textContent = "Instant Quick-Analysis →";
  }
}

function renderSection6Dashboard(res) {
  const es = res.executive_summary;
  if (!es) return;

  const isRedev = es.scenario === "redevelopment";
  const area = es.area_statement;
  const rc = es.revenue_and_cost;
  const rf = es.returns_and_funding;
  const hor = es.horizon;
  const ms = es.mix_summary;

  document.getElementById("s6ScenarioTag").textContent = isRedev ? "Track 2 · Redevelopment" : "Track 1 · Greenfield";
  document.getElementById("s6RegimeTag").textContent = es.regime;
  const acqEl = document.getElementById("s6AcqTag");
  if (!isRedev && es.acquisition_structure) {
    acqEl.textContent = es.acquisition_structure.replace(/_/g, " ").toUpperCase();
    acqEl.classList.remove("hidden");
  } else {
    acqEl.classList.add("hidden");
  }
  document.getElementById("s6ProjectTitle").textContent = es.project_name;
  document.getElementById("s6SubLine").textContent =
    `${es.micro_market} · ${fmtNum(area.plot_area_sqft)} sf Plot · ${es.fsi_stack.total_sanctioned_fsi.toFixed(2)}x FSI · ${hor.construction_quarters} Qtrs Construction · ${hor.sellout_quarters} Qtrs Sellout`;

  // 6 KPI Cards
  const nmEl = document.getElementById("kpiNetMargin");
  nmEl.textContent = `${rc.net_margin_pct.toFixed(1)}%`;
  nmEl.className = `text-xl font-bold mt-1 ${rc.net_margin_pct < 12 ? "text-rose-700" : "text-emerald-700"}`;
  document.getElementById("kpiNetProfitCr").textContent = `Net Profit: ₹${rc.net_profit_cr.toFixed(2)} Cr`;

  document.getElementById("kpiGrossMargin").textContent = `${rc.gross_margin_pct.toFixed(1)}%`;
  document.getElementById("kpiGrossProfitCr").textContent = `Gross: ₹${rc.gross_profit_cr.toFixed(2)} Cr`;

  document.getElementById("kpiProjIrr").textContent = rf.project_irr_pct !== null ? `${rf.project_irr_pct.toFixed(1)}%` : "N/A";
  document.getElementById("kpiWaccNote").textContent = `WACC Hurdle: ${rf.wacc_hurdle_pa_pct}%`;

  document.getElementById("kpiEqIrr").textContent = rf.equity_irr_pct !== null ? `${rf.equity_irr_pct.toFixed(1)}%` : "N/A";
  document.getElementById("kpiPeakDebtNote").textContent = `Peak Debt: ₹${rf.peak_debt_cr.toFixed(2)} Cr`;

  const npvEl = document.getElementById("kpiNpv");
  npvEl.textContent = `₹${rf.project_npv_cr.toFixed(2)} Cr`;
  npvEl.className = `text-xl font-bold mt-1 ${rf.project_npv_cr < 0 ? "text-rose-700" : "text-emerald-700"}`;
  document.getElementById("kpiNpvStatus").textContent = rf.project_npv_cr >= 0 ? "Value Accretive (> WACC)" : "Below WACC Hurdle";

  document.getElementById("kpiPeakEq").textContent = `₹${rf.peak_equity_funding_cr.toFixed(2)} Cr (${rf.equity_peak_quarter})`;
  document.getElementById("kpiPayback").textContent =
    rf.payback_quarters !== null ? `Payback: Q${rf.payback_quarters} (${rf.payback_years} yrs)` : "Payback: Beyond Horizon";

  // Area Statement Waterfall
  document.getElementById("s6UnitsBadge").textContent = `${ms.total_units} Units`;
  const wfRows = [
    ["Plot Area", `${fmtNum(area.plot_area_sqft)} sf`, "text-slate-700"],
    [`Total Permissible FSI (${es.fsi_stack.total_sanctioned_fsi.toFixed(2)}x)`, `${fmtNum(area.total_permissible_bua_sqft)} sf BUA`, "text-slate-900 font-semibold"],
  ];
  if (isRedev) {
    wfRows.push(["Less: Member Rehab BUA", `− ${fmtNum(area.rehab_bua_sqft)} sf`, "text-amber-800 font-semibold"]);
  }
  wfRows.push(
    ["Developer Sale BUA (Construction Basis)", `${fmtNum(area.developer_sale_bua_sqft)} sf`, "text-blue-900 font-semibold"],
    ["Less: Non-Carpet / Circulation BUA", `− ${fmtNum(area.non_carpet_common_bua_sqft)} sf`, "text-slate-500"],
    ["Gross Saleable RERA Carpet", `${fmtNum(area.total_gross_sale_carpet_sqft)} sf`, "text-slate-800"]
  );
  if (area.landowner_area_share_pct > 0) {
    wfRows.push([`Less: Landowner Area Share (${area.landowner_area_share_pct}%)`, `− ${fmtNum(area.landowner_total_carpet_sqft)} sf`, "text-indigo-800 font-semibold"]);
  }
  wfRows.push(["Net Developer Saleable RERA Carpet", `${fmtNum(area.net_dev_saleable_carpet_sqft)} sf`, "text-emerald-800 font-bold bg-emerald-50 px-2 py-1.5 rounded border border-emerald-100"]);

  document.getElementById("s6AreaWaterfall").innerHTML = wfRows
    .map(([lbl, val, cls]) => `<div class="flex justify-between items-center ${cls}"><span>${lbl}</span><span>${val}</span></div>`)
    .join("");

  // Cost & Revenue Breakdown
  document.getElementById("s6EscLiftBadge").textContent = `Esc. Lift: +₹${rc.escalation_lift_cr.toFixed(2)} Cr`;
  const crRows = [
    ["Gross Escalated Sales GDV", `₹${rc.gross_escalated_gdv_cr.toFixed(2)} Cr`, "text-slate-700"],
  ];
  if (rc.jv_rev_share_deduction_cr > 0) {
    crRows.push(["Less: JV Landowner Revenue Share", `− ₹${rc.jv_rev_share_deduction_cr.toFixed(2)} Cr`, "text-indigo-800"]);
  }
  crRows.push(
    ["Developer Net Realizable Revenue", `₹${rc.dev_escalated_rev_cr.toFixed(2)} Cr`, "text-slate-900 font-bold pb-1.5 border-b border-slate-200"],
    ["Land / JDA Stamp Duty", `₹${rc.land_or_jda_cr.toFixed(2)} Cr`, "text-slate-600"],
    ["Statutory Approvals, FSI & TDR", `₹${rc.total_statutory_cr.toFixed(2)} Cr`, "text-slate-600"],
  );
  if (isRedev) {
    crRows.push(
      ["Member Rehab Outflows (Corpus+Rent+Shift+SD)", `₹${rc.member_outflows_cr.toFixed(2)} Cr`, "text-amber-800"],
      ["Rehab Construction Cost", `₹${rc.rehab_total_const_cr.toFixed(2)} Cr`, "text-amber-800"]
    );
  }
  crRows.push(
    ["Saleable Construction Cost", `₹${rc.sale_total_const_cr.toFixed(2)} Cr`, "text-slate-600"],
    ["Marketing & Sales (Escalated)", `₹${rc.total_mktg_escalated_cr.toFixed(2)} Cr`, "text-slate-600"],
    ["Interest During Construction (IDC)", `₹${rc.total_idc_cr.toFixed(2)} Cr`, "text-slate-600"],
    ["Corporate Tax", `₹${rc.total_tax_cr.toFixed(2)} Cr`, "text-slate-600"],
    ["Net Developer Profit (PAT)", `₹${rc.net_profit_cr.toFixed(2)} Cr (${rc.net_margin_pct.toFixed(1)}%)`, "text-emerald-900 font-bold pt-1.5 border-t border-slate-200"]
  );
  document.getElementById("s6CostRevTable").innerHTML = crRows
    .map(([lbl, val, cls]) => `<div class="flex justify-between ${cls}"><span>${lbl}</span><span>${val}</span></div>`)
    .join("");

  // Cash Flow Chart & Schedule
  renderSection6CashFlowChart(es.schedule);
  document.getElementById("s6ScheduleTbody").innerHTML = es.schedule
    .map(
      (r) => `
    <tr class="hover:bg-slate-50">
      <td class="p-2 font-semibold">${r.label}</td>
      <td class="p-2 text-right">${r.booked_pct}%</td>
      <td class="p-2 text-right">${r.cum_booked_pct}%</td>
      <td class="p-2 text-right text-emerald-700">${r.dev_collections_cr.toFixed(2)}</td>
      <td class="p-2 text-right text-slate-700">${r.total_outflows_cr.toFixed(2)}</td>
      <td class="p-2 text-right ${r.unlevered_cf_cr < 0 ? "text-rose-700" : "text-slate-900"}">${r.unlevered_cf_cr.toFixed(2)}</td>
      <td class="p-2 text-right text-blue-800">${r.debt_balance_cr.toFixed(2)}</td>
      <td class="p-2 text-right text-slate-500">${r.interest_cr.toFixed(2)}</td>
      <td class="p-2 text-right text-slate-500">${r.tax_cr.toFixed(2)}</td>
      <td class="p-2 text-right font-semibold ${r.equity_cf_cr < 0 ? "text-rose-700" : "text-emerald-700"}">${r.equity_cf_cr.toFixed(2)}</td>
      <td class="p-2 text-right font-semibold ${r.cum_equity_cr < 0 ? "text-rose-700" : "text-emerald-800"}">${r.cum_equity_cr.toFixed(2)}</td>
    </tr>`
    )
    .join("");

  // Sensitivity Matrix & Stress
  renderSection6SensitivityMatrix();
  renderSection6TrackStress(es.track_stress);
}

function renderSection6CashFlowChart(schedule) {
  const box = document.getElementById("s6CashFlowChart");
  if (!schedule || !schedule.length) {
    box.innerHTML = "";
    return;
  }
  const w = 820;
  const h = 215;
  const padL = 48;
  const padR = 16;
  const padT = 16;
  const padB = 26;
  const plotW = w - padL - padR;
  const plotH = h - padT - padB;

  const allVals = schedule.flatMap((r) => [r.equity_cf_cr, r.cum_equity_cr, r.cum_unlevered_cr]);
  const minY = Math.min(...allVals, -5);
  const maxY = Math.max(...allVals, 10);
  const ySpan = maxY - minY || 1;
  const toY = (v) => padT + ((maxY - v) / ySpan) * plotH;
  const zeroY = toY(0);

  const barStep = plotW / schedule.length;
  const barW = Math.max(6, barStep * 0.56);

  const bars = schedule
    .map((r, i) => {
      const cx = padL + (i + 0.5) * barStep;
      const yVal = toY(r.equity_cf_cr);
      const yTop = Math.min(zeroY, yVal);
      const bh = Math.max(1.5, Math.abs(zeroY - yVal));
      const fill = r.equity_cf_cr >= 0 ? "#10b981" : "#f43f5e";
      return `<rect x="${(cx - barW / 2).toFixed(1)}" y="${yTop.toFixed(1)}" width="${barW.toFixed(1)}" height="${bh.toFixed(1)}" rx="2" fill="${fill}" opacity="0.72"><title>${r.label}: Equity CF ₹${r.equity_cf_cr.toFixed(2)} Cr | Cum Equity ₹${r.cum_equity_cr.toFixed(2)} Cr</title></rect>`;
    })
    .join("");

  const eqPts = schedule
    .map((r, i) => `${(padL + (i + 0.5) * barStep).toFixed(1)},${toY(r.cum_equity_cr).toFixed(1)}`)
    .join(" ");
  const unlevPts = schedule
    .map((r, i) => `${(padL + (i + 0.5) * barStep).toFixed(1)},${toY(r.cum_unlevered_cr).toFixed(1)}`)
    .join(" ");

  const xLabels = schedule
    .map((r, i) => {
      if (schedule.length > 14 && i % 2 !== 0 && i !== schedule.length - 1) return "";
      const cx = padL + (i + 0.5) * barStep;
      return `<text x="${cx.toFixed(1)}" y="${h - 6}" text-anchor="middle" font-size="10" fill="#64748b">${r.label}</text>`;
    })
    .join("");

  box.innerHTML = `
    <div class="flex flex-wrap items-center justify-end gap-4 text-[10px] text-slate-600 mb-1">
      <span class="inline-flex items-center gap-1"><span class="w-2.5 h-2.5 rounded-sm bg-emerald-500"></span>Positive Equity CF</span>
      <span class="inline-flex items-center gap-1"><span class="w-2.5 h-2.5 rounded-sm bg-rose-500"></span>Negative Equity CF</span>
      <span class="inline-flex items-center gap-1"><span class="w-4 h-0.5 bg-indigo-700"></span>Cum. Equity CF</span>
      <span class="inline-flex items-center gap-1"><span class="w-4 h-0.5 border-t-2 border-dashed border-slate-500"></span>Cum. Unlevered CF</span>
    </div>
    <svg viewBox="0 0 ${w} ${h}" class="w-full h-48">
      <line x1="${padL}" y1="${zeroY.toFixed(1)}" x2="${w - padR}" y2="${zeroY.toFixed(1)}" stroke="#94a3b8" stroke-width="1" />
      <text x="${padL - 6}" y="${padT + 8}" text-anchor="end" font-size="10" fill="#64748b">₹${maxY.toFixed(0)}</text>
      <text x="${padL - 6}" y="${zeroY.toFixed(1)}" text-anchor="end" font-size="10" fill="#475569">0</text>
      <text x="${padL - 6}" y="${h - padB}" text-anchor="end" font-size="10" fill="#64748b">₹${minY.toFixed(0)}</text>
      ${bars}
      <polyline fill="none" stroke="#64748b" stroke-width="1.75" stroke-dasharray="4 3" points="${unlevPts}" />
      <polyline fill="none" stroke="#3730a3" stroke-width="2.25" stroke-linecap="round" stroke-linejoin="round" points="${eqPts}" />
      ${xLabels}
    </svg>
  `;
}

function renderSection6SensitivityMatrix() {
  const es = state.s6Evaluation?.executive_summary;
  if (!es) return;
  const sm = es.sensitivity_matrix;
  const metric = state.sensMetric;
  const wacc = es.returns_and_funding.wacc_hurdle_pa_pct || 15;

  const formatCell = (c) => {
    const v = c[metric];
    if (v === null || v === undefined) return "N/A";
    if (metric === "project_npv_cr") return `₹${Number(v).toFixed(1)}`;
    return `${Number(v).toFixed(1)}%`;
  };

  const cellStyle = (c) => {
    if (!c.valid) return "bg-rose-100 text-rose-800";
    const v = c[metric];
    if (v === null || v === undefined) return "bg-rose-100 text-rose-800";
    if (metric === "project_npv_cr") {
      return v >= 15 ? "bg-emerald-100 text-emerald-950" : v >= 0 ? "bg-amber-50 text-amber-900" : "bg-rose-100 text-rose-900";
    }
    if (metric === "net_margin_pct") {
      return v >= 20 ? "bg-emerald-100 text-emerald-950" : v >= 12 ? "bg-amber-50 text-amber-900" : "bg-rose-100 text-rose-900";
    }
    return v >= wacc + 5 ? "bg-emerald-100 text-emerald-950" : v >= wacc ? "bg-amber-50 text-amber-900" : "bg-rose-100 text-rose-900";
  };

  const headerRow = `
    <tr class="bg-slate-100 text-slate-700">
      <th class="p-2 border border-slate-200 text-left">Price \\ Const Cost</th>
      ${sm.cost_deltas.map((cd) => `<th class="p-2 border border-slate-200">${cd > 0 ? `+${cd}%` : `${cd}%`}</th>`).join("")}
    </tr>
  `;

  const bodyRows = sm.rows
    .map(
      (row) => `
    <tr>
      <td class="p-2 border border-slate-200 bg-slate-50 font-semibold text-left text-slate-800">
        Price ${row.price_delta_pct > 0 ? `+${row.price_delta_pct}%` : `${row.price_delta_pct}%`}
      </td>
      ${row.cells
        .map(
          (c) =>
            `<td class="p-2 border border-slate-200 font-semibold ${cellStyle(c)} ${c.is_base ? "ring-2 ring-blue-800 ring-inset" : ""}">${formatCell(c)}</td>`
        )
        .join("")}
    </tr>`
    )
    .join("");

  document.getElementById("s6MatrixTable").innerHTML = `<thead>${headerRow}</thead><tbody>${bodyRows}</tbody>`;
}

function renderSection6TrackStress(ts) {
  const titleEl = document.getElementById("s6StressTitle");
  const subEl = document.getElementById("s6StressSub");
  const bodyEl = document.getElementById("s6StressBody");

  if (ts.type === "redevelopment") {
    titleEl.textContent = "Redevelopment Sensitivity (Extra Area % & Delay)";
    subEl.textContent = "Impact of member free-area concessions and construction/transit-rent delays";
    bodyEl.innerHTML = `
      <div>
        <div class="text-[11px] font-bold text-slate-700 mb-1.5">Extra Free Area % Stress</div>
        <table class="w-full border-collapse text-[11px] border border-slate-200">
          <thead class="bg-slate-50 text-slate-600">
            <tr><th class="p-1.5 text-left">Extra %</th><th class="p-1.5 text-right">Dev Carpet</th><th class="p-1.5 text-right">Peak Eq</th><th class="p-1.5 text-right">Eq IRR</th><th class="p-1.5 text-right">Net %</th></tr>
          </thead>
          <tbody class="divide-y divide-slate-100">
            ${ts.extra_area_stress
              .map(
                (r) => `
              <tr class="${r.is_base ? "bg-blue-50 font-semibold" : ""}">
                <td class="p-1.5">${r.extra_area_pct}%${r.is_base ? " (Base)" : ""}</td>
                <td class="p-1.5 text-right">${fmtNum(r.net_dev_carpet_sqft)} sf</td>
                <td class="p-1.5 text-right">₹${r.peak_equity_funding_cr.toFixed(1)}</td>
                <td class="p-1.5 text-right">${r.equity_irr_pct !== null ? `${r.equity_irr_pct.toFixed(1)}%` : "N/A"}</td>
                <td class="p-1.5 text-right">${r.net_margin_pct.toFixed(1)}%</td>
              </tr>`
              )
              .join("")}
          </tbody>
        </table>
      </div>
      <div>
        <div class="text-[11px] font-bold text-slate-700 mb-1.5">Construction &amp; Transit-Rent Delay Stress</div>
        <table class="w-full border-collapse text-[11px] border border-slate-200">
          <thead class="bg-slate-50 text-slate-600">
            <tr><th class="p-1.5 text-left">Delay</th><th class="p-1.5 text-right">Rent Mos</th><th class="p-1.5 text-right">Member ₹Cr</th><th class="p-1.5 text-right">Eq IRR</th><th class="p-1.5 text-right">NPV ₹Cr</th></tr>
          </thead>
          <tbody class="divide-y divide-slate-100">
            ${ts.delay_stress
              .map(
                (r) => `
              <tr class="${r.is_base ? "bg-blue-50 font-semibold" : ""}">
                <td class="p-1.5">+${r.delay_quarters} Qtrs</td>
                <td class="p-1.5 text-right">${r.rent_duration_months}m</td>
                <td class="p-1.5 text-right">₹${r.member_outflows_cr.toFixed(2)}</td>
                <td class="p-1.5 text-right">${r.equity_irr_pct !== null ? `${r.equity_irr_pct.toFixed(1)}%` : "N/A"}</td>
                <td class="p-1.5 text-right">₹${r.project_npv_cr.toFixed(1)}</td>
              </tr>`
              )
              .join("")}
          </tbody>
        </table>
      </div>
    `;
  } else {
    titleEl.textContent = "Greenfield Deal Structure Comparison";
    subEl.textContent = "Side-by-side Outright Purchase vs. JV Revenue Share vs. JV Area Share";
    bodyEl.innerHTML = `
      <table class="w-full border-collapse text-[11px] border border-slate-200">
        <thead class="bg-slate-50 text-slate-600">
          <tr>
            <th class="p-2 text-left">Structure</th>
            <th class="p-2 text-right">Net Profit</th>
            <th class="p-2 text-right">Peak Eq</th>
            <th class="p-2 text-right">Eq IRR</th>
            <th class="p-2 text-right">NPV</th>
          </tr>
        </thead>
        <tbody class="divide-y divide-slate-100">
          ${ts.acquisition_comparison
            .map(
              (r) => `
            <tr class="${r.is_current ? "bg-blue-50 font-semibold" : ""}">
              <td class="p-2">${r.label}${r.is_current ? " ★" : ""}</td>
              <td class="p-2 text-right">₹${r.net_profit_cr.toFixed(1)} Cr (${r.net_margin_pct.toFixed(1)}%)</td>
              <td class="p-2 text-right">₹${r.peak_equity_funding_cr.toFixed(1)} Cr</td>
              <td class="p-2 text-right">${r.equity_irr_pct !== null ? `${r.equity_irr_pct.toFixed(1)}%` : "N/A"}</td>
              <td class="p-2 text-right">₹${r.project_npv_cr.toFixed(1)} Cr</td>
            </tr>`
            )
            .join("")}
        </tbody>
      </table>
      <p class="text-[11px] text-slate-500 leading-relaxed">
        Outright maximizes absolute profit in ₹ Crores, while JV structures reduce Q0 Peak Equity and lift Equity IRR.
      </p>
    `;
  }
}

async function handleRunIcMemo() {
  const btn = document.getElementById("btnRunIcMemo");
  const txt = document.getElementById("s6IcBtnText");
  const body = document.getElementById("s6IcMemoBody");
  const verdictEl = document.getElementById("s6IcVerdict");

  btn.disabled = true;
  txt.textContent = "Drafting IC Memo...";

  try {
    const res = await fetchJson("/api/ai/section6-memo", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        section1: buildPayload(),
        section2: state.s2,
        section3: state.s3,
        section4: state.s4,
        section5: state.s5,
      }),
    });
    const m = res.memo;
    const badgeColor =
      m.ic_verdict === "APPROVE"
        ? "bg-emerald-100 text-emerald-900"
        : m.ic_verdict === "CONDITIONAL APPROVE"
        ? "bg-amber-100 text-amber-900"
        : "bg-rose-100 text-rose-900";
    verdictEl.className = `badge font-bold ${badgeColor}`;
    verdictEl.textContent = m.ic_verdict;
    verdictEl.classList.remove("hidden");

    body.innerHTML = `
      <div class="bg-slate-50 border border-slate-200 rounded-lg p-3.5 text-slate-800 font-medium">${m.executive_thesis}</div>
      <div class="grid grid-cols-1 md:grid-cols-3 gap-3">
        <div class="p-3 rounded-lg bg-emerald-50/60 border border-emerald-100"><strong>IGR/RERA Grounding:</strong><p class="mt-1 text-slate-700">${m.market_grounding}</p></div>
        <div class="p-3 rounded-lg bg-rose-50/60 border border-rose-100"><strong>Downside Risk:</strong><p class="mt-1 text-slate-700">${m.downside_risk}</p></div>
        <div class="p-3 rounded-lg bg-blue-50/60 border border-blue-100"><strong>IC Condition / Lever:</strong><p class="mt-1 text-slate-700">${m.conditions_or_next_step}</p></div>
      </div>
      <div class="text-[10px] text-slate-400">Source: ${m.ai_provider}</div>
    `;
  } catch (err) {
    showToast(`IC Memo generation failed: ${err.message}`);
  } finally {
    btn.disabled = false;
    txt.textContent = "Refresh IC Memo";
  }
}

async function handleAskQa() {
  const q = document.getElementById("s6QaInput").value.trim();
  if (!q) return;
  const ansBox = document.getElementById("s6QaAnswer");
  const btn = document.getElementById("btnAskQa");
  btn.disabled = true;
  btn.textContent = "Thinking...";

  try {
    const res = await fetchJson("/api/ai/deal-qa", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        question: q,
        model: {
          section1: buildPayload(),
          section2: state.s2,
          section3: state.s3,
          section4: state.s4,
          section5: state.s5,
        },
      }),
    });
    ansBox.innerHTML = `<p>${res.answer}</p><div class="mt-1 text-[10px] text-slate-400">Source: ${res.ai_provider}</div>`;
    ansBox.classList.remove("hidden");
  } catch (err) {
    showToast(`Q&A failed: ${err.message}`);
  } finally {
    btn.disabled = false;
    btn.textContent = "Ask Groq Analyst";
  }
}

function downloadCashFlowCsv() {
  const sched = state.s6Evaluation?.executive_summary?.schedule;
  if (!sched || !sched.length) return;
  const cols = Object.keys(sched[0]);
  const lines = [cols.join(",")];
  for (const r of sched) {
    lines.push(cols.map((c) => r[c]).join(","));
  }
  const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "feasibility_cashflow_schedule.csv";
  a.click();
  URL.revokeObjectURL(url);
}

// ---------------------------------------------------------------------------
// Data Explorer Modal (IGR & RERA)
// ---------------------------------------------------------------------------

async function openExplorer(tab, lockToCurrentLoc = true) {
  state.explorerTab = tab;
  if (lockToCurrentLoc) {
    document.getElementById("explorerLocFilter").value = state.location_id;
  }
  document.getElementById("explorerModal").classList.remove("hidden");
  await refreshExplorerTable();
}

async function refreshExplorerTable() {
  const loc = document.getElementById("explorerLocFilter").value;
  const sub = document.getElementById("explorerSubFilter").value;
  const thead = document.getElementById("explorerThead");
  const tbody = document.getElementById("explorerTbody");
  const subFilterEl = document.getElementById("explorerSubFilter");

  const isIgr = state.explorerTab === "igr";
  document.getElementById("tabIgrData").className = isIgr
    ? "px-3 py-1 rounded-md text-xs font-semibold bg-blue-800 text-white"
    : "px-3 py-1 rounded-md text-xs font-semibold text-slate-600 hover:text-slate-900";
  document.getElementById("tabReraData").className = !isIgr
    ? "px-3 py-1 rounded-md text-xs font-semibold bg-blue-800 text-white"
    : "px-3 py-1 rounded-md text-xs font-semibold text-slate-600 hover:text-slate-900";

  if (isIgr) {
    if (subFilterEl.options[1]?.value !== "Primary Sale") {
      subFilterEl.innerHTML = `
        <option value="">All Txn Types</option>
        <option value="Primary Sale">Primary Sale</option>
        <option value="Resale">Resale</option>
      `;
    }
    const qs = new URLSearchParams();
    if (loc) qs.set("location_id", loc);
    if (sub) qs.set("transaction_type", sub);

    const data = await fetchJson(`/api/data/igr?${qs.toString()}`);
    document.getElementById("explorerCountBadge").textContent = `${data.count} transactions`;

    thead.innerHTML = `
      <tr>
        <th class="p-2.5 font-semibold">Date / Qtr</th>
        <th class="p-2.5 font-semibold">Type</th>
        <th class="p-2.5 font-semibold">Project / Building</th>
        <th class="p-2.5 font-semibold">Config</th>
        <th class="p-2.5 font-semibold text-right">Carpet (sf)</th>
        <th class="p-2.5 font-semibold text-right">Agreement Value</th>
        <th class="p-2.5 font-semibold text-right">Rate / sf</th>
        <th class="p-2.5 font-semibold text-right">RR Rate</th>
        <th class="p-2.5 font-semibold text-right">Mkt/RR</th>
      </tr>
    `;
    tbody.innerHTML = data.transactions
      .map(
        (t) => `
      <tr class="hover:bg-slate-50">
        <td class="p-2.5">${t.registration_date} <span class="text-slate-400">(${t.quarter})</span></td>
        <td class="p-2.5"><span class="px-1.5 py-0.5 rounded text-[10px] font-semibold ${t.transaction_type === "Primary Sale" ? "bg-emerald-100 text-emerald-800" : "bg-slate-100 text-slate-700"}">${t.transaction_type}</span></td>
        <td class="p-2.5 font-medium text-slate-900">${t.project_name}${t.rera_id ? ` <span class="text-[10px] text-blue-700">(${t.rera_id})</span>` : ""}</td>
        <td class="p-2.5">${t.configuration} · ${t.floor_band.split(" ")[0]}</td>
        <td class="p-2.5 text-right">${fmtNum(t.rera_carpet_sqft)}</td>
        <td class="p-2.5 text-right">₹${(t.agreement_value_inr / 1e7).toFixed(2)} Cr</td>
        <td class="p-2.5 text-right font-semibold text-slate-900">${fmtInr(t.rate_per_sqft_carpet)}</td>
        <td class="p-2.5 text-right text-slate-500">${fmtInr(t.ready_reckoner_rate_sqft)}</td>
        <td class="p-2.5 text-right">${t.market_to_rr_multiple}x</td>
      </tr>`
      )
      .join("");
  } else {
    if (subFilterEl.options[1]?.value !== "Greenfield") {
      subFilterEl.innerHTML = `
        <option value="">All Dev Types</option>
        <option value="Greenfield">Greenfield</option>
        <option value="Redevelopment">Redevelopment</option>
      `;
    }
    const qs = new URLSearchParams();
    if (loc) qs.set("location_id", loc);
    if (sub) qs.set("development_type", sub);

    const data = await fetchJson(`/api/data/rera?${qs.toString()}`);
    document.getElementById("explorerCountBadge").textContent = `${data.count} projects`;

    thead.innerHTML = `
      <tr>
        <th class="p-2.5 font-semibold">RERA ID</th>
        <th class="p-2.5 font-semibold">Project</th>
        <th class="p-2.5 font-semibold">Type / Zoning</th>
        <th class="p-2.5 font-semibold text-right">Plot (sqm)</th>
        <th class="p-2.5 font-semibold text-right">FSI</th>
        <th class="p-2.5 font-semibold text-right">Sale Carpet (sf)</th>
        <th class="p-2.5 font-semibold text-right">Efficiency</th>
        <th class="p-2.5 font-semibold text-right">Sold / Total</th>
        <th class="p-2.5 font-semibold text-right">Absorp / Qtr</th>
      </tr>
    `;
    tbody.innerHTML = data.projects
      .map(
        (p) => `
      <tr class="hover:bg-slate-50">
        <td class="p-2.5 font-mono text-[11px] text-blue-800">${p.rera_id}</td>
        <td class="p-2.5 font-medium text-slate-900">${p.project_name}<div class="text-[10px] text-slate-500">${p.micro_market} · ${p.road_width_m}m road</div></td>
        <td class="p-2.5">${p.development_type} · ${p.zoning}</td>
        <td class="p-2.5 text-right">${fmtNum(p.plot_area_sqm)}</td>
        <td class="p-2.5 text-right">${p.total_sanctioned_fsi.toFixed(2)}</td>
        <td class="p-2.5 text-right">${fmtNum(p.total_sale_rera_carpet_sqft)}</td>
        <td class="p-2.5 text-right">${(p.efficiency_carpet_to_bua * 100).toFixed(1)}%</td>
        <td class="p-2.5 text-right">${p.booked_units} / ${p.total_sale_units} (${p.inventory_sold_pct}%)</td>
        <td class="p-2.5 text-right font-semibold text-emerald-700">${p.avg_quarterly_absorption_pct}%</td>
      </tr>`
      )
      .join("");
  }
}

// ---------------------------------------------------------------------------
// Event Wiring & Initialization
// ---------------------------------------------------------------------------

function bindEvents() {
  // Stepper clicks
  document.getElementById("stepBtn1").addEventListener("click", () => goToStep(1));
  document.getElementById("stepBtn2").addEventListener("click", () => goToStep(2));
  document.getElementById("stepBtn3").addEventListener("click", () => goToStep(3));
  document.getElementById("stepBtn4").addEventListener("click", () => goToStep(4));
  document.getElementById("stepBtn5").addEventListener("click", () => goToStep(5));
  document.getElementById("stepBtn6").addEventListener("click", () => goToStep(6));

  // Presets
  document.querySelectorAll("[data-preset]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const p = PRESETS[btn.dataset.preset];
      if (!p) return;
      const locChanged = p.location_id !== state.location_id;
      Object.assign(state, {
        land_cost_cr: null,
        refundable_deposit_cr: null,
        ...p,
      });
      syncUiFromState();
      if (locChanged) await loadMarketContext(state.location_id);
      if (state.marketContext && !p.land_stamp_duty_pct) {
        state.land_stamp_duty_pct =
          state.marketContext.regulatory.greenfield_defaults.land_stamp_duty_pct * 100;
        document.getElementById("landStampDutyPct").value = state.land_stamp_duty_pct;
      }
      await runEvaluate();
      if (state.activeStep === 2) {
        await loadSection2Defaults(false);
        state.s1Signature = currentS1Signature();
        await runSection2Evaluate();
      } else if (state.activeStep === 3) {
        await loadSection2Defaults(false);
        state.s1Signature = currentS1Signature();
        await runSection2Evaluate();
        await loadSection3Defaults(false);
        state.s12Signature = currentS12Signature();
        await runSection3Evaluate();
      } else if (state.activeStep === 4) {
        await loadSection2Defaults(false);
        state.s1Signature = currentS1Signature();
        await runSection2Evaluate();
        await loadSection3Defaults(false);
        state.s12Signature = currentS12Signature();
        await runSection3Evaluate();
        await loadSection4Defaults(false);
        state.s123LocSignature = state.location_id;
        await runSection4Evaluate();
      } else if (state.activeStep === 5 || state.activeStep === 6) {
        await loadSection2Defaults(false);
        state.s1Signature = currentS1Signature();
        await runSection2Evaluate();
        await loadSection3Defaults(false);
        state.s12Signature = currentS12Signature();
        await runSection3Evaluate();
        await loadSection4Defaults(false);
        state.s123LocSignature = state.location_id;
        await runSection4Evaluate();
        await loadSection5Defaults(false);
        state.s1234LocSignature = state.location_id;
        await runSection5Evaluate();
        if (state.activeStep === 6) await runSection6Evaluate();
      } else {
        state.s1Signature = null;
        state.s12Signature = null;
        state.s123LocSignature = null;
        state.s1234LocSignature = null;
      }
      showToast(`Loaded preset: ${p.project_name}`);
    });
  });

  // AI Bar toggle & prompt pills
  document.getElementById("btnToggleAiBar").addEventListener("click", (e) => {
    const body = document.getElementById("aiBarBody");
    const hidden = body.classList.toggle("hidden");
    e.target.textContent = hidden ? "Show" : "Hide";
  });

  document.querySelectorAll(".sample-prompt-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.getElementById("aiBriefInput").value = btn.dataset.prompt;
    });
  });

  document.getElementById("btnParseBrief").addEventListener("click", handleParseBrief);
  document.getElementById("btnQuickAnalyze").addEventListener("click", handleQuickAnalyze);
  document.getElementById("btnRunPrecheck").addEventListener("click", handleRunPrecheck);

  // Scenario cards
  document.querySelectorAll("[data-scenario]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.scenario = btn.dataset.scenario;
      setSourceBadge("badge_scenario", "badge-user", "User Input");
      syncUiFromState();
      scheduleEvaluate();
    });
  });

  // Location cards
  document.querySelectorAll("#locationCards [data-loc]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      state.location_id = btn.dataset.loc;
      setSourceBadge("badge_location_id", "badge-user", "User Input");
      syncUiFromState();
      await loadMarketContext(state.location_id);
      const defs = state.marketContext.regulatory.greenfield_defaults;
      state.land_stamp_duty_pct = defs.land_stamp_duty_pct * 100;
      document.getElementById("landStampDutyPct").value = state.land_stamp_duty_pct;
      await runEvaluate();
    });
  });

  // Project Name
  document.getElementById("projectName").addEventListener("input", (e) => {
    state.project_name = e.target.value;
  });

  // Plot area & unit toggle
  document.getElementById("unitSqmBtn").addEventListener("click", () => {
    if (state.area_unit === "sqm") return;
    state.area_unit = "sqm";
    document.getElementById("unitSqmBtn").className = "px-2 py-0.5 bg-blue-800 text-white";
    document.getElementById("unitSqftBtn").className = "px-2 py-0.5 bg-white text-slate-600 hover:bg-slate-50";
    syncUiFromState();
  });

  document.getElementById("unitSqftBtn").addEventListener("click", () => {
    if (state.area_unit === "sqft") return;
    state.area_unit = "sqft";
    document.getElementById("unitSqftBtn").className = "px-2 py-0.5 bg-blue-800 text-white";
    document.getElementById("unitSqmBtn").className = "px-2 py-0.5 bg-white text-slate-600 hover:bg-slate-50";
    syncUiFromState();
  });

  document.getElementById("plotAreaInput").addEventListener("input", (e) => {
    const val = parseFloat(e.target.value);
    state.plot_area_sqm = Number.isNaN(val) ? null : state.area_unit === "sqm" ? val : val / SQM_TO_SQFT;
    setSourceBadge("badge_plot_area", "badge-user", "User Input");
    updatePlotConversionNote();
    scheduleEvaluate();
  });

  // Zoning
  document.querySelectorAll("[data-zoning]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.zoning = btn.dataset.zoning;
      setSourceBadge("badge_zoning", "badge-user", "User Input");
      syncUiFromState();
      scheduleEvaluate();
    });
  });

  // Road width
  document.querySelectorAll(".road-pill").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.road_width_m = parseFloat(btn.dataset.road);
      setSourceBadge("badge_road_width", "badge-user", "User Input");
      syncUiFromState();
      scheduleEvaluate();
    });
  });

  document.getElementById("roadWidthInput").addEventListener("input", (e) => {
    const v = parseFloat(e.target.value);
    state.road_width_m = Number.isNaN(v) ? null : v;
    setSourceBadge("badge_road_width", "badge-user", "User Input");
    document.querySelectorAll(".road-pill").forEach((btn) => {
      btn.classList.toggle("active", state.road_width_m !== null && Math.abs(Number(btn.dataset.road) - state.road_width_m) < 0.05);
    });
    scheduleEvaluate();
  });

  // Greenfield inputs
  document.querySelectorAll("[data-acq]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.acquisition_structure = btn.dataset.acq;
      setSourceBadge("badge_acq_structure", "badge-user", "User Input");
      syncUiFromState();
      scheduleEvaluate();
    });
  });

  document.getElementById("landCostCr").addEventListener("input", (e) => {
    state.land_cost_cr = e.target.value === "" ? null : parseFloat(e.target.value);
    if (state.land_cost_cr !== null) {
      setSourceBadge("badge_land_cost", "badge-user", "User Input");
    } else {
      setSourceBadge("badge_land_cost", "badge-igr", "IGR Benchmark");
    }
    scheduleEvaluate();
  });

  document.getElementById("btnResetLandBenchmark").addEventListener("click", () => {
    state.land_cost_cr = null;
    document.getElementById("landCostCr").value = "";
    setSourceBadge("badge_land_cost", "badge-igr", "IGR Benchmark");
    scheduleEvaluate();
  });

  document.getElementById("landStampDutyPct").addEventListener("input", (e) => {
    state.land_stamp_duty_pct = e.target.value === "" ? null : parseFloat(e.target.value);
    scheduleEvaluate();
  });

  document.getElementById("landownerSharePct").addEventListener("input", (e) => {
    state.landowner_share_pct = e.target.value === "" ? null : parseFloat(e.target.value);
    setSourceBadge("badge_jv_share", "badge-user", "User Input");
    scheduleEvaluate();
  });

  document.getElementById("refundableDepositCr").addEventListener("input", (e) => {
    state.refundable_deposit_cr = e.target.value === "" ? null : parseFloat(e.target.value);
    scheduleEvaluate();
  });

  // Redevelopment inputs
  document.getElementById("existingMembersInput").addEventListener("input", (e) => {
    state.existing_members_count = e.target.value === "" ? null : parseInt(e.target.value, 10);
    setSourceBadge("badge_members", "badge-user", "User Input");
    scheduleEvaluate();
  });

  document.getElementById("existingCarpetInput").addEventListener("input", (e) => {
    state.existing_carpet_sqft = e.target.value === "" ? null : parseFloat(e.target.value);
    setSourceBadge("badge_carpet", "badge-user", "User Input");
    scheduleEvaluate();
  });

  document.getElementById("societyCategory").addEventListener("change", (e) => {
    state.society_category = e.target.value;
  });

  // Lock & Save Section 1 -> Proceed to Section 2
  document.getElementById("btnLockSection1").addEventListener("click", async () => {
    await runEvaluate();
    if (!state.lastEvaluation || !state.lastEvaluation.valid) {
      showToast("Please resolve the highlighted required fields before proceeding to Section 2.");
      return;
    }
    localStorage.setItem("propfeas_section1", JSON.stringify(buildPayload()));
    const note = document.getElementById("savedStateNote");
    note.textContent = "Section 1 baseline validated & saved.";
    note.classList.remove("hidden");
    await goToStep(2);
  });

  // Section 2 navigation & controls
  document.getElementById("btnBackToS1").addEventListener("click", () => goToStep(1));
  document.getElementById("btnResetS2Defaults").addEventListener("click", async () => {
    await loadSection2Defaults(false);
    await runSection2Evaluate();
    showToast("Section 2 reset to regulatory & IGR/RERA defaults.");
  });

  const pairRangeAndInput = (rangeId, inputId, key) => {
    const r = document.getElementById(rangeId);
    const inp = document.getElementById(inputId);
    r.addEventListener("input", () => {
      const v = parseFloat(r.value);
      inp.value = v;
      state.s2[key] = v;
      scheduleSection2Evaluate();
    });
    inp.addEventListener("input", () => {
      const v = parseFloat(inp.value);
      if (!Number.isNaN(v)) {
        r.value = v;
        state.s2[key] = v;
        scheduleSection2Evaluate();
      }
    });
  };

  document.getElementById("s2BaseFsi").addEventListener("input", (e) => {
    const v = parseFloat(e.target.value);
    if (!Number.isNaN(v)) {
      state.s2.base_fsi = v;
      scheduleSection2Evaluate();
    }
  });
  pairRangeAndInput("s2IncentiveRange", "s2IncentiveFsi", "incentive_fsi");
  pairRangeAndInput("s2PaidRange", "s2PaidFsi", "paid_fsi");
  pairRangeAndInput("s2TdrRange", "s2TdrFsi", "tdr_fsi");
  pairRangeAndInput("s2FungibleRange", "s2FungiblePct", "fungible_pct");
  pairRangeAndInput("s2ExtraAreaRange", "s2ExtraAreaPct", "extra_area_pct");

  document.getElementById("s2RehabConcessional").addEventListener("change", (e) => {
    state.s2.rehab_fungible_concessional = e.target.checked;
    scheduleSection2Evaluate();
  });

  document.getElementById("btnCorpusSqft").addEventListener("click", () => {
    if (state.s2.corpus_mode === "per_sqft") return;
    const members = Math.max(state.existing_members_count || 1, 1);
    const carpet = Math.max(state.existing_carpet_sqft || 1, 1);
    state.s2.corpus_per_sqft = Math.round(((state.s2.corpus_per_member_lakhs || 0) * 100000 * members) / carpet);
    state.s2.corpus_mode = "per_sqft";
    syncS2Ui();
    scheduleSection2Evaluate();
  });

  document.getElementById("btnCorpusMember").addEventListener("click", () => {
    if (state.s2.corpus_mode === "per_member") return;
    const members = Math.max(state.existing_members_count || 1, 1);
    const carpet = Math.max(state.existing_carpet_sqft || 1, 1);
    state.s2.corpus_per_member_lakhs = Math.round(((state.s2.corpus_per_sqft || 0) * carpet / members / 100000) * 100) / 100;
    state.s2.corpus_mode = "per_member";
    syncS2Ui();
    scheduleSection2Evaluate();
  });

  document.getElementById("s2CorpusInput").addEventListener("input", (e) => {
    const v = parseFloat(e.target.value);
    if (Number.isNaN(v)) return;
    if ((state.s2.corpus_mode || "per_sqft") === "per_sqft") {
      state.s2.corpus_per_sqft = v;
    } else {
      state.s2.corpus_per_member_lakhs = v;
    }
    scheduleSection2Evaluate();
  });

  const bindS2Num = (elId, key, isInt = false) => {
    document.getElementById(elId).addEventListener("input", (e) => {
      const v = isInt ? parseInt(e.target.value, 10) : parseFloat(e.target.value);
      if (!Number.isNaN(v)) {
        state.s2[key] = v;
        scheduleSection2Evaluate();
      }
    });
  };

  bindS2Num("s2CorpusUpfrontPct", "corpus_upfront_pct");
  bindS2Num("s2MonthlyRent", "monthly_rent_per_sqft");
  bindS2Num("s2RentEscPct", "rent_escalation_pa_pct");
  bindS2Num("s2RentDuration", "rent_duration_months", true);
  bindS2Num("s2UpfrontRentMonths", "upfront_rent_months", true);
  bindS2Num("s2ShiftingBrokerage", "shifting_brokerage_per_member");
  bindS2Num("s2PaaaStampDuty", "rehab_paaa_stamp_duty_pct");
  bindS2Num("s2RehabEff", "rehab_efficiency");

  document.getElementById("btnRunS2Check").addEventListener("click", handleRunS2Check);

  document.getElementById("btnLockSection2").addEventListener("click", async () => {
    await runSection2Evaluate();
    if (!state.s2Evaluation || !state.s2Evaluation.valid) {
      showToast("Please resolve the highlighted Section 2 errors before proceeding.");
      return;
    }
    localStorage.setItem("propfeas_section1", JSON.stringify(buildPayload()));
    localStorage.setItem("propfeas_section2", JSON.stringify(state.s2));
    const note = document.getElementById("s2SavedNote");
    note.textContent = "Section 2 FSI & Entitlements validated and saved.";
    note.classList.remove("hidden");
    await goToStep(3);
  });

  // Section 3 navigation & controls
  document.getElementById("btnBackToS2").addEventListener("click", () => goToStep(2));
  document.getElementById("btnResetS3Defaults").addEventListener("click", async () => {
    await loadSection3Defaults(false);
    await runSection3Evaluate();
    showToast("Section 3 reset to local RERA & IGR defaults.");
  });

  document.getElementById("s3ResRange").addEventListener("input", (e) => {
    const v = parseFloat(e.target.value);
    state.s3.residential_bua_pct = v;
    state.s3.commercial_bua_pct = Math.round((100 - v) * 10) / 10;
    document.getElementById("s3ResPct").value = v;
    syncS3SplitReadout();
    scheduleSection3Evaluate();
  });
  document.getElementById("s3ResPct").addEventListener("input", (e) => {
    const v = parseFloat(e.target.value);
    if (Number.isNaN(v)) return;
    const clamped = Math.max(0, Math.min(100, v));
    state.s3.residential_bua_pct = clamped;
    state.s3.commercial_bua_pct = Math.round((100 - clamped) * 10) / 10;
    document.getElementById("s3ResRange").value = clamped;
    syncS3SplitReadout();
    scheduleSection3Evaluate();
  });

  const bindS3Eff = (rangeId, inpId, key, noteId) => {
    const r = document.getElementById(rangeId);
    const inp = document.getElementById(inpId);
    const updateNote = (val) => {
      document.getElementById(noteId).textContent = `${(val * 100).toFixed(1)}%`;
    };
    r.addEventListener("input", () => {
      const v = parseFloat(r.value);
      inp.value = v;
      state.s3[key] = v;
      updateNote(v);
      scheduleSection3Evaluate();
    });
    inp.addEventListener("input", () => {
      const v = parseFloat(inp.value);
      if (!Number.isNaN(v)) {
        r.value = v;
        state.s3[key] = v;
        updateNote(v);
        scheduleSection3Evaluate();
      }
    });
  };
  bindS3Eff("s3ResEffRange", "s3ResEff", "res_efficiency", "s3ResEffPctNote");
  bindS3Eff("s3CommEffRange", "s3CommEff", "comm_efficiency", "s3CommEffPctNote");

  document.getElementById("btnNormalizeMix").addEventListener("click", () => {
    normalizeS3UnitMix();
    scheduleSection3Evaluate();
    showToast("Normalized active unit shares to 100%.");
  });

  document.getElementById("btnRunS3Check").addEventListener("click", handleRunS3Check);

  document.getElementById("btnLockSection3").addEventListener("click", async () => {
    await runSection3Evaluate();
    if (!state.s3Evaluation || !state.s3Evaluation.valid) {
      showToast("Please resolve Section 3 allocation or efficiency errors before proceeding.");
      return;
    }
    localStorage.setItem("propfeas_section1", JSON.stringify(buildPayload()));
    localStorage.setItem("propfeas_section2", JSON.stringify(state.s2));
    localStorage.setItem("propfeas_section3", JSON.stringify(state.s3));
    const note = document.getElementById("s3SavedNote");
    note.textContent = "Section 3 Product Mix & Area Statement locked.";
    note.classList.remove("hidden");
    await goToStep(4);
  });

  // Section 4 navigation & controls
  document.getElementById("btnBackToS3").addEventListener("click", () => goToStep(3));
  document.getElementById("btnJumpS2FromS4").addEventListener("click", () => goToStep(2));
  document.getElementById("btnResetS4Defaults").addEventListener("click", async () => {
    await loadSection4Defaults(false);
    await runSection4Evaluate();
    showToast("Section 4 reset to regional construction & approval benchmarks.");
  });

  const bindS4Num = (elId, key) => {
    document.getElementById(elId).addEventListener("input", (e) => {
      const v = parseFloat(e.target.value);
      if (!Number.isNaN(v)) {
        state.s4[key] = v;
        scheduleSection4Evaluate();
      }
    });
  };
  bindS4Num("s4JdaStampDuty", "jda_stamp_duty_pct");
  bindS4Num("s4ApprovalFees", "approval_fees_sqft_bua");
  bindS4Num("s4StatUpfrontPct", "statutory_upfront_pct");
  bindS4Num("s4RehabHardCost", "rehab_hard_cost_sqft");
  bindS4Num("s4SaleResHardCost", "sale_res_hard_cost_sqft");
  bindS4Num("s4SaleCommHardCost", "sale_comm_hard_cost_sqft");
  bindS4Num("s4SoftCostPct", "soft_cost_pct");
  bindS4Num("s4ContingencyPct", "contingency_pct");
  bindS4Num("s4MarketingPct", "marketing_pct");

  document.getElementById("btnRunS4Check").addEventListener("click", handleRunS4Check);

  document.getElementById("btnLockSection4").addEventListener("click", async () => {
    await runSection4Evaluate();
    if (!state.s4Evaluation || !state.s4Evaluation.valid) {
      showToast("Please resolve Section 4 validation errors before proceeding.");
      return;
    }
    localStorage.setItem("propfeas_section1", JSON.stringify(buildPayload()));
    localStorage.setItem("propfeas_section2", JSON.stringify(state.s2));
    localStorage.setItem("propfeas_section3", JSON.stringify(state.s3));
    localStorage.setItem("propfeas_section4", JSON.stringify(state.s4));
    const note = document.getElementById("s4SavedNote");
    note.textContent = "Section 4 Cost Structure validated & saved.";
    note.classList.remove("hidden");
    await goToStep(5);
  });

  // Section 5 navigation & controls
  document.getElementById("btnBackToS4").addEventListener("click", () => goToStep(4));
  document.getElementById("btnResetS5Defaults").addEventListener("click", async () => {
    await loadSection5Defaults(false);
    await runSection5Evaluate();
    showToast("Section 5 reset to IGR pricing, RERA velocity, and capital defaults.");
  });

  const bindS5Num = (elId, key, isInt = false) => {
    document.getElementById(elId).addEventListener("input", (e) => {
      const v = isInt ? parseInt(e.target.value, 10) : parseFloat(e.target.value);
      if (!Number.isNaN(v)) {
        state.s5[key] = v;
        scheduleSection5Evaluate();
      }
    });
  };

  bindS5Num("s5BaseResPrice", "base_res_price_sqft");
  bindS5Num("s5BaseCommPrice", "base_comm_price_sqft");
  bindS5Num("s5PriceEsc", "price_escalation_pa_pct");
  bindS5Num("s5ConstQtrs", "construction_quarters", true);
  bindS5Num("s5LaunchPct", "launch_presales_pct");
  bindS5Num("s5QtrAbsPct", "quarterly_absorption_pct");
  bindS5Num("s5DebtRatio", "debt_ratio_pct");
  bindS5Num("s5IntRate", "interest_rate_pa_pct");
  bindS5Num("s5Wacc", "wacc_hurdle_pa_pct");
  bindS5Num("s5TaxRate", "tax_rate_pct");

  document.querySelectorAll("[data-coll]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.s5.collection_mode = btn.dataset.coll;
      syncS5Ui();
      scheduleSection5Evaluate();
    });
  });

  document.getElementById("btnPreTaxToggle").addEventListener("click", () => {
    state.s5.tax_rate_pct = state.s5.tax_rate_pct === 0 ? 25.17 : 0;
    document.getElementById("s5TaxRate").value = state.s5.tax_rate_pct;
    scheduleSection5Evaluate();
  });

  document.getElementById("btnRunS5Check").addEventListener("click", handleRunS5Check);

  document.getElementById("btnLockSection5").addEventListener("click", async () => {
    await runSection5Evaluate();
    if (!state.s5Evaluation || !state.s5Evaluation.valid) {
      showToast("Please resolve Section 5 validation errors before proceeding.");
      return;
    }
    localStorage.setItem("propfeas_section1", JSON.stringify(buildPayload()));
    localStorage.setItem("propfeas_section2", JSON.stringify(state.s2));
    localStorage.setItem("propfeas_section3", JSON.stringify(state.s3));
    localStorage.setItem("propfeas_section4", JSON.stringify(state.s4));
    localStorage.setItem("propfeas_section5", JSON.stringify(state.s5));
    const note = document.getElementById("s5SavedNote");
    note.textContent = "Section 5 Cash Flow & Returns model saved.";
    note.classList.remove("hidden");
    await goToStep(6);
  });

  // Section 6 controls & modals
  document.getElementById("btnBackToS5").addEventListener("click", () => goToStep(5));
  document.getElementById("btnDownloadCsv").addEventListener("click", downloadCashFlowCsv);
  document.getElementById("btnPrintReport").addEventListener("click", () => window.print());
  document.getElementById("btnToggleSchedule").addEventListener("click", (e) => {
    const hidden = document.getElementById("s6ScheduleWrap").classList.toggle("hidden");
    e.target.textContent = hidden ? "Show Full Q0–QN Schedule" : "Hide Q0–QN Schedule";
  });
  document.querySelectorAll(".sens-metric-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.sensMetric = btn.dataset.metric;
      document.querySelectorAll(".sens-metric-btn").forEach((b) => {
        b.className = b === btn
          ? "sens-metric-btn px-2.5 py-1 rounded-md bg-blue-800 text-white"
          : "sens-metric-btn px-2.5 py-1 rounded-md text-slate-600";
      });
      renderSection6SensitivityMatrix();
    });
  });
  document.getElementById("btnRunIcMemo").addEventListener("click", handleRunIcMemo);
  document.getElementById("btnAskQa").addEventListener("click", handleAskQa);

  // Methodology Modal
  const openMeth = () => document.getElementById("methodologyModal").classList.remove("hidden");
  document.getElementById("btnOpenMethodology").addEventListener("click", openMeth);
  document.getElementById("btnS6Methodology").addEventListener("click", openMeth);
  document.getElementById("btnCloseMethodology").addEventListener("click", () => {
    document.getElementById("methodologyModal").classList.add("hidden");
  });

  // Data Explorer Modal
  document.getElementById("btnOpenExplorer").addEventListener("click", () => openExplorer("igr", false));
  document.getElementById("btnViewIgrComps").addEventListener("click", () => openExplorer("igr", true));
  document.getElementById("btnViewReraComps").addEventListener("click", () => openExplorer("rera", true));
  document.getElementById("btnCloseExplorer").addEventListener("click", () => {
    document.getElementById("explorerModal").classList.add("hidden");
  });
  document.getElementById("tabIgrData").addEventListener("click", () => {
    state.explorerTab = "igr";
    document.getElementById("explorerSubFilter").value = "";
    refreshExplorerTable();
  });
  document.getElementById("tabReraData").addEventListener("click", () => {
    state.explorerTab = "rera";
    document.getElementById("explorerSubFilter").value = "";
    refreshExplorerTable();
  });
  document.getElementById("explorerLocFilter").addEventListener("change", refreshExplorerTable);
  document.getElementById("explorerSubFilter").addEventListener("change", refreshExplorerTable);
}

async function init() {
  bindEvents();
  syncUiFromState();
  await Promise.all([
    checkHealth(),
    loadMarketContext(state.location_id),
    runEvaluate(),
  ]);
}

document.addEventListener("DOMContentLoaded", init);
