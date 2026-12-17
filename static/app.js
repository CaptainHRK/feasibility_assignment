/**
 * PropFeas AI — 4-Step Frontend Controller
 * 1. Site & Deal Setup -> 2. Mix, Pricing & Costs -> 3. Cashflow (Y0..YN) -> 4. Feasibility & AI Analyst
 */

const SQM_TO_SQFT = 10.7639;
const SQM_TO_ACRES = 1 / 4046.8564224;

const PRESETS = {
  bandra_redev: {
    scenario: "redevelopment",
    location_id: "MUM_BANDRA_W",
    project_name: "Bandra West Society Redevelopment",
    plot_area_sqm: 2400,
    road_width_m: 18.3,
    zoning: "Residential",
    existing_members_count: 28,
    existing_carpet_sqft: 21500,
  },
  thane_jv: {
    scenario: "greenfield",
    location_id: "MMR_THANE_W",
    project_name: "Pokhran Rd 2 Mixed-Use JV",
    plot_area_sqm: 6500,
    road_width_m: 24.0,
    zoning: "Mixed",
    acquisition_structure: "jv_revenue_share",
    landowner_share_pct: 28.0,
  },
  kothrud_outright: {
    scenario: "greenfield",
    location_id: "PUN_KOTHRUD",
    project_name: "Kothrud Residential Outright",
    plot_area_sqm: 3200,
    road_width_m: 15.0,
    zoning: "Residential",
    acquisition_structure: "outright",
  },
};

const COST_ROW_META = {
  land_or_jda: { label: "Land / JDA Acquisition" },
  statutory: { label: "FSI, TDR & Statutory Approvals" },
  member_corpus: { label: "Member Corpus Fund" },
  member_rent: { label: "Escalated Transit Rent" },
  member_shifting_paaa: { label: "Shifting & PAAA Stamp Duty" },
  rehab_const: { label: "Rehab Construction (Hard+Soft+Cont)" },
  sale_const: { label: "Saleable Construction (Hard+Soft+Cont)" },
  marketing: { label: "Marketing & Brokerage" },
};

const state = {
  activeStep: 1,
  unitMode: "sqm",
  dirty: new Set(),
  s1: {
    ...PRESETS.bandra_redev,
    acquisition_structure: "outright",
    land_cost_cr: null,
    land_stamp_duty_pct: null,
    landowner_share_pct: null,
    refundable_deposit_cr: null,
  },
  s2: {},
  s3: {},
  s4: {},
  s5: {},
  cf: {
    useCustom: false,
    horizonYears: 4,
    inflowPct: [],
    outflowPcts: {},
    inflowLogic: "",
    inflowProvider: "",
    yearlyRationale: [],
    outflowLogic: "",
    rowExplanations: {},
    renderedSignature: "",
  },
  lastS6: null,
  lastMarketCtx: null,
  sensMetric: "equity_irr_pct",
  explorerTab: "igr",
  openCostFormulas: new Set(),
};

const $ = (id) => document.getElementById(id);

function fmtNum(v, dec = 0) {
  if (v === null || v === undefined || Number.isNaN(Number(v))) return "—";
  return Number(v).toLocaleString("en-IN", { minimumFractionDigits: dec, maximumFractionDigits: dec });
}

function fmtInrCr(v) {
  if (v === null || v === undefined || Number.isNaN(Number(v))) return "—";
  return `₹${fmtNum(v, 2)} Cr`;
}

function fmtPct(v, dec = 1) {
  if (v === null || v === undefined || Number.isNaN(Number(v))) return "—";
  return `${Number(v).toFixed(dec)}%`;
}

function showToast(msg) {
  const banner = $("toastBanner");
  $("toastMessage").textContent = msg;
  banner.classList.remove("hidden");
  clearTimeout(showToast._t);
  showToast._t = setTimeout(() => banner.classList.add("hidden"), 3200);
}

async function apiJson(url, method = "GET", body = null) {
  const opts = { method, headers: { "Content-Type": "application/json" } };
  if (body !== null) opts.body = JSON.stringify(body);
  const res = await fetch(url, opts);
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

function normalizePctArray(arr) {
  const n = arr.length;
  if (!n) return [];
  const clean = arr.map((x) => Math.max(0, Number(x) || 0));
  const sum = clean.reduce((a, b) => a + b, 0);
  if (sum <= 0) {
    const out = Array(n).fill(0);
    out[0] = 100.0;
    return out;
  }
  const scaled = clean.map((v) => Math.round((v / sum) * 1000) / 10);
  const diff = Math.round((100.0 - scaled.reduce((a, b) => a + b, 0)) * 10) / 10;
  if (diff !== 0) {
    let maxIdx = 0;
    for (let i = 1; i < n; i++) if (clean[i] > clean[maxIdx]) maxIdx = i;
    scaled[maxIdx] = Math.round(Math.max(0, scaled[maxIdx] + diff) * 10) / 10;
  }
  return scaled;
}

function resizePctArray(arr, newLen) {
  const copy = [...(arr || [])];
  while (copy.length < newLen) copy.push(0.0);
  if (copy.length > newLen) {
    const overflow = copy.slice(newLen).reduce((a, b) => a + (Number(b) || 0), 0);
    copy.length = newLen;
    if (overflow > 0 && newLen > 0) {
      copy[newLen - 1] = Math.round(((Number(copy[newLen - 1]) || 0) + overflow) * 10) / 10;
    }
  }
  return normalizePctArray(copy);
}

// ---------------------------------------------------------------------------
// Step Navigation (4 Steps)
// ---------------------------------------------------------------------------
function setActiveStep(step) {
  state.activeStep = step;
  [1, 2, 3, 4].forEach((n) => {
    const view = $(`stepView${n}`);
    const btn = $(`stepBtn${n}`);
    if (n === step) {
      view.classList.remove("hidden");
      btn.classList.add("active");
      btn.classList.remove("upcoming");
    } else {
      view.classList.add("hidden");
      btn.classList.remove("active");
      btn.classList.add("upcoming");
    }
  });
  if (step === 3 && state.lastS6) {
    renderStep3Cashflow(state.lastS6, true);
  } else if (step === 4 && state.lastS6) {
    renderDashboard(state.lastS6);
  }
  window.scrollTo({ top: 0, behavior: "smooth" });
}

// ---------------------------------------------------------------------------
// Build Model Payload from State (respecting dirty & Step 3 CF overrides)
// ---------------------------------------------------------------------------
function buildPayload() {
  const s1 = { ...state.s1 };
  const s2 = {};
  const s3 = {};
  const s4 = {};
  const s5 = {};

  const pick = (target, src, prefix, keys) => {
    keys.forEach((k) => {
      if (state.dirty.has(`${prefix}.${k}`) && src[k] !== undefined && src[k] !== null && src[k] !== "") {
        target[k] = src[k];
      }
    });
  };

  pick(s2, state.s2, "s2", [
    "base_fsi", "incentive_fsi", "paid_fsi", "tdr_fsi", "fungible_pct", "rehab_fungible_concessional",
    "extra_area_pct", "corpus_per_sqft", "corpus_upfront_pct", "monthly_rent_per_sqft", "rent_duration_months",
    "upfront_rent_months", "rent_escalation_pa_pct", "shifting_brokerage_per_member",
    "rehab_paaa_stamp_duty_pct", "rehab_efficiency",
  ]);
  pick(s3, state.s3, "s3", ["residential_bua_pct", "commercial_bua_pct", "res_efficiency", "comm_efficiency", "unit_mix"]);
  pick(s4, state.s4, "s4", [
    "jda_stamp_duty_pct", "approval_fees_sqft_bua", "statutory_upfront_pct",
    "rehab_hard_cost_sqft", "sale_res_hard_cost_sqft", "sale_comm_hard_cost_sqft",
    "soft_cost_pct", "contingency_pct", "marketing_pct",
  ]);
  pick(s5, state.s5, "s5", [
    "base_res_price_sqft", "base_comm_price_sqft", "price_escalation_pa_pct",
    "construction_quarters", "launch_presales_pct", "quarterly_absorption_pct",
    "collection_mode", "debt_ratio_pct", "interest_rate_pa_pct", "wacc_hurdle_pa_pct", "tax_rate_pct",
  ]);

  if (state.cf.useCustom && state.cf.inflowPct.length === state.cf.horizonYears + 1) {
    s5.annual_cashflow = {
      use_custom: true,
      horizon_years: state.cf.horizonYears,
      inflow_pct: state.cf.inflowPct,
      outflow_pcts: state.cf.outflowPcts,
    };
  }

  return { section1: s1, section2: s2, section3: s3, section4: s4, section5: s5 };
}

function resetCashflowCustomState() {
  state.cf.useCustom = false;
  state.cf.inflowPct = [];
  state.cf.outflowPcts = {};
  state.cf.inflowLogic = "";
  state.cf.inflowProvider = "";
  state.cf.yearlyRationale = [];
  state.cf.renderedSignature = "";
  $("cfInflowAiNote").classList.add("hidden");
}

// ---------------------------------------------------------------------------
// Sync Form Controls <-> State
// ---------------------------------------------------------------------------
function syncInputsFromResolved(resolved) {
  const { section1: s1, section2: s2, section3: s3, section4: s4, section5: s5 } = resolved;

  const isGf = s1.scenario === "greenfield";
  $("cardTrackGreenfield").classList.toggle("active", isGf);
  $("cardTrackRedevelopment").classList.toggle("active", !isGf);
  $("branchGreenfield").classList.toggle("hidden", !isGf);
  $("branchRedevelopment").classList.toggle("hidden", isGf);
  $("s2IncentiveGroup").classList.toggle("hidden", isGf);
  $("s2ConcessionalBox").classList.toggle("hidden", isGf);
  $("s2MemberCard").classList.toggle("hidden", isGf);
  $("cpMemberOutflowsBox").classList.toggle("hidden", isGf);
  $("s4RehabHardGroup").classList.toggle("hidden", isGf);
  $("s4JdaSdGroup").classList.toggle("hidden", !(isGf && s1.acquisition_structure !== "outright"));

  document.querySelectorAll("#locationCards [data-loc]").forEach((el) => {
    el.classList.toggle("active", el.dataset.loc === s1.location_id);
  });
  document.querySelectorAll("[data-zoning]").forEach((el) => {
    el.classList.toggle("active", el.dataset.zoning === s1.zoning);
  });
  document.querySelectorAll("[data-acq]").forEach((el) => {
    el.classList.toggle("active", el.dataset.acq === (s1.acquisition_structure || "outright"));
  });
  const isOutright = (s1.acquisition_structure || "outright") === "outright";
  $("outrightFields").classList.toggle("hidden", !isOutright);
  $("jvFields").classList.toggle("hidden", isOutright);

  if (document.activeElement !== $("projectName")) $("projectName").value = s1.project_name || "";
  if (document.activeElement !== $("plotAreaInput")) {
    const disp = state.unitMode === "sqm" ? s1.plot_area_sqm : Math.round(s1.plot_area_sqm * SQM_TO_SQFT);
    $("plotAreaInput").value = disp ?? "";
  }
  updatePlotConversionText(s1.plot_area_sqm);

  if (document.activeElement !== $("roadWidthInput")) $("roadWidthInput").value = s1.road_width_m ?? "";
  document.querySelectorAll(".road-pill").forEach((el) => {
    el.classList.toggle("active", Math.abs(parseFloat(el.dataset.road) - Number(s1.road_width_m)) < 0.15);
  });

  if (document.activeElement !== $("existingMembersInput")) $("existingMembersInput").value = s1.existing_members_count ?? 28;
  if (document.activeElement !== $("existingCarpetInput")) $("existingCarpetInput").value = s1.existing_carpet_sqft ?? 21500;

  if (isGf) {
    if (document.activeElement !== $("landCostCr")) {
      $("landCostCr").value = s1.land_cost_cr ?? state.s1._benchLandCr ?? "";
    }
    if (document.activeElement !== $("landStampDutyPct")) {
      $("landStampDutyPct").value = s1.land_stamp_duty_pct ?? state.s1._benchSdPct ?? 6;
    }
    if (document.activeElement !== $("landownerSharePct")) {
      $("landownerSharePct").value = s1.landowner_share_pct ?? state.s1._benchJvShare ?? 30;
    }
    if (document.activeElement !== $("refundableDepositCr")) {
      $("refundableDepositCr").value = s1.refundable_deposit_cr ?? state.s1._benchDepCr ?? "";
    }
  }

  const setVal = (id, val) => {
    const el = $(id);
    if (el && document.activeElement !== el && val !== undefined && val !== null) el.value = val;
  };
  setVal("s2ExtraAreaPct", s2.extra_area_pct);
  setVal("s2BaseFsi", s2.base_fsi);
  setVal("s2IncentiveFsi", s2.incentive_fsi);
  setVal("s2PaidFsi", s2.paid_fsi);
  setVal("s2TdrFsi", s2.tdr_fsi);
  setVal("s2FungiblePct", s2.fungible_pct);
  $("s2RehabConcessional").checked = Boolean(s2.rehab_fungible_concessional);
  setVal("s2CorpusVal", s2.corpus_per_sqft);
  setVal("s2CorpusUpfrontPct", s2.corpus_upfront_pct);
  setVal("s2MonthlyRent", s2.monthly_rent_per_sqft);
  setVal("s2RentMonths", s2.rent_duration_months);
  setVal("s2UpfrontRentMonths", s2.upfront_rent_months);
  setVal("s2RentEsc", s2.rent_escalation_pa_pct);
  setVal("s2ShiftBrok", s2.shifting_brokerage_per_member);
  setVal("s2PaaaSd", s2.rehab_paaa_stamp_duty_pct);
  setVal("s2RehabEff", s2.rehab_efficiency);

  state.s3 = JSON.parse(JSON.stringify(s3));
  state.s4 = JSON.parse(JSON.stringify(s4));
  state.s5 = JSON.parse(JSON.stringify(s5));

  setVal("s3ResPct", s3.residential_bua_pct);
  $("s3SplitReadout").textContent = `(${s3.residential_bua_pct}% Res / ${s3.commercial_bua_pct}% Comm)`;
  setVal("s3ResEff", s3.res_efficiency);
  setVal("s3CommEff", s3.comm_efficiency);
  $("s3CommEffGroup").classList.toggle("hidden", Number(s3.commercial_bua_pct) <= 0);
  $("s5CommPriceGroup").classList.toggle("hidden", Number(s3.commercial_bua_pct) <= 0);
  $("s5ResPriceGroup").classList.toggle("hidden", Number(s3.residential_bua_pct) <= 0);
  $("s4SaleCommHardGroup").classList.toggle("hidden", Number(s3.commercial_bua_pct) <= 0);

  setVal("s4RehabHardCost", s4.rehab_hard_cost_sqft);
  setVal("s4SaleResHardCost", s4.sale_res_hard_cost_sqft);
  setVal("s4SaleCommHardCost", s4.sale_comm_hard_cost_sqft);
  setVal("s4ApprovalFees", s4.approval_fees_sqft_bua);
  setVal("s4SoftCostPct", s4.soft_cost_pct);
  setVal("s4ContingencyPct", s4.contingency_pct);
  setVal("s4MarketingPct", s4.marketing_pct);
  setVal("s4StatUpfrontPct", s4.statutory_upfront_pct);
  setVal("s4JdaStampDuty", s4.jda_stamp_duty_pct);

  setVal("s5BaseResPrice", s5.base_res_price_sqft);
  setVal("s5BaseCommPrice", s5.base_comm_price_sqft);
  setVal("s5PriceEsc", s5.price_escalation_pa_pct);
  setVal("s5ConstQtrs", s5.construction_quarters);
  setVal("s5LaunchPct", s5.launch_presales_pct);
  setVal("s5QtrAbsPct", s5.quarterly_absorption_pct);
  setVal("s5DebtRatio", s5.debt_ratio_pct);
  setVal("s5InterestRate", s5.interest_rate_pa_pct);
  setVal("s5Wacc", s5.wacc_hurdle_pa_pct);
  setVal("s5TaxRate", s5.tax_rate_pct);

  const collNorm = s5.collection_mode === "milestone" ? "rera_clp" : s5.collection_mode;
  document.querySelectorAll("#collectionTemplateCards [data-coll]").forEach((el) => {
    el.classList.toggle("active", el.dataset.coll === collNorm);
  });
}

function updatePlotConversionText(sqm) {
  const val = Number(sqm) || 0;
  $("plotAreaConversion").textContent = `= ${fmtNum(val * SQM_TO_SQFT)} sq.ft · ${(val * SQM_TO_ACRES).toFixed(3)} Acres`;
}

function applyS1BenchmarkMeta(s1Res) {
  if (s1Res.resolved_defaults) {
    state.s1._benchLandCr = s1Res.resolved_defaults.benchmark_land_cost_cr;
    state.s1._benchSdPct = s1Res.resolved_defaults.land_stamp_duty_pct;
    state.s1._benchJvShare =
      state.s1.acquisition_structure === "jv_area_share"
        ? s1Res.resolved_defaults.jv_area_share_pct
        : s1Res.resolved_defaults.jv_revenue_share_pct;
    state.s1._benchDepCr = s1Res.resolved_defaults.jv_deposit_cr;
  }
  state.lastMarketCtx = s1Res.market_context || null;
  if (s1Res.checkpoint) {
    $("roadSlabLabel").textContent = `Slab: ${s1Res.checkpoint.road_slab_label}`;
    $("cpRegimeBadge").textContent = s1Res.checkpoint.regime;
  }
  if (s1Res.market_context) {
    const igr = s1Res.market_context.igr_summary;
    const rera = s1Res.market_context.rera_summary;
    $("igrLocationTag").textContent = s1Res.checkpoint?.micro_market || "";
    $("igrPrimaryMed").textContent = `₹${fmtNum(igr.primary_res_median_sqft)}/sf`;
    $("igrRrRate").textContent = `₹${fmtNum(igr.latest_rr_res_sqft)}/sf`;
    $("igrYoyEsc").textContent = `+${igr.yoy_escalation_pct}% p.a.`;
    $("reraAbsRate").textContent = `${rera.mean_quarterly_absorption_pct}% / qtr`;
  }
}

// ---------------------------------------------------------------------------
// Live Evaluation Loop
// ---------------------------------------------------------------------------
let evalTimer = null;
function scheduleEvaluate(immediate = false) {
  clearTimeout(evalTimer);
  evalTimer = setTimeout(() => runFullEvaluation(), immediate ? 10 : 180);
}

async function runFullEvaluation() {
  try {
    const payload = buildPayload();
    const [s1Res, s6Res] = await Promise.all([
      apiJson("/api/section1/evaluate", "POST", payload.section1),
      apiJson("/api/section6/evaluate", "POST", payload),
    ]);

    applyS1BenchmarkMeta(s1Res);

    const errBox = $("s1ErrorsBox");
    const warnBox = $("s1WarningsBox");
    const errs = s6Res.errors?.length ? s6Res.errors : s1Res.errors || [];
    const warns = s6Res.warnings?.length ? s6Res.warnings : s1Res.warnings || [];
    errBox.innerHTML = errs.map((e) => `<div class="p-2 rounded bg-rose-50 border border-rose-200 text-rose-800">${e.message}</div>`).join("");
    errBox.classList.toggle("hidden", errs.length === 0);
    warnBox.innerHTML = warns.map((w) => `<div class="p-2 rounded bg-amber-50 border border-amber-200 text-amber-900">${w}</div>`).join("");
    warnBox.classList.toggle("hidden", warns.length === 0);

    // Also mirror Cashflow row validation errors cleanly on Step 3
    const cfErrs = errs.filter((e) => String(e.field || "").startsWith("annual_") || String(e.field || "").startsWith("outflow_"));
    $("s3CfErrorsBox").innerHTML = cfErrs.map((e) => `<div class="p-2.5 rounded-lg bg-rose-50 border border-rose-200 text-rose-800 font-medium">${e.message}</div>`).join("");
    $("s3CfErrorsBox").classList.toggle("hidden", cfErrs.length === 0);

    if (s6Res.resolved_inputs) {
      syncInputsFromResolved(s6Res.resolved_inputs);
    }

    if (s6Res.executive_summary) {
      state.lastS6 = s6Res;
      syncCfStateFromServer(s6Res);
      renderLiveSnapshots(s6Res);
      renderUnitMixTable(s6Res.executive_summary.unit_mix, s6Res.executive_summary.mix_summary);
      if (state.activeStep === 3) {
        renderStep3Cashflow(s6Res, false);
      } else if (state.activeStep === 4) {
        renderDashboard(s6Res);
      }
    }
  } catch (err) {
    console.error("Evaluation error:", err);
  }
}

function syncCfStateFromServer(s6) {
  const cfState = s6.executive_summary?.cashflow_table_state;
  if (!cfState) return;
  if (!state.cf.useCustom) {
    state.cf.horizonYears = cfState.horizon_years;
    state.cf.inflowPct = [...cfState.inflow_pct];
    state.cf.outflowPcts = JSON.parse(JSON.stringify(cfState.outflow_pcts));
  } else {
    // Ensure any newly visible active cost keys exist in outflowPcts
    Object.entries(cfState.cost_totals_cr || {}).forEach(([k, tot]) => {
      if (tot > 0 && !state.cf.outflowPcts[k]) {
        state.cf.outflowPcts[k] = resizePctArray(cfState.outflow_pcts[k] || [100], state.cf.horizonYears + 1);
      }
    });
  }
  if (!state.cf.rowExplanations || !Object.keys(state.cf.rowExplanations).length || !state.cf.useCustom) {
    state.cf.rowExplanations = { ...(cfState.row_explanations || {}) };
    state.cf.outflowLogic = cfState.default_outflow_logic || state.cf.outflowLogic;
  }
}

function renderLiveSnapshots(s6) {
  const es = s6.executive_summary;
  const area = es.area_statement;
  const fsi = es.fsi_stack || {};
  const mem = es.member_outflows || {};
  const rc = es.revenue_and_cost;
  const rf = es.returns_and_funding;
  const env = es.regulatory_envelope || {};

  // Top Header Live Bar
  $("liveBarCarpet").textContent = `${fmtNum(area.net_dev_saleable_carpet_sqft)} sf`;
  $("liveBarProjIrr").textContent = fmtPct(rf.project_irr_pct);
  $("liveBarEqIrr").textContent = fmtPct(rf.equity_irr_pct);
  $("liveBarNpv").textContent = fmtInrCr(rf.project_npv_cr);
  $("liveBarPeakEq").textContent = fmtInrCr(rf.peak_equity_funding_cr);

  // Step 1 Snapshot
  $("cpMaxFsi").textContent = `${(fsi.total_sanctioned_fsi ?? 0).toFixed(2)}x`;
  $("cpMaxBua").textContent = `${fmtNum(area.total_permissible_bua_sqft)} sf`;
  $("cpNetSaleBua").textContent = `${fmtNum(area.developer_sale_bua_sqft)} sf`;
  $("cpDevCarpet").textContent = `${fmtNum(area.net_dev_saleable_carpet_sqft)} sf`;

  $("cpFsiBase").textContent = `${(fsi.base_fsi ?? 0).toFixed(2)}x`;
  $("cpFsiInc").textContent = `${(fsi.incentive_fsi ?? 0).toFixed(2)}x`;
  $("cpFsiPaid").textContent = `${(fsi.paid_fsi ?? 0).toFixed(2)}x`;
  $("cpFsiTdr").textContent = `${(fsi.tdr_fsi ?? 0).toFixed(2)}x`;
  $("cpFsiFung").textContent = `${(fsi.fungible_fsi ?? 0).toFixed(2)}x`;

  if (es.scenario === "redevelopment") {
    $("cpMemRehabBua").textContent = `Rehab: ${fmtNum(area.rehab_bua_sqft)} sf`;
    $("cpMemCorpus").textContent = fmtInrCr(mem.corpus_total_cr);
    $("cpMemRent").textContent = fmtInrCr(mem.rent_total_cr);
    const sp = Number(mem.shifting_brokerage_cr || 0) + Number(mem.rehab_paaa_stamp_duty_cr || 0);
    $("cpMemShiftPaaa").textContent = fmtInrCr(sp);
    $("cpMemQ0").textContent = fmtInrCr(mem.q0_upfront_member_outflows_cr);
  }

  $("cpHeight").textContent = `~${env.estimated_height_m ?? "—"}m (${env.estimated_floors ?? "—"}F)`;
  $("cpParking").textContent = `${env.required_parking_bays ?? "—"} bays`;
  $("cpRgSpace").textContent = env.rg_open_space_required ? `${fmtNum(env.rg_open_space_sqm)} sq.m` : "Not req.";
  $("cpRegFlags").innerHTML = (env.advisory_flags || []).map((f) => `<li>${f}</li>`).join("");

  // Step 2 Preview
  $("s2PreviewUnits").textContent = `${es.mix_summary.total_units} units`;
  $("s2PreviewTicket").textContent = fmtInrCr(es.mix_summary.avg_ticket_cr);
  $("s2PreviewRev").textContent = fmtInrCr(rc.dev_escalated_rev_cr);
  $("s2PreviewCost").textContent = fmtInrCr(rc.total_unlevered_cost_cr + rc.total_idc_cr);
  $("s2PreviewProjIrr").textContent = fmtPct(rf.project_irr_pct);
  $("s2PreviewEqIrr").textContent = fmtPct(rf.equity_irr_pct);
  $("s2PreviewPeakEq").textContent = `${fmtInrCr(rf.peak_equity_funding_cr)} (${rf.equity_peak_quarter})`;
  $("s2PreviewHorizon").textContent = `Build: ${es.horizon.construction_quarters}Q (${es.horizon.const_years}Y) · Cashflow Horizon: Y0–Y${es.horizon.horizon_years} · Payback: ${rf.payback_years ? rf.payback_years + " yrs" : "N/A"}`;

  renderStep2CostSplit(s6);
  renderStep2BookingSchedule(s6);
}

function renderStep2BookingSchedule(s6) {
  const es = s6.executive_summary || {};
  const rows = es.booking_schedule || [];
  const hor = es.horizon || {};
  const rc = es.revenue_and_cost || {};
  const collMode = ((s6.resolved_inputs || {}).section5 || {}).collection_mode || "rera_clp";
  const collLabel = collMode === "possession_20_80" ? "20:80 Possession" : collMode === "front_loaded" ? "Front-Loaded CLP" : collMode === "uniform" ? "Uniform" : "Standard RERA CLP";

  $("s5BookingMeta").textContent = `${hor.construction_quarters || "—"}Q Build · ${hor.sellout_quarters || "—"}Q Sellout · ${collLabel}`;

  const tbody = $("s5BookingTbody");
  const tfoot = $("s5BookingTfoot");
  if (!rows.length) {
    tbody.innerHTML = `<tr><td colspan="6" class="px-3 py-3 text-center text-slate-400">No schedule available.</td></tr>`;
    tfoot.innerHTML = "";
    return;
  }

  tbody.innerHTML = rows
    .map((r) => {
      const phaseBadge =
        r.phase === "OC"
          ? `<span class="ml-1 px-1.5 py-0.5 rounded bg-blue-100 text-blue-800 text-[10px] font-bold">OC</span>`
          : r.phase === "Post-OC"
            ? `<span class="ml-1 px-1.5 py-0.5 rounded bg-amber-100 text-amber-800 text-[10px] font-semibold">Post-OC</span>`
            : "";
      const slabTxt = r.phase === "Post-OC" ? "Ready (100%)" : `${r.slab_progress_pct.toFixed(1)}% (${r.cum_slab_pct.toFixed(0)}%)`;
      return `<tr class="${r.phase === "OC" ? "bg-blue-50/50 font-medium" : "bg-white"}">
        <td class="px-2.5 py-1.5 text-left font-semibold text-slate-800 whitespace-nowrap">${r.label} <span class="text-slate-400 font-normal">(${r.year_label})</span>${phaseBadge}</td>
        <td class="px-2.5 py-1.5">${r.booked_pct.toFixed(1)}%</td>
        <td class="px-2.5 py-1.5 text-slate-600">${r.cum_booked_pct.toFixed(1)}%</td>
        <td class="px-2.5 py-1.5 text-slate-600 whitespace-nowrap">${slabTxt}</td>
        <td class="px-2.5 py-1.5">${fmtInrCr(r.dev_booked_rev_cr)}</td>
        <td class="px-2.5 py-1.5 font-semibold text-indigo-800 whitespace-nowrap">${fmtInrCr(r.clp_collection_cr)} <span class="text-[10px] font-normal text-slate-500">(${r.clp_collection_pct.toFixed(1)}%)</span></td>
      </tr>`;
    })
    .join("");

  tfoot.innerHTML = `<tr>
    <td class="px-2.5 py-2 text-left">Total (${rows.length}Q)</td>
    <td class="px-2.5 py-2">100.0%</td>
    <td class="px-2.5 py-2">—</td>
    <td class="px-2.5 py-2">100.0%</td>
    <td class="px-2.5 py-2">${fmtInrCr(rc.dev_escalated_rev_cr)}</td>
    <td class="px-2.5 py-2 text-indigo-900">${fmtInrCr(rc.dev_escalated_rev_cr)} (100%)</td>
  </tr>`;
}

function renderStep2CostSplit(s6) {
  const es = s6.executive_summary;
  const rc = es.revenue_and_cost;
  const rf = es.returns_and_funding;
  const cd = es.cost_detail || {};
  const st = es.statutory_outflows || {};
  const mem = es.member_outflows || {};
  const q0 = es.q0_cash_breakdown || {};
  const area = es.area_statement || {};
  const ri = s6.resolved_inputs || {};
  const s1 = ri.section1 || {};
  const s2 = ri.section2 || {};
  const s4 = ri.section4 || {};
  const s5 = ri.section5 || {};

  const allInCostCr = Number(rc.total_unlevered_cost_cr || 0) + Number(rc.total_idc_cr || 0);
  const pctShare = (v) => (allInCostCr > 0 ? `${((Number(v || 0) / allInCostCr) * 100).toFixed(1)}%` : "0.0%");

  const rows = [];
  if (es.scenario === "greenfield") {
    const landFormula =
      es.acquisition_structure === "outright"
        ? `Land Cost (₹${fmtNum(s1.land_cost_cr ?? (Number(cd.land_or_jda_cr || 0) / (1 + Number(s1.land_stamp_duty_pct || 6) / 100)), 2)} Cr) × (1 + Stamp Duty ${s1.land_stamp_duty_pct ?? 6}%) = ${fmtInrCr(rc.land_or_jda_cr)}`
        : `JDA Stamp Duty ${s4.jda_stamp_duty_pct}% × Landowner Share ${s1.landowner_share_pct}% × Benchmark Land = ${fmtInrCr(rc.land_or_jda_cr)} (Refundable Deposit ${fmtInrCr(cd.refundable_deposit_cr)} goes out Y0 & refunds at OC)`;
    rows.push({
      key: "land",
      label: es.acquisition_structure === "outright" ? "Land + Stamp Duty" : "JDA Stamp Duty",
      val: rc.land_or_jda_cr,
      formula: landFormula,
    });
  }

  rows.push({
    key: "statutory",
    label: "FSI, TDR & Approvals",
    val: rc.total_statutory_cr,
    formula:
      `Paid FSI (${fmtInrCr(st.paid_fsi_premium_cr)}) + TDR (${fmtInrCr(st.tdr_purchase_cr)}) + Sale Fungible (${fmtInrCr(st.sale_fungible_premium_cr)}) + Municipal Approvals [${fmtNum(area.total_permissible_bua_sqft)} sf Total BUA × ₹${fmtNum(s4.approval_fees_sqft_bua)}/sf = ${fmtInrCr(cd.municipal_approvals_cr)}]` +
      (Number(st.rehab_fungible_saved_cr || 0) > 0 ? ` · Saved ₹${st.rehab_fungible_saved_cr} Cr via Rehab Concession` : ""),
  });

  if (es.scenario === "redevelopment") {
    rows.push({
      key: "member",
      label: "Member Corpus, Rent & PAAA",
      val: rc.member_outflows_cr,
      formula:
        `Corpus (${fmtInrCr(mem.corpus_total_cr)}) + Escalated Rent [${s2.rent_duration_months} mos @ ₹${fmtNum(s2.monthly_rent_per_sqft)}/sf/mo, +${s2.rent_escalation_pa_pct}% p.a. = ${fmtInrCr(mem.rent_total_cr)}] + Shifting (${fmtInrCr(mem.shifting_brokerage_cr)}) + PAAA Stamp Duty (${fmtInrCr(mem.rehab_paaa_stamp_duty_cr)})`,
    });
    rows.push({
      key: "rehab_const",
      label: "Rehab Construction",
      val: rc.rehab_total_const_cr,
      formula:
        `Rehab BUA (${fmtNum(area.rehab_bua_sqft)} sf) × ₹${fmtNum(s4.rehab_hard_cost_sqft)}/sf = ${fmtInrCr(cd.rehab_hard_cr)} Hard + ${s4.soft_cost_pct}% Soft (${fmtInrCr(cd.rehab_soft_cr)}) + ${s4.contingency_pct}% Contingency (${fmtInrCr(cd.rehab_cont_cr)})`,
    });
  }

  const saleHardFormulaParts = [];
  if (Number(area.res_sale_bua_sqft || 0) > 0) saleHardFormulaParts.push(`Res ${fmtNum(area.res_sale_bua_sqft)} sf × ₹${fmtNum(s4.sale_res_hard_cost_sqft)}/sf`);
  if (Number(area.comm_sale_bua_sqft || 0) > 0) saleHardFormulaParts.push(`Comm ${fmtNum(area.comm_sale_bua_sqft)} sf × ₹${fmtNum(s4.sale_comm_hard_cost_sqft)}/sf`);
  rows.push({
    key: "sale_const",
    label: "Saleable Construction",
    val: rc.sale_total_const_cr,
    formula: `(${saleHardFormulaParts.join(" + ")}) = ${fmtInrCr(cd.sale_hard_cr)} Hard + ${s4.soft_cost_pct}% Soft (${fmtInrCr(cd.sale_soft_cr)}) + ${s4.contingency_pct}% Contingency (${fmtInrCr(cd.sale_cont_cr)})`,
  });

  rows.push({
    key: "marketing",
    label: "Marketing & Brokerage",
    val: rc.total_mktg_escalated_cr,
    formula: `Gross Escalated GDV (${fmtInrCr(rc.gross_escalated_gdv_cr)}) × Marketing ${s4.marketing_pct}% = ${fmtInrCr(rc.total_mktg_escalated_cr)}`,
  });

  rows.push({
    key: "idc",
    label: "Interest During Const. (IDC)",
    val: rc.total_idc_cr,
    formula: `Σ Annual (Opening Debt × ${s5.interest_rate_pa_pct}%) until swept · Peak Debt ${fmtInrCr(rf.peak_debt_cr)} (Cap = ${s5.debt_ratio_pct}% of Const + Statutory)`,
  });

  const breakEvenPerSqft = Number(area.net_dev_saleable_carpet_sqft || 0) > 0 ? Math.round((allInCostCr * 10000000) / Number(area.net_dev_saleable_carpet_sqft)) : 0;
  rows.push({
    key: "total_all_in",
    label: "Total All-In Cost (incl. IDC)",
    val: allInCostCr,
    isTotal: true,
    formula: `Unlevered Costs (${fmtInrCr(rc.total_unlevered_cost_cr)}) + IDC (${fmtInrCr(rc.total_idc_cr)}) = ${fmtInrCr(allInCostCr)} · Break-even ≈ ₹${fmtNum(breakEvenPerSqft)}/sf on Sale Carpet (${fmtNum(area.net_dev_saleable_carpet_sqft)} sf)`,
  });

  rows.push({
    key: "tax",
    label: `Corporate Tax (${s5.tax_rate_pct}% PAT deduction)`,
    val: rc.total_tax_cr,
    isMemo: true,
    formula: `Max(0, Dev Revenue ${fmtInrCr(rc.dev_escalated_rev_cr)} − All-In Cost ${fmtInrCr(allInCostCr)}) × ${s5.tax_rate_pct}% = ${fmtInrCr(rc.total_tax_cr)}`,
  });

  const body = $("s2CostSplitBody");
  body.innerHTML = rows
    .map((r) => {
      const isOpen = state.openCostFormulas.has(r.key);
      const rowCls = r.isTotal
        ? "bg-slate-900 text-white rounded-lg px-2.5 py-2 font-bold"
        : r.isMemo
          ? "bg-slate-50/70 text-slate-600 rounded px-2 py-1.5 border border-dashed border-slate-200"
          : "py-1.5 border-b border-slate-100 text-slate-800";
      const btnCls = r.isTotal ? "bg-slate-700 hover:bg-slate-600 text-blue-200" : "bg-blue-50 hover:bg-blue-100 text-blue-700 border border-blue-200";
      const shareTxt = r.isMemo || r.isTotal ? "" : `<span class="text-[10px] text-slate-400 mr-1.5">(${pctShare(r.val)})</span>`;
      return `
      <div>
        <div class="flex items-center justify-between gap-2 ${rowCls}">
          <div class="flex items-center gap-1.5 min-w-0">
            <button type="button" class="cost-info-btn inline-flex items-center justify-center w-4 h-4 rounded-full text-[10px] font-bold shrink-0 transition ${btnCls}" data-cost-key="${r.key}" aria-expanded="${isOpen}" title="Show formula">i</button>
            <span class="truncate">${r.label}</span>
          </div>
          <div class="shrink-0 text-right">${shareTxt}<span>${fmtInrCr(r.val)}</span></div>
        </div>
        <div class="${isOpen ? "" : "hidden"} mt-1 mb-1.5 px-2.5 py-2 rounded-lg bg-blue-50/80 border border-blue-200 text-[11px] text-slate-700 leading-snug">
          <strong class="text-blue-950">Formula:</strong> ${r.formula}
        </div>
      </div>`;
    })
    .join("");

  body.querySelectorAll(".cost-info-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const key = btn.dataset.costKey;
      if (state.openCostFormulas.has(key)) state.openCostFormulas.delete(key);
      else state.openCostFormulas.add(key);
      renderStep2CostSplit(s6);
    });
  });

  $("s2PreviewQ0Cash").textContent = `${fmtInrCr(q0.q0_upfront_cash_cr)} (Statutory ${s4.statutory_upfront_pct ?? 50}%${es.scenario === "redevelopment" ? " + Member Y0" : " + Land/Deposit"})`;
}

// ---------------------------------------------------------------------------
// Step 2: Interactive Unit Mix & Optimizer
// ---------------------------------------------------------------------------
function renderUnitMixTable(unitMix, mixSummary) {
  const resSum = mixSummary?.res_active_share_sum ?? 100;
  $("s3ShareSumBadge").textContent = `Res Share: ${resSum}%`;
  $("s3ShareSumBadge").className = `badge ${Math.abs(resSum - 100) <= 0.5 || Number(state.s3.residential_bua_pct) === 0 ? "badge-igr" : "badge-user"}`;
  $("s3ResidualNote").textContent = `Integer-unit fit accounts for ${fmtNum(mixSummary?.total_units)} units (${fmtNum(mixSummary?.unallocated_residual_carpet_sqft, 0)} sf bespoke/terrace residual within sanctioned FSI).`;

  const tbody = $("s3UnitMixTbody");
  tbody.innerHTML = unitMix
    .map(
      (row, idx) => `
    <tr class="${row.active ? "bg-white" : "bg-slate-50/70 text-slate-400"}">
      <td class="px-2.5 py-2">
        <input type="checkbox" class="mix-active h-4 w-4 rounded" data-idx="${idx}" ${row.active ? "checked" : ""} />
      </td>
      <td class="px-2.5 py-2 font-semibold text-slate-800 whitespace-nowrap">${row.config} <span class="text-[10px] font-normal text-slate-400">${row.asset_class === "Residential" ? "Res" : "Comm"}</span></td>
      <td class="px-2.5 py-2">
        <input type="number" min="0" max="100" step="5" class="mix-share form-input w-16 py-1 text-xs text-center" data-idx="${idx}" value="${row.share_pct}" ${row.active ? "" : "disabled"} />
      </td>
      <td class="px-2.5 py-2">
        <input type="number" min="150" max="5000" step="25" class="mix-carpet form-input w-20 py-1 text-xs text-center" data-idx="${idx}" value="${row.avg_carpet_sqft}" ${row.active ? "" : "disabled"} />
      </td>
      <td class="px-2.5 py-2">
        <input type="number" min="0" step="250" class="mix-rate form-input w-24 py-1 text-xs text-center ${row.igr_rate_source === "user_override" ? "border-blue-400 bg-blue-50/40" : ""}" data-idx="${idx}" value="${Math.round(row.igr_rate_sqft || 0)}" title="Rate source: ${row.igr_rate_source || "igr"}" ${row.active ? "" : "disabled"} />
      </td>
      <td class="px-2.5 py-2 text-right font-semibold text-slate-900">${row.units}</td>
      <td class="px-2.5 py-2 text-right whitespace-nowrap">₹${row.avg_ticket_cr.toFixed(2)}</td>
    </tr>`
    )
    .join("");

  tbody.querySelectorAll(".mix-active, .mix-share, .mix-carpet, .mix-rate").forEach((el) => {
    el.addEventListener("change", (e) => {
      const idx = Number(e.target.dataset.idx);
      const mix = JSON.parse(JSON.stringify(state.s3.unit_mix));
      if (e.target.classList.contains("mix-active")) {
        mix[idx].active = e.target.checked;
        if (!e.target.checked) mix[idx].share_pct = 0;
      } else if (e.target.classList.contains("mix-share")) {
        mix[idx].share_pct = parseFloat(e.target.value) || 0;
      } else if (e.target.classList.contains("mix-carpet")) {
        mix[idx].avg_carpet_sqft = parseFloat(e.target.value) || 500;
      } else if (e.target.classList.contains("mix-rate")) {
        const parsedRate = parseFloat(e.target.value);
        mix[idx].igr_rate_sqft = Number.isNaN(parsedRate) ? 0 : Math.max(0, parsedRate);
        mix[idx].igr_rate_source = "user_override";
        state.dirty.delete(mix[idx].asset_class === "Residential" ? "s5.base_res_price_sqft" : "s5.base_comm_price_sqft");
      }
      state.s3.unit_mix = mix;
      state.dirty.add("s3.unit_mix");
      scheduleEvaluate(true);
    });
  });
}

function normalizeUnitMix() {
  if (!state.s3.unit_mix) return;
  const mix = JSON.parse(JSON.stringify(state.s3.unit_mix));
  ["Residential", "Commercial/Retail"].forEach((ac) => {
    const activeRows = mix.filter((r) => r.active && r.asset_class === ac);
    if (!activeRows.length) return;
    const sum = activeRows.reduce((acc, r) => acc + Number(r.share_pct || 0), 0);
    if (sum <= 0) {
      const even = Math.round((100 / activeRows.length) * 10) / 10;
      activeRows.forEach((r) => (r.share_pct = even));
    } else {
      activeRows.forEach((r) => (r.share_pct = Math.round((r.share_pct / sum) * 1000) / 10));
    }
    const diff = Math.round((100 - activeRows.reduce((a, r) => a + r.share_pct, 0)) * 10) / 10;
    if (diff !== 0) activeRows[0].share_pct = Math.round((activeRows[0].share_pct + diff) * 10) / 10;
  });
  state.s3.unit_mix = mix;
  state.dirty.add("s3.unit_mix");
  scheduleEvaluate(true);
}

async function runMixOptimizer() {
  const btn = $("btnRunOptimizer");
  btn.disabled = true;
  $("optBtnText").textContent = "Optimizing...";
  try {
    const data = await apiJson("/api/ai/optimize-rationale", "POST", buildPayload());
    const opt = data.optimization;
    const rat = data.rationale;
    $("optResultsBox").classList.remove("hidden");
    $("optAiRationale").classList.remove("hidden");
    $("optAiRationale").innerHTML = `<strong>${rat.headline}</strong> <span class="text-slate-600">${rat.rationale}</span> <span class="badge badge-ai ml-1">${rat.ai_provider}</span>`;

    $("optCardsGrid").innerHTML = opt.recommendations
      .map(
        (rec, idx) => `
      <div class="bg-white border border-indigo-200 rounded-lg p-3 space-y-2 flex flex-col justify-between">
        <div>
          <div class="flex items-center justify-between gap-1">
            <span class="badge badge-ai">${rec.badge}</span>
            <span class="text-[11px] font-semibold text-slate-500">Price ${rec.price_delta_pct >= 0 ? "+" : ""}${rec.price_delta_pct}%</span>
          </div>
          <div class="text-xs font-bold text-slate-900 mt-1.5">${rec.strategy_label}</div>
          <div class="grid grid-cols-2 gap-1.5 text-[11px] mt-2 tabular-nums">
            <div>Eq IRR: <strong class="text-indigo-800">${fmtPct(rec.equity_irr_pct)}</strong></div>
            <div>NPV: <strong class="text-emerald-700">${fmtInrCr(rec.project_npv_cr)}</strong></div>
            <div>Peak Eq: <strong class="text-amber-800">${fmtInrCr(rec.peak_equity_funding_cr)}</strong></div>
            <div>Absorp: <strong>${rec.quarterly_absorption_pct}%/q</strong></div>
          </div>
        </div>
        <button type="button" class="apply-opt-btn w-full py-1.5 rounded bg-indigo-50 hover:bg-indigo-100 text-indigo-900 text-xs font-semibold border border-indigo-200 transition" data-idx="${idx}">
          Apply Strategy
        </button>
      </div>`
      )
      .join("");

    document.querySelectorAll(".apply-opt-btn").forEach((b) => {
      b.addEventListener("click", () => {
        const rec = opt.recommendations[Number(b.dataset.idx)];
        const ov = rec.apply_overrides;
        state.s3.unit_mix = ov.section3.unit_mix;
        state.dirty.add("s3.unit_mix");
        Object.entries(ov.section5).forEach(([k, v]) => {
          state.s5[k] = v;
          state.dirty.add(`s5.${k}`);
        });
        showToast(`Applied ${rec.badge}: ${rec.strategy_label}`);
        scheduleEvaluate(true);
      });
    });
  } catch (err) {
    showToast(`Optimizer error: ${err.message}`);
  } finally {
    btn.disabled = false;
    $("optBtnText").textContent = "Find Optimal Mix & Price";
  }
}

// ---------------------------------------------------------------------------
// Step 3: Year-on-Year Cashflow Section (Inflow, Outflows, Predictors, Net CF)
// ---------------------------------------------------------------------------
function renderStep3Cashflow(s6, forceRebuild = false) {
  const es = s6.executive_summary;
  const cfState = es.cashflow_table_state;
  const rc = es.revenue_and_cost;
  const rf = es.returns_and_funding;
  if (!cfState) return;

  const hYears = state.cf.horizonYears;
  const nCols = hYears + 1;
  const activeCostKeys = Object.keys(cfState.cost_totals_cr || {}).filter((k) => Number(cfState.cost_totals_cr[k] || 0) > 0);
  const sig = `${es.scenario}:${es.acquisition_structure}:${hYears}:${activeCostKeys.join(",")}`;

  // Badges & KPI Strip
  $("cfScenarioBadge").textContent = es.scenario === "redevelopment" ? "Track 2: Brownfield Redev" : `Track 1: Greenfield (${(es.acquisition_structure || "outright").replaceAll("_", " ")})`;
  $("cfHorizonBadge").textContent = `Y0–Y${hYears} (${nCols} Periods)`;
  $("cfModeBadge").textContent = state.cf.useCustom ? "Custom / AI Phasing Active" : "Auto Model Default";
  $("cfModeBadge").className = `badge ${state.cf.useCustom ? "badge-ai" : "badge-rera"}`;

  $("cfKpiInflow").textContent = fmtInrCr(rc.dev_escalated_rev_cr);
  $("cfKpiOutflow").textContent = fmtInrCr(rc.total_unlevered_cost_cr);
  $("cfKpiProjIrr").textContent = fmtPct(rf.project_irr_pct);
  $("cfKpiEqIrr").textContent = fmtPct(rf.equity_irr_pct);
  $("cfKpiNpv").textContent = fmtInrCr(rf.project_npv_cr);
  $("cfKpiPeakEq").textContent = `${fmtInrCr(rf.peak_equity_funding_cr)} (${rf.equity_peak_quarter})`;

  if (state.cf.inflowLogic) {
    $("cfInflowLogicTip").textContent = state.cf.inflowLogic;
  }
  if (state.cf.outflowLogic) {
    $("cfOutflowLogicTip").textContent = state.cf.outflowLogic;
  }

  // Build or sync tables without disrupting focused input
  const mustRebuild = forceRebuild || state.cf.renderedSignature !== sig;
  const yearHeaders = Array.from({ length: nCols }, (_, i) => `<th class="px-2 py-2 text-center">${i === 0 ? "Y0 (Day 0)" : `Year ${i}`}</th>`).join("");

  if (mustRebuild) {
    state.cf.renderedSignature = sig;
    $("cfInflowThead").innerHTML = `<tr>
      <th class="px-3 py-2 text-left min-w-[200px]">Revenue Line</th>
      <th class="px-2.5 py-2 text-right">Total (₹ Cr)</th>
      ${yearHeaders}
      <th class="px-2.5 py-2 text-center">Row Sum</th>
    </tr>`;

    const inCells = state.cf.inflowPct
      .map(
        (pct, y) => `
      <td class="px-2 py-2 text-center">
        <input type="number" min="0" max="100" step="0.5" class="cf-inflow-input form-input w-16 py-1 text-xs text-center mx-auto" data-y="${y}" value="${pct}" />
        <div class="cf-inflow-amt text-[10px] text-emerald-700 font-semibold mt-0.5" data-y="${y}">—</div>
      </td>`
      )
      .join("");

    $("cfInflowTbody").innerHTML = `<tr>
      <td class="px-3 py-2 text-left font-bold text-slate-900">Total Developer Sales Revenue</td>
      <td id="cfInflowTotalCr" class="px-2.5 py-2 text-right font-bold text-emerald-800">${fmtInrCr(cfState.rev_total_cr)}</td>
      ${inCells}
      <td class="px-2.5 py-2 text-center">
        <div class="flex flex-col items-center gap-1">
          <span id="cfInflowSumBadge" class="badge badge-igr">100.0%</span>
          <button type="button" id="btnNormInflowRow" class="hidden text-[10px] font-semibold text-blue-700 hover:underline">Fix 100%</button>
        </div>
      </td>
    </tr>`;

    $("cfInflowTbody").querySelectorAll(".cf-inflow-input").forEach((inp) => {
      inp.addEventListener("input", (e) => {
        const y = Number(e.target.dataset.y);
        state.cf.useCustom = true;
        state.cf.inflowPct[y] = Math.max(0, parseFloat(e.target.value) || 0);
        updateCfDerivedReadoutsOnly(s6);
        scheduleEvaluate();
      });
    });
    $("btnNormInflowRow").addEventListener("click", () => {
      state.cf.useCustom = true;
      state.cf.inflowPct = normalizePctArray(state.cf.inflowPct);
      renderStep3Cashflow(state.lastS6, true);
      scheduleEvaluate(true);
    });

    // Outflow Table Header & Rows
    $("cfOutflowThead").innerHTML = `<tr>
      <th class="px-3 py-2 text-left min-w-[230px]">Cost Line Item (Hover <strong class="text-blue-700">i</strong>)</th>
      <th class="px-2.5 py-2 text-right">Total (₹ Cr)</th>
      ${yearHeaders}
      <th class="px-2.5 py-2 text-center">Row Sum</th>
    </tr>`;

    const outRowsHtml = activeCostKeys
      .map((k) => {
        const meta = COST_ROW_META[k] || { label: k };
        const totCr = Number(cfState.cost_totals_cr[k] || 0);
        const pctVec = state.cf.outflowPcts[k] || resizePctArray([100], nCols);
        const tip = state.cf.rowExplanations[k] || "Phased % allocation across project years.";
        const cells = pctVec
          .map(
            (pct, y) => `
          <td class="px-2 py-2 text-center">
            <input type="number" min="0" max="100" step="0.5" class="cf-outflow-input form-input w-16 py-1 text-xs text-center mx-auto" data-key="${k}" data-y="${y}" value="${pct}" />
            <div class="cf-outflow-amt text-[10px] text-rose-700 font-medium mt-0.5" data-key="${k}" data-y="${y}">—</div>
          </td>`
          )
          .join("");
        return `<tr>
          <td class="px-3 py-2 text-left font-semibold text-slate-800">
            <div class="flex items-center gap-1.5">
              <div class="info-tip-wrap">
                <button type="button" class="info-tip-btn cf-row-tip-btn" data-key="${k}" title="${tip}">i</button>
                <div class="info-tip-box">${tip}</div>
              </div>
              <span>${meta.label}</span>
            </div>
          </td>
          <td class="cf-outflow-tot px-2.5 py-2 text-right font-bold text-slate-900" data-key="${k}">${fmtInrCr(totCr)}</td>
          ${cells}
          <td class="px-2.5 py-2 text-center">
            <div class="flex flex-col items-center gap-1">
              <span class="cf-out-sum-badge badge badge-igr" data-key="${k}">100.0%</span>
              <button type="button" class="btn-norm-out-row hidden text-[10px] font-semibold text-blue-700 hover:underline" data-key="${k}">Fix 100%</button>
            </div>
          </td>
        </tr>`;
      })
      .join("");

    // Informational non-P&L JV Deposit flow row if applicable
    const depCr = Number(cfState.refundable_deposit_cr || 0);
    const depHtml =
      depCr > 0
        ? `<tr class="bg-indigo-50/40 text-indigo-900">
            <td class="px-3 py-2 text-left font-semibold">JV Refundable Security Deposit <span class="text-[10px] font-normal">(Cash-only · Not P&amp;L)</span></td>
            <td class="px-2.5 py-2 text-right font-bold">₹0.00 Cr net</td>
            ${Array.from({ length: nCols }, (_, y) => {
              const ocY = Math.min(hYears, Math.max(1, es.horizon.const_years || 1));
              const txt = y === 0 ? `-${fmtInrCr(depCr)}` : y === ocY ? `+${fmtInrCr(depCr)}` : "—";
              return `<td class="px-2 py-2 text-center text-[11px] font-semibold">${txt}</td>`;
            }).join("")}
            <td class="px-2.5 py-2 text-center text-[10px] font-semibold">Refund @ Y${Math.min(hYears, Math.max(1, es.horizon.const_years || 1))}</td>
          </tr>`
        : "";

    $("cfOutflowTbody").innerHTML = outRowsHtml + depHtml;

    $("cfOutflowTbody").querySelectorAll(".cf-outflow-input").forEach((inp) => {
      inp.addEventListener("input", (e) => {
        const k = e.target.dataset.key;
        const y = Number(e.target.dataset.y);
        state.cf.useCustom = true;
        state.cf.outflowPcts[k][y] = Math.max(0, parseFloat(e.target.value) || 0);
        updateCfDerivedReadoutsOnly(s6);
        scheduleEvaluate();
      });
    });
    $("cfOutflowTbody").querySelectorAll(".btn-norm-out-row").forEach((btn) => {
      btn.addEventListener("click", () => {
        const k = btn.dataset.key;
        state.cf.useCustom = true;
        state.cf.outflowPcts[k] = normalizePctArray(state.cf.outflowPcts[k]);
        renderStep3Cashflow(state.lastS6, true);
        scheduleEvaluate(true);
      });
    });
    $("cfOutflowTbody").querySelectorAll(".cf-row-tip-btn").forEach((btn) => {
      const showTip = () => {
        const k = btn.dataset.key;
        const meta = COST_ROW_META[k] || { label: k };
        const tip = state.cf.rowExplanations[k] || "";
        $("cfRowHoverBanner").innerHTML = `<strong>${meta.label}:</strong> ${tip}`;
      };
      btn.addEventListener("mouseenter", showTip);
      btn.addEventListener("click", showTip);
    });
  }

  updateCfDerivedReadoutsOnly(s6);
}

function updateCfDerivedReadoutsOnly(s6) {
  const cfState = s6.executive_summary.cashflow_table_state;
  const revTot = Number(cfState.rev_total_cr || 0);
  $("cfInflowTotalCr").textContent = fmtInrCr(revTot);

  state.cf.inflowPct.forEach((p, y) => {
    const inp = $("cfInflowTbody").querySelector(`.cf-inflow-input[data-y="${y}"]`);
    if (inp && document.activeElement !== inp) inp.value = p;
    const amtEl = $("cfInflowTbody").querySelector(`.cf-inflow-amt[data-y="${y}"]`);
    if (amtEl) amtEl.textContent = fmtInrCr(revTot * (Number(p || 0) / 100.0));
  });

  const inSum = Math.round(state.cf.inflowPct.reduce((a, b) => a + (Number(b) || 0), 0) * 10) / 10;
  const inBad = Math.abs(inSum - 100.0) > 0.5;
  $("cfInflowSumBadge").textContent = `${inSum.toFixed(1)}%`;
  $("cfInflowSumBadge").className = `badge ${inBad ? "bg-rose-100 text-rose-800" : "badge-igr"}`;
  $("btnNormInflowRow").classList.toggle("hidden", !inBad);

  Object.entries(cfState.cost_totals_cr || {}).forEach(([k, totCr]) => {
    if (totCr <= 0) return;
    const totEl = $("cfOutflowTbody").querySelector(`.cf-outflow-tot[data-key="${k}"]`);
    if (totEl) totEl.textContent = fmtInrCr(totCr);
    const vec = state.cf.outflowPcts[k] || [];
    vec.forEach((p, y) => {
      const inp = $("cfOutflowTbody").querySelector(`.cf-outflow-input[data-key="${k}"][data-y="${y}"]`);
      if (inp && document.activeElement !== inp) inp.value = p;
      const amtEl = $("cfOutflowTbody").querySelector(`.cf-outflow-amt[data-key="${k}"][data-y="${y}"]`);
      if (amtEl) amtEl.textContent = fmtInrCr(totCr * (Number(p || 0) / 100.0));
    });
    const rSum = Math.round(vec.reduce((a, b) => a + (Number(b) || 0), 0) * 10) / 10;
    const rBad = Math.abs(rSum - 100.0) > 0.5;
    const bEl = $("cfOutflowTbody").querySelector(`.cf-out-sum-badge[data-key="${k}"]`);
    const fixBtn = $("cfOutflowTbody").querySelector(`.btn-norm-out-row[data-key="${k}"]`);
    if (bEl) {
      bEl.textContent = `${rSum.toFixed(1)}%`;
      bEl.className = `cf-out-sum-badge badge ${rBad ? "bg-rose-100 text-rose-800" : "badge-igr"}`;
    }
    if (fixBtn) fixBtn.classList.toggle("hidden", !rBad);
  });

  // Render Annual Summary Table
  const sched = s6.executive_summary.schedule || [];
  $("cfSummaryTbody").innerHTML = sched
    .map(
      (r) => `
    <tr class="${r.equity_cf_cr < 0 ? "bg-rose-50/30" : ""}">
      <td class="px-2.5 py-1.5 text-left font-bold">${r.label}</td>
      <td class="px-2.5 py-1.5">${r.booked_pct}%</td>
      <td class="px-2.5 py-1.5 text-emerald-700 font-semibold">${fmtNum(r.dev_collections_cr, 2)}</td>
      <td class="px-2.5 py-1.5 text-rose-700 font-semibold">${fmtNum(r.total_outflows_cr, 2)}</td>
      <td class="px-2.5 py-1.5 font-semibold ${r.op_cf_pre_tax_cr >= 0 ? "text-emerald-800" : "text-rose-800"}">${fmtNum(r.op_cf_pre_tax_cr, 2)}</td>
      <td class="px-2.5 py-1.5">${fmtNum(r.debt_balance_cr, 2)}</td>
      <td class="px-2.5 py-1.5">${fmtNum(r.interest_cr, 2)}</td>
      <td class="px-2.5 py-1.5">${fmtNum(r.tax_cr, 2)}</td>
      <td class="px-2.5 py-1.5 font-bold ${r.equity_cf_cr >= 0 ? "text-emerald-800" : "text-rose-800"}">${fmtNum(r.equity_cf_cr, 2)}</td>
      <td class="px-2.5 py-1.5 font-bold">${fmtNum(r.cum_equity_cr, 2)}</td>
    </tr>`
    )
    .join("");
}

async function handlePredictInflow() {
  const btn = $("btnPredictInflow");
  btn.disabled = true;
  $("cfPredictInBtnText").textContent = "Analyzing IGR Data...";
  try {
    const res = await apiJson("/api/ai/predict-inflow", "POST", {
      model: buildPayload(),
      horizon_years: state.cf.horizonYears,
    });
    state.cf.useCustom = true;
    state.cf.horizonYears = res.horizon_years;
    state.cf.inflowPct = [...res.inflow_pct];
    state.cf.inflowLogic = res.logic_summary;
    state.cf.inflowProvider = res.ai_provider;
    state.cf.yearlyRationale = res.yearly_rationale || [];

    $("cfInflowLogicTip").textContent = res.logic_summary;
    $("cfInflowAiNote").classList.remove("hidden");
    $("cfInflowAiNote").innerHTML = `<strong>AI Inflow Prediction (${res.ai_provider}):</strong> ${res.logic_summary}` +
      (res.yearly_rationale?.length ? `<div class="mt-1 text-[11px] text-slate-600">${res.yearly_rationale.join(" · ")}</div>` : "");

    showToast("Predicted Year-on-Year sales cash inflow from IGR & RERA data!");
    renderStep3Cashflow(state.lastS6, true);
    scheduleEvaluate(true);
  } catch (err) {
    showToast(`Inflow predict error: ${err.message}`);
  } finally {
    btn.disabled = false;
    $("cfPredictInBtnText").textContent = "Predict Sales Cash Inflow (AI + IGR)";
  }
}

async function handlePredictOutflow() {
  const btn = $("btnPredictOutflow");
  btn.disabled = true;
  $("cfPredictOutBtnText").textContent = "Applying Curves...";
  try {
    const res = await apiJson("/api/predict-outflow", "POST", {
      model: buildPayload(),
      horizon_years: state.cf.horizonYears,
    });
    state.cf.useCustom = true;
    state.cf.horizonYears = res.horizon_years;
    state.cf.outflowPcts = JSON.parse(JSON.stringify(res.outflow_pcts));
    state.cf.rowExplanations = { ...(res.row_explanations || {}) };
    state.cf.outflowLogic = res.overall_logic;
    $("cfOutflowLogicTip").textContent = res.overall_logic;

    showToast(`Applied ${res.scenario === "redevelopment" ? "Brownfield" : "Greenfield"} smart outflow curves!`);
    renderStep3Cashflow(state.lastS6, true);
    scheduleEvaluate(true);
  } catch (err) {
    showToast(`Outflow predict error: ${err.message}`);
  } finally {
    btn.disabled = false;
    $("cfPredictOutBtnText").textContent = "Predict Cost Outflows (Smart Logic)";
  }
}

// ---------------------------------------------------------------------------
// Step 4: Full Executive Dashboard Rendering
// ---------------------------------------------------------------------------
function renderDashboard(s6) {
  const es = s6.executive_summary;
  const area = es.area_statement;
  const rc = es.revenue_and_cost;
  const rf = es.returns_and_funding;
  const env = es.regulatory_envelope || {};

  $("s6ProjectTitle").textContent = es.project_name;
  $("s6ScenarioTag").textContent = es.scenario === "redevelopment" ? "Track 2: Redevelopment" : "Track 1: Greenfield";
  $("s6RegimeTag").textContent = es.regime;
  const collMode = s6.resolved_inputs?.section5?.collection_mode;
  $("s6CollTag").textContent = state.cf.useCustom ? "Custom Y0–YN Cashflow" : collMode === "possession_20_80" ? "20:80 Possession" : collMode === "front_loaded" ? "Front-Loaded CLP" : collMode === "uniform" ? "Uniform" : "Standard RERA CLP";
  if (es.acquisition_structure) {
    $("s6AcqTag").classList.remove("hidden");
    $("s6AcqTag").textContent = es.acquisition_structure.replaceAll("_", " ").toUpperCase();
  } else {
    $("s6AcqTag").classList.add("hidden");
  }
  $("s6SubLine").textContent = `${es.micro_market} · Plot ${fmtNum(area.plot_area_sqft)} sf · ${es.horizon.construction_quarters}Q Build · Y0–Y${es.horizon.horizon_years} Cashflow`;

  // 6 KPIs
  $("kpiNetMargin").textContent = fmtPct(rc.net_margin_pct);
  $("kpiNetProfitCr").textContent = `Net Profit: ${fmtInrCr(rc.net_profit_cr)}`;
  $("kpiGrossMargin").textContent = fmtPct(rc.gross_margin_pct);
  $("kpiGrossProfitCr").textContent = `Gross Profit: ${fmtInrCr(rc.gross_profit_cr)}`;
  $("kpiProjIrr").textContent = fmtPct(rf.project_irr_pct);
  $("kpiWaccNote").textContent = `Hurdle (WACC): ${rf.wacc_hurdle_pa_pct}%`;
  $("kpiEqIrr").textContent = fmtPct(rf.equity_irr_pct);
  $("kpiPeakDebtNote").textContent = `Peak Debt: ${fmtInrCr(rf.peak_debt_cr)}`;
  $("kpiNpv").textContent = fmtInrCr(rf.project_npv_cr);
  $("kpiNpv").className = `text-xl font-bold mt-1 ${rf.project_npv_cr >= 0 ? "text-emerald-700" : "text-rose-700"}`;
  $("kpiNpvStatus").textContent = rf.project_npv_cr >= 0 ? "Value Accretive (> WACC)" : "Below WACC Hurdle";
  $("kpiPeakEq").textContent = `${fmtInrCr(rf.peak_equity_funding_cr)} (${rf.equity_peak_quarter})`;
  $("kpiPayback").textContent = `Payback: ${rf.payback_years ? rf.payback_years + " yrs" : "N/A"}`;

  // Area Waterfall
  $("s6UnitsBadge").textContent = `${es.mix_summary.total_units} Planned Units`;
  const wfRows = [
    ["Plot Area", `${fmtNum(area.plot_area_sqft)} sf`, "text-slate-700"],
    ["Total Permissible BUA", `${fmtNum(area.total_permissible_bua_sqft)} sf (${es.fsi_stack.total_sanctioned_fsi}x)`, "font-semibold text-blue-900"],
    ...(es.scenario === "redevelopment" ? [["Less: Member Rehab BUA", `-${fmtNum(area.rehab_bua_sqft)} sf`, "text-amber-800"]] : []),
    ["Net Developer Sale BUA", `${fmtNum(area.developer_sale_bua_sqft)} sf`, "font-semibold text-slate-900"],
    ["Gross RERA Sale Carpet", `${fmtNum(area.total_gross_sale_carpet_sqft)} sf`, "text-slate-700"],
    ...(area.landowner_total_carpet_sqft > 0 ? [["Less: JV Landowner Carpet", `-${fmtNum(area.landowner_total_carpet_sqft)} sf`, "text-indigo-700"]] : []),
    ["Underwritten Saleable Carpet", `${fmtNum(area.net_dev_saleable_carpet_sqft)} sf`, "font-bold text-emerald-800 bg-emerald-50 rounded px-2 py-1"],
    ["Integer Unit Fit (Mix Table)", `${fmtNum(area.reconciled_dev_carpet_sqft)} sf (${es.mix_summary.total_units} units)`, "text-slate-500 text-[11px]"],
  ];
  $("s6AreaWaterfall").innerHTML = wfRows
    .map(([l, v, cls]) => `<div class="flex items-center justify-between py-1 border-b border-slate-100 ${cls}"><span>${l}</span><span>${v}</span></div>`)
    .join("");
  $("s6EnvelopeSummary").innerHTML = `<div><strong>Envelope:</strong> ~${env.estimated_floors} floors (~${env.estimated_height_m}m) · <strong>Full-Bldg Parking:</strong> ~${env.required_parking_bays} bays · <strong>Setbacks:</strong> ${env.front_setback_m}m / ${env.side_rear_setback_m}m</div>`;

  // Cost & Revenue Breakdown
  $("s6EscLiftBadge").textContent = `Escalation Lift: +${fmtInrCr(rc.escalation_lift_cr)}`;
  const revCostRows = [
    ["Gross Escalated GDV", fmtInrCr(rc.gross_escalated_gdv_cr), "font-semibold text-slate-900"],
    ...(rc.jv_rev_share_deduction_cr > 0 ? [["Less: Landowner Revenue Share", `-${fmtInrCr(rc.jv_rev_share_deduction_cr)}`, "text-indigo-700"]] : []),
    ["Net Developer Revenue", fmtInrCr(rc.dev_escalated_rev_cr), "font-bold text-emerald-800 bg-emerald-50 rounded px-2 py-1"],
    ["Land / JDA Cost", fmtInrCr(rc.land_or_jda_cr), "text-slate-700"],
    ["Statutory FSI/TDR & Approvals", fmtInrCr(rc.total_statutory_cr), "text-slate-700"],
    ...(rc.member_outflows_cr > 0 ? [["Member Corpus, Rent & PAAA", fmtInrCr(rc.member_outflows_cr), "text-amber-800"]] : []),
    ...(rc.rehab_total_const_cr > 0 ? [["Rehab Construction (Hard+Soft+Cont)", fmtInrCr(rc.rehab_total_const_cr), "text-slate-700"]] : []),
    ["Saleable Construction (Hard+Soft+Cont)", fmtInrCr(rc.sale_total_const_cr), "text-slate-700"],
    ["Marketing & Sales Overheads", fmtInrCr(rc.total_mktg_escalated_cr), "text-slate-700"],
    ["Interest During Construction (IDC)", fmtInrCr(rc.total_idc_cr), "text-slate-700"],
    ["Corporate Tax", fmtInrCr(rc.total_tax_cr), "text-slate-700"],
    ["Net Profit After Tax", fmtInrCr(rc.net_profit_cr), "font-bold text-blue-950 bg-blue-50 rounded px-2 py-1"],
  ];
  $("s6CostRevTable").innerHTML = revCostRows
    .map(([l, v, cls]) => `<div class="flex items-center justify-between py-1 border-b border-slate-100 ${cls}"><span>${l}</span><span>${v}</span></div>`)
    .join("");

  // Cash Flow SVG & Table
  renderCashFlowSvg(es.schedule);
  $("s6ScheduleTbody").innerHTML = es.schedule
    .map(
      (r) => `
    <tr class="${r.equity_cf_cr < 0 ? "bg-rose-50/30" : ""}">
      <td class="px-2.5 py-1.5 text-left font-semibold">${r.label}</td>
      <td class="px-2.5 py-1.5">${r.booked_pct}%</td>
      <td class="px-2.5 py-1.5 text-emerald-700">${fmtNum(r.dev_collections_cr, 2)}</td>
      <td class="px-2.5 py-1.5 text-rose-700">${fmtNum(r.total_outflows_cr, 2)}</td>
      <td class="px-2.5 py-1.5">${fmtNum(r.debt_balance_cr, 2)}</td>
      <td class="px-2.5 py-1.5">${fmtNum(r.interest_cr, 2)}</td>
      <td class="px-2.5 py-1.5 font-semibold ${r.equity_cf_cr >= 0 ? "text-emerald-800" : "text-rose-800"}">${fmtNum(r.equity_cf_cr, 2)}</td>
      <td class="px-2.5 py-1.5 font-semibold">${fmtNum(r.cum_equity_cr, 2)}</td>
    </tr>`
    )
    .join("");

  renderSensitivityMatrix(es.sensitivity_matrix);
  renderScenarioComparison(es.track_stress);
}

function renderCashFlowSvg(schedule) {
  const container = $("s6CashFlowChart");
  if (!schedule || !schedule.length) {
    container.innerHTML = "";
    return;
  }
  const W = 900, H = 220, padL = 48, padR = 20, padT = 18, padB = 28;
  const vals = schedule.flatMap((r) => [r.equity_cf_cr, r.cum_equity_cr]);
  const maxV = Math.max(5, ...vals);
  const minV = Math.min(-5, ...vals);
  const span = Math.max(1, maxV - minV);
  const yOf = (v) => padT + ((maxV - v) / span) * (H - padT - padB);
  const yZero = yOf(0);
  const stepW = (W - padL - padR) / schedule.length;
  const barW = Math.min(72, Math.max(10, stepW * 0.45));

  const bars = schedule
    .map((r, i) => {
      const x = padL + i * stepW + (stepW - barW) / 2;
      const yVal = yOf(r.equity_cf_cr);
      const y = Math.min(yVal, yZero);
      const h = Math.max(1.5, Math.abs(yVal - yZero));
      const fill = r.equity_cf_cr >= 0 ? "#10b981" : "#f43f5e";
      const lbl = `<text x="${x + barW / 2}" y="${H - 8}" text-anchor="middle" font-size="10" font-weight="600" fill="#475569">${r.label}</text>`;
      return `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${barW.toFixed(1)}" height="${h.toFixed(1)}" rx="3" fill="${fill}" opacity="0.8"><title>${r.label}: CF ₹${r.equity_cf_cr} Cr | Cum ₹${r.cum_equity_cr} Cr</title></rect>${lbl}`;
    })
    .join("");

  const linePts = schedule
    .map((r, i) => `${(padL + i * stepW + stepW / 2).toFixed(1)},${yOf(r.cum_equity_cr).toFixed(1)}`)
    .join(" ");

  container.innerHTML = `
    <svg viewBox="0 0 ${W} ${H}" class="w-full h-full">
      <line x1="${padL}" y1="${yZero.toFixed(1)}" x2="${W - padR}" y2="${yZero.toFixed(1)}" stroke="#94a3b8" stroke-dasharray="3 3" />
      <text x="6" y="${padT + 8}" font-size="9" fill="#64748b">₹${maxV.toFixed(0)}Cr</text>
      <text x="6" y="${H - padB}" font-size="9" fill="#64748b">₹${minV.toFixed(0)}Cr</text>
      ${bars}
      <polyline fill="none" stroke="#1e3a8a" stroke-width="2.5" points="${linePts}" />
    </svg>`;
}

function renderSensitivityMatrix(matrix) {
  const table = $("s6MatrixTable");
  const metric = state.sensMetric;
  const cols = matrix.cost_deltas;
  const thead = `<thead><tr class="bg-slate-100 text-slate-700"><th class="p-2 border border-slate-200">Price \\ Cost</th>${cols
    .map((c) => `<th class="p-2 border border-slate-200">${c >= 0 ? "+" : ""}${c}%</th>`)
    .join("")}</tr></thead>`;

  const tbody = `<tbody>${matrix.rows
    .map(
      (row) => `<tr><th class="p-2 border border-slate-200 bg-slate-50 font-semibold">${row.price_delta_pct >= 0 ? "+" : ""}${row.price_delta_pct}%</th>${row.cells
        .map((c) => {
          const val = c[metric];
          const txt = metric === "project_npv_cr" ? fmtInrCr(val) : val !== null ? `${val}%` : "N/A";
          let bg = "bg-white";
          if (c.is_base) bg = "bg-blue-100 font-bold ring-2 ring-inset ring-blue-700";
          else if (metric === "project_npv_cr") bg = val >= 0 ? "bg-emerald-50 text-emerald-900" : "bg-rose-50 text-rose-900";
          else if (val !== null) bg = val >= 20 ? "bg-emerald-50 text-emerald-900" : val >= 12 ? "bg-amber-50 text-amber-900" : "bg-rose-50 text-rose-900";
          return `<td class="p-2 border border-slate-200 whitespace-nowrap ${bg}">${txt}</td>`;
        })
        .join("")}</tr>`
    )
    .join("")}</tbody>`;
  table.innerHTML = thead + tbody;
}

function renderScenarioComparison(ts) {
  const body = $("s6StressBody");
  if (ts.type === "greenfield") {
    $("s6StressTitle").textContent = "Greenfield Acquisition Structure Comparison";
    $("s6StressSub").textContent = "Same plot evaluated under Outright vs. JV Revenue vs. JV Area Share";
    body.innerHTML = `<div class="overflow-x-auto border border-slate-200 rounded-lg"><table class="w-full text-right">
      <thead class="bg-slate-50 text-slate-600 border-b border-slate-200"><tr><th class="p-2 text-left">Structure</th><th class="p-2">Eq. IRR</th><th class="p-2">NPV (₹Cr)</th><th class="p-2">Peak Eq.</th></tr></thead>
      <tbody class="divide-y divide-slate-100">${ts.acquisition_comparison
        .map(
          (r) => `<tr class="${r.is_current ? "bg-blue-50/70 font-bold" : ""}">
            <td class="p-2 text-left">${r.label}${r.is_current ? " ★" : ""}</td>
            <td class="p-2 text-indigo-800">${fmtPct(r.equity_irr_pct)}</td>
            <td class="p-2">${fmtInrCr(r.project_npv_cr)}</td>
            <td class="p-2 text-amber-800">${fmtInrCr(r.peak_equity_funding_cr)}</td>
          </tr>`
        )
        .join("")}</tbody></table></div>`;
  } else {
    $("s6StressTitle").textContent = "Redevelopment Negotiation & Delay Stress";
    $("s6StressSub").textContent = "Impact of Extra Free Area % and Construction Delays on Equity IRR";
    const extraHtml = `<div class="border border-slate-200 rounded-lg overflow-hidden"><table class="w-full text-right">
      <thead class="bg-slate-50 text-slate-600 border-b border-slate-200"><tr><th class="p-2 text-left">Extra Area</th><th class="p-2">Sale Carpet</th><th class="p-2">Eq. IRR</th><th class="p-2">NPV</th></tr></thead>
      <tbody class="divide-y divide-slate-100">${ts.extra_area_stress
        .map(
          (r) => `<tr class="${r.is_base ? "bg-blue-50/70 font-bold" : ""}">
            <td class="p-2 text-left">${r.extra_area_pct}%${r.is_base ? " ★" : ""}</td>
            <td class="p-2">${fmtNum(r.net_dev_carpet_sqft)} sf</td>
            <td class="p-2 text-indigo-800">${r.valid ? fmtPct(r.equity_irr_pct) : "Unviable"}</td>
            <td class="p-2">${r.valid ? fmtInrCr(r.project_npv_cr) : "—"}</td>
          </tr>`
        )
        .join("")}</tbody></table></div>`;

    const delayHtml = `<div class="border border-slate-200 rounded-lg overflow-hidden"><table class="w-full text-right">
      <thead class="bg-slate-50 text-slate-600 border-b border-slate-200"><tr><th class="p-2 text-left">Delay</th><th class="p-2">Rent Outflow</th><th class="p-2">Eq. IRR</th><th class="p-2">Peak Eq.</th></tr></thead>
      <tbody class="divide-y divide-slate-100">${ts.delay_stress
        .map(
          (r) => `<tr class="${r.is_base ? "bg-blue-50/70 font-bold" : ""}">
            <td class="p-2 text-left">+${r.delay_quarters}Q (${r.construction_quarters}Q)</td>
            <td class="p-2">${fmtInrCr(r.member_outflows_cr)}</td>
            <td class="p-2 text-indigo-800">${fmtPct(r.equity_irr_pct)}</td>
            <td class="p-2 text-amber-800">${fmtInrCr(r.peak_equity_funding_cr)}</td>
          </tr>`
        )
        .join("")}</tbody></table></div>`;
    body.innerHTML = extraHtml + delayHtml;
  }
}

// ---------------------------------------------------------------------------
// Groq AI Actions: Quick Brief, IC Memo, Interactive What-If
// ---------------------------------------------------------------------------
async function handleParseBrief(autoJumpToDashboard = false) {
  const brief = $("aiBriefInput").value.trim();
  if (!brief) {
    showToast("Enter a site description first.");
    return;
  }
  const btn = autoJumpToDashboard ? $("btnQuickAnalyze") : $("btnParseBrief");
  btn.disabled = true;
  $("aiParseBtnText").textContent = "Parsing...";
  $("quickAnalyzeBtnText").textContent = "Running...";
  try {
    let parsed;
    if (autoJumpToDashboard) {
      resetCashflowCustomState();
      const res = await apiJson("/api/quick-analyze", "POST", { brief });
      parsed = res.parsed_brief;
      if (res.section6?.resolved_inputs) {
        applyResolvedPresetToState(res.section6.resolved_inputs.section1);
        const s1Res = await apiJson("/api/section1/evaluate", "POST", res.section6.resolved_inputs.section1);
        applyS1BenchmarkMeta(s1Res);
        syncInputsFromResolved(res.section6.resolved_inputs);
        state.lastS6 = res.section6;
        syncCfStateFromServer(res.section6);
        if (res.section6.valid && res.section6.executive_summary) {
          renderLiveSnapshots(res.section6);
          renderUnitMixTable(res.section6.executive_summary.unit_mix, res.section6.executive_summary.mix_summary);
          renderStep3Cashflow(res.section6, true);
        }
      }
      setActiveStep(4);
    } else {
      resetCashflowCustomState();
      parsed = await apiJson("/api/ai/parse-brief", "POST", { brief });
      applyParsedToSection1(parsed);
      scheduleEvaluate(true);
    }
    $("aiParseStatus").classList.remove("hidden");
    $("aiParseStatus").textContent = `${parsed.extraction_notes || "Extracted site parameters"} · (${parsed.ai_provider})`;
  } catch (err) {
    showToast(`Brief parse error: ${err.message}`);
  } finally {
    btn.disabled = false;
    $("aiParseBtnText").textContent = "Fill Deal Inputs";
    $("quickAnalyzeBtnText").textContent = "1-Click Quick Analysis →";
  }
}

function applyParsedToSection1(p) {
  state.dirty.clear();
  state.s1 = {
    scenario: p.scenario || "greenfield",
    location_id: p.location_id || "MUM_BANDRA_W",
    project_name: p.project_name || "",
    plot_area_sqm: p.plot_area_sqm || 2500,
    road_width_m: p.road_width_m || 18.3,
    zoning: p.zoning || "Residential",
    acquisition_structure: p.acquisition_structure || "outright",
    land_cost_cr: p.land_cost_cr ?? null,
    land_stamp_duty_pct: null,
    landowner_share_pct: p.landowner_share_pct ?? null,
    refundable_deposit_cr: null,
    existing_members_count: p.existing_members_count || 28,
    existing_carpet_sqft: p.existing_carpet_sqft || 20000,
  };
}

function applyResolvedPresetToState(presetS1) {
  state.dirty.clear();
  resetCashflowCustomState();
  state.s1 = {
    scenario: presetS1.scenario,
    location_id: presetS1.location_id,
    project_name: presetS1.project_name || "",
    plot_area_sqm: presetS1.plot_area_sqm,
    road_width_m: presetS1.road_width_m,
    zoning: presetS1.zoning,
    acquisition_structure: presetS1.acquisition_structure || "outright",
    land_cost_cr: presetS1.land_cost_cr ?? null,
    land_stamp_duty_pct: presetS1.land_stamp_duty_pct ?? null,
    landowner_share_pct: presetS1.landowner_share_pct ?? null,
    refundable_deposit_cr: presetS1.refundable_deposit_cr ?? null,
    existing_members_count: presetS1.existing_members_count ?? 28,
    existing_carpet_sqft: presetS1.existing_carpet_sqft ?? 21500,
  };
}

async function generateIcMemo() {
  $("btnGenIcMemo").disabled = true;
  $("s6IcBtnText").textContent = "Generating...";
  try {
    const res = await apiJson("/api/ai/section6-memo", "POST", buildPayload());
    const m = res.memo;
    const badge = $("s6IcVerdict");
    badge.classList.remove("hidden");
    badge.textContent = m.ic_verdict;
    badge.className = `badge font-bold ${m.ic_verdict === "APPROVE" ? "badge-igr" : m.ic_verdict === "CONDITIONAL APPROVE" ? "badge-user" : "bg-rose-100 text-rose-800"}`;
    $("s6IcMemoBody").innerHTML = `
      <p><strong>Executive Thesis:</strong> ${m.executive_thesis}</p>
      <p><strong>Market Grounding:</strong> ${m.market_grounding}</p>
      ${m.regulatory_note ? `<p><strong>Regulatory &amp; Parking Note:</strong> ${m.regulatory_note}</p>` : ""}
      <p><strong>Downside Risk:</strong> ${m.downside_risk}</p>
      <p><strong>IC Condition / Next Step:</strong> ${m.conditions_or_next_step} <span class="badge badge-ai ml-1">${m.ai_provider}</span></p>`;
  } catch (err) {
    showToast(`IC Memo error: ${err.message}`);
  } finally {
    $("btnGenIcMemo").disabled = false;
    $("s6IcBtnText").textContent = "Generate IC Memo";
  }
}

async function askDealQa() {
  const question = $("s6QaInput").value.trim();
  if (!question) return;
  $("btnAskDealQa").disabled = true;
  $("s6QaBtnText").textContent = "Simulating...";
  try {
    const res = await apiJson("/api/ai/deal-qa", "POST", { question, model: buildPayload() });
    const box = $("s6QaAnswer");
    box.classList.remove("hidden");

    let deltaHtml = "";
    if (res.what_if_delta) {
      const b = res.what_if_delta.base;
      const w = res.what_if_delta.what_if;
      deltaHtml = `
        <div class="bg-white border border-purple-200 rounded-lg p-3 grid grid-cols-2 sm:grid-cols-4 gap-2 tabular-nums">
          <div><div class="text-[10px] text-slate-500">Equity IRR</div><strong>${fmtPct(b.equity_irr_pct)} → <span class="text-indigo-700">${fmtPct(w.equity_irr_pct)}</span></strong></div>
          <div><div class="text-[10px] text-slate-500">Project IRR</div><strong>${fmtPct(b.project_irr_pct)} → <span class="text-blue-800">${fmtPct(w.project_irr_pct)}</span></strong></div>
          <div><div class="text-[10px] text-slate-500">NPV (₹ Cr)</div><strong>${fmtInrCr(b.project_npv_cr)} → <span class="text-emerald-700">${fmtInrCr(w.project_npv_cr)}</span></strong></div>
          <div><div class="text-[10px] text-slate-500">Peak Equity</div><strong>${fmtInrCr(b.peak_equity_funding_cr)} → <span class="text-amber-800">${fmtInrCr(w.peak_equity_funding_cr)}</span></strong></div>
        </div>
        <button id="btnApplyWhatIf" type="button" class="px-3 py-1.5 rounded bg-purple-700 hover:bg-purple-800 text-white text-xs font-semibold transition">
          Apply This What-If Scenario to Model
        </button>`;
    }

    box.innerHTML = `<p>${res.answer} <span class="badge badge-ai ml-1">${res.ai_provider}</span></p>${deltaHtml}`;
    if (res.what_if_delta && $("btnApplyWhatIf")) {
      $("btnApplyWhatIf").addEventListener("click", () => {
        const ov = res.what_if_delta.overrides_applied || {};
        const map = { section1: ["s1", state.s1], section2: ["s2", state.s2], section3: ["s3", state.s3], section4: ["s4", state.s4], section5: ["s5", state.s5] };
        Object.entries(ov).forEach(([sec, kv]) => {
          const [pref, tgt] = map[sec] || [];
          if (!tgt) return;
          Object.entries(kv).forEach(([k, v]) => {
            tgt[k] = v;
            if (pref !== "s1") state.dirty.add(`${pref}.${k}`);
          });
        });
        if (ov.section5 && (ov.section5.collection_mode || ov.section5.construction_quarters)) {
          resetCashflowCustomState();
        }
        showToast("What-If parameters applied to live model!");
        scheduleEvaluate(true);
      });
    }
  } catch (err) {
    showToast(`Analyst error: ${err.message}`);
  } finally {
    $("btnAskDealQa").disabled = false;
    $("s6QaBtnText").textContent = "Run What-If / Ask";
  }
}

// ---------------------------------------------------------------------------
// CSV Export & Data Explorer
// ---------------------------------------------------------------------------
function downloadCsv() {
  const sched = state.lastS6?.executive_summary?.schedule;
  if (!sched) return;
  const headers = ["Period", "Inflow_Pct", "Cum_Inflow_Pct", "Dev_Collections_Cr", "Total_Outflows_Cr", "Debt_Bal_Cr", "IDC_Cr", "Equity_CF_Cr", "Cum_Equity_Cr"];
  const lines = [
    headers.join(","),
    ...sched.map((r) => [r.label, r.booked_pct, r.cum_booked_pct, r.dev_collections_cr, r.total_outflows_cr, r.debt_balance_cr, r.interest_cr, r.equity_cf_cr, r.cum_equity_cr].join(",")),
  ];
  const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8;" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "propfeas_annual_cashflow.csv";
  a.click();
}

async function loadExplorerData() {
  const loc = $("explorerLocFilter").value;
  const sub = $("explorerSubFilter").value;
  $("explorerSubFilter").classList.toggle("hidden", state.explorerTab !== "igr");
  if (state.explorerTab === "igr") {
    const params = new URLSearchParams();
    if (loc) params.set("location_id", loc);
    if (sub) params.set("transaction_type", sub);
    const q = params.toString() ? `?${params.toString()}` : "";
    const res = await apiJson(`/api/data/igr${q}`);
    $("explorerCountBadge").textContent = `${res.count} transactions`;
    $("explorerThead").innerHTML = `<tr><th class="p-2">Quarter</th><th class="p-2">Market</th><th class="p-2">Type</th><th class="p-2">Config</th><th class="p-2 text-right">Carpet (sf)</th><th class="p-2 text-right">Rate (₹/sf)</th><th class="p-2 text-right">RR (₹/sf)</th></tr>`;
    $("explorerTbody").innerHTML = res.transactions
      .slice(0, 80)
      .map((t) => `<tr><td class="p-2">${t.quarter}</td><td class="p-2">${t.micro_market}</td><td class="p-2">${t.transaction_type}</td><td class="p-2">${t.configuration}</td><td class="p-2 text-right">${t.rera_carpet_sqft}</td><td class="p-2 text-right font-semibold">₹${fmtNum(t.rate_per_sqft_carpet)}</td><td class="p-2 text-right">₹${fmtNum(t.ready_reckoner_rate_sqft)}</td></tr>`)
      .join("");
  } else {
    const q = loc ? `?location_id=${encodeURIComponent(loc)}` : "";
    const res = await apiJson(`/api/data/rera${q}`);
    $("explorerCountBadge").textContent = `${res.count} projects`;
    $("explorerThead").innerHTML = `<tr><th class="p-2">Project</th><th class="p-2">Market</th><th class="p-2">Type</th><th class="p-2 text-right">Plot (sqm)</th><th class="p-2 text-right">FSI</th><th class="p-2 text-right">Eff.</th><th class="p-2 text-right">Sold %</th><th class="p-2 text-right">Absorp/Q</th></tr>`;
    $("explorerTbody").innerHTML = res.projects
      .map((p) => `<tr><td class="p-2 font-semibold">${p.project_name}</td><td class="p-2">${p.micro_market}</td><td class="p-2">${p.development_type}</td><td class="p-2 text-right">${fmtNum(p.plot_area_sqm)}</td><td class="p-2 text-right">${p.total_sanctioned_fsi}x</td><td class="p-2 text-right">${(p.efficiency_carpet_to_bua * 100).toFixed(1)}%</td><td class="p-2 text-right">${p.inventory_sold_pct}%</td><td class="p-2 text-right">${p.avg_quarterly_absorption_pct}%</td></tr>`)
      .join("");
  }
}

// ---------------------------------------------------------------------------
// Wire Event Listeners & Init
// ---------------------------------------------------------------------------
function bindEvents() {
  [1, 2, 3, 4].forEach((n) => $(`stepBtn${n}`).addEventListener("click", () => setActiveStep(n)));
  $("btnToStep2").addEventListener("click", () => setActiveStep(2));
  $("btnBackTo1").addEventListener("click", () => setActiveStep(1));
  $("btnToStep3").addEventListener("click", () => setActiveStep(3));
  $("btnBackTo2").addEventListener("click", () => setActiveStep(2));
  $("btnToStep4").addEventListener("click", () => setActiveStep(4));
  $("btnBackTo3").addEventListener("click", () => setActiveStep(3));

  $("btnToggleAiBar").addEventListener("click", () => {
    const hidden = $("aiBarBody").classList.toggle("hidden");
    $("btnToggleAiBar").textContent = hidden ? "Show AI Brief" : "Hide AI Brief";
  });

  document.querySelectorAll(".preset-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      applyResolvedPresetToState(PRESETS[btn.dataset.preset]);
      showToast(`Loaded ${btn.textContent} preset`);
      scheduleEvaluate(true);
    });
  });

  $("btnParseBrief").addEventListener("click", () => handleParseBrief(false));
  $("btnQuickAnalyze").addEventListener("click", () => handleParseBrief(true));

  const resetDownstreamOverrides = () => {
    state.dirty.clear();
    resetCashflowCustomState();
  };

  $("cardTrackGreenfield").addEventListener("click", () => {
    state.s1.scenario = "greenfield";
    resetDownstreamOverrides();
    scheduleEvaluate(true);
  });
  $("cardTrackRedevelopment").addEventListener("click", () => {
    state.s1.scenario = "redevelopment";
    resetDownstreamOverrides();
    scheduleEvaluate(true);
  });
  document.querySelectorAll("#locationCards [data-loc]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.s1.location_id = btn.dataset.loc;
      state.s1.land_cost_cr = null;
      state.s1.land_stamp_duty_pct = null;
      state.s1.landowner_share_pct = null;
      state.s1.refundable_deposit_cr = null;
      resetDownstreamOverrides();
      scheduleEvaluate(true);
    });
  });

  document.querySelectorAll("[data-zoning]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.s1.zoning = btn.dataset.zoning;
      state.dirty.delete("s3.residential_bua_pct");
      state.dirty.delete("s3.commercial_bua_pct");
      state.dirty.delete("s3.unit_mix");
      state.dirty.delete("s5.base_res_price_sqft");
      state.dirty.delete("s5.base_comm_price_sqft");
      scheduleEvaluate(true);
    });
  });

  document.querySelectorAll("[data-acq]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.s1.acquisition_structure = btn.dataset.acq;
      state.s1.landowner_share_pct = null;
      state.s1.refundable_deposit_cr = null;
      resetCashflowCustomState();
      scheduleEvaluate(true);
    });
  });

  $("unitSqmBtn").addEventListener("click", () => {
    state.unitMode = "sqm";
    $("unitSqmBtn").className = "px-2 py-0.5 bg-blue-800 text-white";
    $("unitSqftBtn").className = "px-2 py-0.5 bg-white text-slate-600";
    $("plotAreaInput").value = state.s1.plot_area_sqm;
  });
  $("unitSqftBtn").addEventListener("click", () => {
    state.unitMode = "sqft";
    $("unitSqftBtn").className = "px-2 py-0.5 bg-blue-800 text-white";
    $("unitSqmBtn").className = "px-2 py-0.5 bg-white text-slate-600";
    $("plotAreaInput").value = Math.round(state.s1.plot_area_sqm * SQM_TO_SQFT);
  });

  $("plotAreaInput").addEventListener("input", (e) => {
    const raw = parseFloat(e.target.value);
    if (!Number.isNaN(raw) && raw > 0) {
      state.s1.plot_area_sqm = state.unitMode === "sqm" ? raw : raw / SQM_TO_SQFT;
      updatePlotConversionText(state.s1.plot_area_sqm);
      scheduleEvaluate();
    }
  });

  $("projectName").addEventListener("input", (e) => (state.s1.project_name = e.target.value));
  $("roadWidthInput").addEventListener("input", (e) => {
    const v = parseFloat(e.target.value);
    if (!Number.isNaN(v) && v > 0) {
      state.s1.road_width_m = v;
      scheduleEvaluate();
    }
  });
  document.querySelectorAll(".road-pill").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.s1.road_width_m = parseFloat(btn.dataset.road);
      $("roadWidthInput").value = state.s1.road_width_m;
      scheduleEvaluate(true);
    });
  });

  const bindS1Num = (id, key) => {
    $(id).addEventListener("input", (e) => {
      const v = parseFloat(e.target.value);
      state.s1[key] = Number.isNaN(v) ? null : v;
      scheduleEvaluate();
    });
  };
  bindS1Num("landCostCr", "land_cost_cr");
  bindS1Num("landStampDutyPct", "land_stamp_duty_pct");
  bindS1Num("landownerSharePct", "landowner_share_pct");
  bindS1Num("refundableDepositCr", "refundable_deposit_cr");
  bindS1Num("existingMembersInput", "existing_members_count");
  bindS1Num("existingCarpetInput", "existing_carpet_sqft");

  $("btnResetLandBenchmark").addEventListener("click", () => {
    state.s1.land_cost_cr = null;
    scheduleEvaluate(true);
  });

  const bindOverride = (id, targetObj, prefix, key, isInt = false) => {
    $(id).addEventListener("input", (e) => {
      const v = isInt ? parseInt(e.target.value, 10) : parseFloat(e.target.value);
      if (!Number.isNaN(v)) {
        targetObj[key] = v;
        state.dirty.add(`${prefix}.${key}`);
        scheduleEvaluate();
      }
    });
  };

  bindOverride("s2ExtraAreaPct", state.s2, "s2", "extra_area_pct");
  bindOverride("s2BaseFsi", state.s2, "s2", "base_fsi");
  bindOverride("s2IncentiveFsi", state.s2, "s2", "incentive_fsi");
  bindOverride("s2PaidFsi", state.s2, "s2", "paid_fsi");
  bindOverride("s2TdrFsi", state.s2, "s2", "tdr_fsi");
  bindOverride("s2FungiblePct", state.s2, "s2", "fungible_pct");
  $("s2RehabConcessional").addEventListener("change", (e) => {
    state.s2.rehab_fungible_concessional = e.target.checked;
    state.dirty.add("s2.rehab_fungible_concessional");
    scheduleEvaluate(true);
  });
  bindOverride("s2CorpusVal", state.s2, "s2", "corpus_per_sqft");
  bindOverride("s2CorpusUpfrontPct", state.s2, "s2", "corpus_upfront_pct");
  bindOverride("s2MonthlyRent", state.s2, "s2", "monthly_rent_per_sqft");
  bindOverride("s2RentMonths", state.s2, "s2", "rent_duration_months", true);
  bindOverride("s2UpfrontRentMonths", state.s2, "s2", "upfront_rent_months", true);
  bindOverride("s2RentEsc", state.s2, "s2", "rent_escalation_pa_pct");
  bindOverride("s2ShiftBrok", state.s2, "s2", "shifting_brokerage_per_member");
  bindOverride("s2PaaaSd", state.s2, "s2", "rehab_paaa_stamp_duty_pct");
  bindOverride("s2RehabEff", state.s2, "s2", "rehab_efficiency");

  $("s3ResPct").addEventListener("input", (e) => {
    const v = Math.min(100, Math.max(0, parseFloat(e.target.value) || 0));
    state.s3.residential_bua_pct = v;
    state.s3.commercial_bua_pct = Math.round((100 - v) * 10) / 10;
    state.dirty.add("s3.residential_bua_pct");
    state.dirty.add("s3.commercial_bua_pct");
    scheduleEvaluate();
  });
  bindOverride("s3ResEff", state.s3, "s3", "res_efficiency");
  bindOverride("s3CommEff", state.s3, "s3", "comm_efficiency");

  bindOverride("s4RehabHardCost", state.s4, "s4", "rehab_hard_cost_sqft");
  bindOverride("s4SaleResHardCost", state.s4, "s4", "sale_res_hard_cost_sqft");
  bindOverride("s4SaleCommHardCost", state.s4, "s4", "sale_comm_hard_cost_sqft");
  bindOverride("s4ApprovalFees", state.s4, "s4", "approval_fees_sqft_bua");
  bindOverride("s4SoftCostPct", state.s4, "s4", "soft_cost_pct");
  bindOverride("s4ContingencyPct", state.s4, "s4", "contingency_pct");
  bindOverride("s4MarketingPct", state.s4, "s4", "marketing_pct");
  bindOverride("s4StatUpfrontPct", state.s4, "s4", "statutory_upfront_pct");
  bindOverride("s4JdaStampDuty", state.s4, "s4", "jda_stamp_duty_pct");

  bindOverride("s5BaseResPrice", state.s5, "s5", "base_res_price_sqft");
  bindOverride("s5BaseCommPrice", state.s5, "s5", "base_comm_price_sqft");
  bindOverride("s5PriceEsc", state.s5, "s5", "price_escalation_pa_pct");
  bindOverride("s5ConstQtrs", state.s5, "s5", "construction_quarters", true);
  bindOverride("s5LaunchPct", state.s5, "s5", "launch_presales_pct");
  bindOverride("s5QtrAbsPct", state.s5, "s5", "quarterly_absorption_pct");
  bindOverride("s5DebtRatio", state.s5, "s5", "debt_ratio_pct");
  bindOverride("s5InterestRate", state.s5, "s5", "interest_rate_pa_pct");
  bindOverride("s5Wacc", state.s5, "s5", "wacc_hurdle_pa_pct");
  bindOverride("s5TaxRate", state.s5, "s5", "tax_rate_pct");

  document.querySelectorAll("#collectionTemplateCards [data-coll]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.s5.collection_mode = btn.dataset.coll;
      state.dirty.add("s5.collection_mode");
      resetCashflowCustomState();
      scheduleEvaluate(true);
    });
  });

  $("btnResetS2Defaults").addEventListener("click", (e) => {
    e.preventDefault();
    [...state.dirty].filter((k) => k.startsWith("s2.")).forEach((k) => state.dirty.delete(k));
    resetCashflowCustomState();
    scheduleEvaluate(true);
  });
  $("btnResetS3Defaults").addEventListener("click", () => {
    [...state.dirty].filter((k) => k.startsWith("s3.")).forEach((k) => state.dirty.delete(k));
    state.dirty.delete("s5.base_res_price_sqft");
    state.dirty.delete("s5.base_comm_price_sqft");
    scheduleEvaluate(true);
  });
  $("btnResetS4S5Defaults").addEventListener("click", (e) => {
    e.preventDefault();
    [...state.dirty].filter((k) => k.startsWith("s4.") || k.startsWith("s5.")).forEach((k) => state.dirty.delete(k));
    resetCashflowCustomState();
    scheduleEvaluate(true);
  });

  $("btnNormalizeMix").addEventListener("click", normalizeUnitMix);
  $("btnRunOptimizer").addEventListener("click", runMixOptimizer);

  // Step 3 Cashflow Controls & Predictors
  $("btnPredictInflow").addEventListener("click", handlePredictInflow);
  $("btnPredictOutflow").addEventListener("click", handlePredictOutflow);
  $("btnCfAddYear").addEventListener("click", () => {
    if (state.cf.horizonYears >= 8) {
      showToast("Maximum horizon is 8 years (Y0–Y8).");
      return;
    }
    state.cf.useCustom = true;
    state.cf.horizonYears += 1;
    const nLen = state.cf.horizonYears + 1;
    state.cf.inflowPct = resizePctArray(state.cf.inflowPct, nLen);
    Object.keys(state.cf.outflowPcts).forEach((k) => {
      state.cf.outflowPcts[k] = resizePctArray(state.cf.outflowPcts[k], nLen);
    });
    renderStep3Cashflow(state.lastS6, true);
    scheduleEvaluate(true);
  });
  $("btnCfRemoveYear").addEventListener("click", () => {
    if (state.cf.horizonYears <= 2) {
      showToast("Minimum horizon is 2 years (Y0–Y2).");
      return;
    }
    state.cf.useCustom = true;
    state.cf.horizonYears -= 1;
    const nLen = state.cf.horizonYears + 1;
    state.cf.inflowPct = resizePctArray(state.cf.inflowPct, nLen);
    Object.keys(state.cf.outflowPcts).forEach((k) => {
      state.cf.outflowPcts[k] = resizePctArray(state.cf.outflowPcts[k], nLen);
    });
    renderStep3Cashflow(state.lastS6, true);
    scheduleEvaluate(true);
  });
  $("btnCfNormalizeAll").addEventListener("click", () => {
    state.cf.useCustom = true;
    state.cf.inflowPct = normalizePctArray(state.cf.inflowPct);
    Object.keys(state.cf.outflowPcts).forEach((k) => {
      state.cf.outflowPcts[k] = normalizePctArray(state.cf.outflowPcts[k]);
    });
    showToast("Normalized all Revenue and Cost rows to 100.0%");
    renderStep3Cashflow(state.lastS6, true);
    scheduleEvaluate(true);
  });
  $("btnCfReset").addEventListener("click", () => {
    resetCashflowCustomState();
    showToast("Reset Year-on-Year phasing to model defaults");
    scheduleEvaluate(true);
  });

  $("btnToggleScheduleTable").addEventListener("click", () => {
    const hidden = $("s6ScheduleWrap").classList.toggle("hidden");
    $("btnToggleScheduleTable").textContent = hidden ? "Show Y0–YN Schedule" : "Hide Y0–YN Schedule";
  });

  $("btnToggleBookingSchedule").addEventListener("click", () => {
    const hidden = $("s5BookingScheduleWrap").classList.toggle("hidden");
    $("btnToggleBookingSchedule").textContent = hidden ? "Show" : "Hide";
  });

  document.querySelectorAll(".sens-metric-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.sensMetric = btn.dataset.metric;
      document.querySelectorAll(".sens-metric-btn").forEach((b) => {
        b.className = b === btn ? "sens-metric-btn px-2 py-1 rounded bg-white shadow-sm text-blue-900" : "sens-metric-btn px-2 py-1 rounded text-slate-600";
      });
      if (state.lastS6) renderSensitivityMatrix(state.lastS6.executive_summary.sensitivity_matrix);
    });
  });

  $("btnDownloadCsv").addEventListener("click", downloadCsv);
  $("btnPrintReport").addEventListener("click", () => window.print());
  $("btnGenIcMemo").addEventListener("click", generateIcMemo);
  $("btnAskDealQa").addEventListener("click", askDealQa);
  document.querySelectorAll(".qa-sample-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      $("s6QaInput").value = btn.dataset.q;
      askDealQa();
    });
  });

  $("btnOpenMethodology").addEventListener("click", () => $("methodologyModal").classList.remove("hidden"));
  $("btnCloseMethodology").addEventListener("click", () => $("methodologyModal").classList.add("hidden"));
  $("btnOpenExplorer").addEventListener("click", () => {
    $("explorerModal").classList.remove("hidden");
    loadExplorerData();
  });
  $("btnCloseExplorer").addEventListener("click", () => $("explorerModal").classList.add("hidden"));
  $("tabIgrData").addEventListener("click", () => {
    state.explorerTab = "igr";
    $("tabIgrData").classList.add("active");
    $("tabReraData").classList.remove("active");
    loadExplorerData();
  });
  $("tabReraData").addEventListener("click", () => {
    state.explorerTab = "rera";
    $("tabReraData").classList.add("active");
    $("tabIgrData").classList.remove("active");
    loadExplorerData();
  });
  $("explorerLocFilter").addEventListener("change", loadExplorerData);
  $("explorerSubFilter").addEventListener("change", loadExplorerData);
}

async function init() {
  bindEvents();
  try {
    const h = await apiJson("/api/health");
    $("groqStatusDot").className = `w-2 h-2 rounded-full ${h.groq_configured ? "bg-emerald-500" : "bg-amber-400"}`;
    $("groqStatusText").textContent = h.groq_configured ? "Groq AI Ready" : "Offline Fallback";
  } catch {
    $("groqStatusText").textContent = "Server Error";
  }
  scheduleEvaluate(true);
}

document.addEventListener("DOMContentLoaded", init);
