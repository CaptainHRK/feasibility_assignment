"""
Section 5 & Cashflow Deterministic Engine: Revenue Phasing, Sales Velocity,
Annual Cashflow Allocation (Y0..YN), Smart Outflow Curves, Debt/IDC, and Return Metrics.

Maintains strict continuity from Sections 1, 2, 3, and 4 (Cost & Revenue totals)
while enabling user/AI Year-on-Year % overrides for Step 3 (Cashflow) and Step 4 (Feasibility).
"""

from __future__ import annotations

import math
from typing import Any

from engine.cost_engine import evaluate_section4
from engine.market_data import CRORE, get_market_context, load_market_demand_curves


def _to_float(val: Any, fallback: float) -> float:
    if val is None or val == "":
        return fallback
    try:
        return float(val)
    except (TypeError, ValueError):
        return fallback


def _bell_weights(n: int, front_load: float = 0.0) -> list[float]:
    """Generates smooth normalized S-curve / Bell-curve weights over n periods."""
    if n <= 0:
        return []
    if n == 1:
        return [1.0]
    raw = []
    for i in range(n):
        x = (i + 0.5) / n
        w = math.sin(math.pi * x) ** 1.15 + 0.22
        if front_load > 0:
            w *= 1.0 + front_load * (1.0 - x)
        raw.append(w)
    tot = sum(raw)
    return [w / tot for w in raw]


def _normalize_pct_list(raw_weights: list[float], dec: int = 1) -> list[float]:
    """Normalizes non-negative weights into percentages summing cleanly to 100.0."""
    n = len(raw_weights)
    if n == 0:
        return []
    clean = [max(0.0, float(v)) for v in raw_weights]
    tot = sum(clean)
    if tot <= 0:
        out = [0.0] * n
        out[0] = 100.0
        return out
    scaled = [round((v / tot) * 100.0, dec) for v in clean]
    diff = round(100.0 - sum(scaled), dec)
    if abs(diff) > 1e-9:
        peak_idx = max(range(n), key=lambda i: clean[i])
        scaled[peak_idx] = round(max(0.0, scaled[peak_idx] + diff), dec)
    return scaled


def _npv_periodic(cashflows: list[float], annual_rate_pct: float, periods_per_year: int = 1) -> float:
    r_annual = annual_rate_pct / 100.0
    if r_annual <= -1.0:
        return 0.0
    r_p = (1.0 + r_annual) ** (1.0 / periods_per_year) - 1.0
    return sum(cf / ((1.0 + r_p) ** t) for t, cf in enumerate(cashflows))


def _irr_annual_pct(cashflows: list[float], periods_per_year: int = 1) -> float | None:
    """Computes annualized IRR (%) via bisection from periodic cash flows."""
    has_pos = any(cf > 1e-6 for cf in cashflows)
    has_neg = any(cf < -1e-6 for cf in cashflows)
    if not (has_pos and has_neg):
        return None

    def f(rp: float) -> float:
        return sum(cf / ((1.0 + rp) ** t) for t, cf in enumerate(cashflows))

    low, high = -0.85, 4.0
    if f(low) * f(high) > 0:
        grid = [low + i * 0.03 for i in range(170)]
        found = False
        for a, b in zip(grid, grid[1:]):
            if f(a) * f(b) <= 0:
                low, high = a, b
                found = True
                break
        if not found:
            return None

    for _ in range(85):
        mid = 0.5 * (low + high)
        f_mid = f(mid)
        if abs(f_mid) < 1e-8 or (high - low) < 1e-8:
            rp = mid
            break
        if f(low) * f_mid <= 0:
            high = mid
        else:
            low = mid
    else:
        rp = 0.5 * (low + high)

    if rp <= -0.99:
        return None
    annual = ((1.0 + rp) ** periods_per_year) - 1.0
    return round(annual * 100.0, 2)


def _aggregate_q_to_year_weights(q_vals: list[float], horizon_years: int) -> list[float]:
    """Aggregates [Q0, Q1..Q4, Q5..Q8, ...] into [Y0, Y1, ..., YN]."""
    y_vals = [0.0] * (horizon_years + 1)
    if not q_vals:
        return y_vals
    y_vals[0] = float(q_vals[0])
    for t in range(1, len(q_vals)):
        y_idx = min(horizon_years, ((t - 1) // 4) + 1)
        y_vals[y_idx] += float(q_vals[t])
    return y_vals


def get_section5_defaults(
    section1_payload: dict[str, Any],
    section2_payload: dict[str, Any] | None = None,
    section3_payload: dict[str, Any] | None = None,
    section4_payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    s4_eval = evaluate_section4(
        {
            "section1": section1_payload,
            "section2": section2_payload or {},
            "section3": section3_payload or {},
            "section4": section4_payload or {},
        }
    )
    if not s4_eval.get("checkpoint"):
        raise ValueError("Complete valid Sections 1–4 inputs first.")

    cp3 = s4_eval["section3_eval"]["checkpoint"]
    cp1 = s4_eval["section3_eval"]["section2_eval"]["section1_eval"]["checkpoint"]
    loc_id = cp1["location_id"]

    ctx = get_market_context(loc_id)
    igr = ctx["igr_summary"]
    rera = ctx["rera_summary"]
    cf = ctx["regulatory"]["cost_and_finance_defaults"]
    ms = cp3["mix_summary"]

    base_res = float(ms["weighted_res_price_sqft"] or igr["primary_res_median_sqft"])
    base_comm = float(ms["weighted_comm_price_sqft"] or igr["primary_comm_median_sqft"])

    return {
        "defaults": {
            "base_res_price_sqft": round(base_res, 0),
            "base_comm_price_sqft": round(base_comm, 0),
            "price_escalation_pa_pct": round(float(igr["yoy_escalation_pct"]), 2),
            "construction_quarters": int(max(6, round(float(rera["mean_duration_quarters"])))),
            "launch_presales_pct": 15.0,
            "quarterly_absorption_pct": round(float(rera["mean_quarterly_absorption_pct"]), 2),
            "collection_mode": "rera_clp",
            "debt_ratio_pct": round(float(cf["debt_to_cost_ratio"]) * 100.0, 1),
            "interest_rate_pa_pct": round(float(cf["interest_rate_pa"]) * 100.0, 2),
            "wacc_hurdle_pa_pct": round(float(cf["discount_rate_wacc_pa"]) * 100.0, 2),
            "tax_rate_pct": 25.17,
        },
        "collection_templates": load_market_demand_curves().get("collection_templates", []),
    }


def _resolve_clp_weights(collection_mode: str) -> tuple[str, float, float, float, str]:
    mode_norm = "rera_clp" if collection_mode == "milestone" else collection_mode
    templates = {t["id"]: t for t in load_market_demand_curves().get("collection_templates", [])}
    tmpl = templates.get(mode_norm)
    if tmpl:
        return (
            mode_norm,
            float(tmpl["booking_pct"]),
            float(tmpl["construction_pct"]),
            float(tmpl["oc_pct"]),
            tmpl["label"],
        )
    if mode_norm == "uniform":
        return mode_norm, 1.0, 0.0, 0.0, "Uniform on Booking"
    if mode_norm == "possession_20_80":
        return mode_norm, 0.20, 0.0, 0.80, "20:80 Possession-Linked"
    if mode_norm == "front_loaded":
        return mode_norm, 0.25, 0.70, 0.05, "Fast-Track Front-Loaded"
    return "rera_clp", 0.10, 0.85, 0.05, "Standard RERA CLP"


def build_smart_outflow_schedule(
    *,
    scenario: str,
    acq: str | None,
    horizon_years: int,
    const_years: int,
    stat_upfront_pct: float,
    corpus_upfront_pct: float,
    upfront_rent_months: int,
    rent_duration_months: int,
    inflow_pct: list[float],
    cost_totals_cr: dict[str, float],
) -> tuple[dict[str, list[float]], dict[str, str], str]:
    """
    Deterministic Smart Outflow Phasing Rules across Year 0 .. Year N
    for both Track 1 (Greenfield) and Track 2 (Brownfield Redevelopment).
    """
    n_cols = horizon_years + 1
    oc_year = max(1, min(horizon_years, const_years))
    outflow_pcts: dict[str, list[float]] = {}
    row_explanations: dict[str, str] = {}

    # 1. Land / JDA Acquisition (Greenfield only)
    if cost_totals_cr.get("land_or_jda", 0.0) > 0:
        w = [0.0] * n_cols
        w[0] = 100.0
        outflow_pcts["land_or_jda"] = w
        row_explanations["land_or_jda"] = (
            "Outright land purchase & stamp duty occur 100% upfront at Year 0 closing."
            if acq == "outright"
            else "JDA stamp duty hits Year 0 upon agreement execution (Refundable Deposit goes out Year 0 and returns at OC)."
        )

    # 2. Statutory FSI/TDR & Approvals
    if cost_totals_cr.get("statutory", 0.0) > 0:
        up = max(0.0, min(100.0, stat_upfront_pct))
        rem = 100.0 - up
        w = [0.0] * n_cols
        w[0] = up
        if rem > 0:
            if oc_year == 1:
                w[1] = rem
            else:
                w[1] = rem * 0.60
                tail_yrs = oc_year - 1
                for y in range(2, oc_year + 1):
                    w[y] = (rem * 0.40) / tail_yrs
        outflow_pcts["statutory"] = _normalize_pct_list(w)
        row_explanations["statutory"] = (
            f"Upfront {up:.0f}% at Year 0 (IOD & base approvals); balance split 60% in Year 1 (CC/TDR) and 40% through Year {oc_year} (OC)."
        )

    # 3. Track 2 Brownfield Member Entitlements (3 explicit rows)
    if scenario == "redevelopment":
        if cost_totals_cr.get("member_corpus", 0.0) > 0:
            cup = max(0.0, min(100.0, corpus_upfront_pct))
            w = [0.0] * n_cols
            w[0] = cup
            w[oc_year] += 100.0 - cup
            outflow_pcts["member_corpus"] = _normalize_pct_list(w)
            row_explanations["member_corpus"] = (
                f"Member corpus split {cup:.0f}% at Year 0 vacating and {100.0 - cup:.0f}% upon OC handover in Year {oc_year}."
            )

        if cost_totals_cr.get("member_rent", 0.0) > 0:
            adv_ratio = min(1.0, max(0.0, upfront_rent_months / max(1, rent_duration_months)))
            w = [0.0] * n_cols
            w[0] = adv_ratio * 100.0
            rem = (1.0 - adv_ratio) * 100.0
            if rem > 0:
                # Slight annual escalation tilt across build years 1..oc_year
                build_w = [1.0 + 0.06 * (y - 1) for y in range(1, oc_year + 1)]
                bsum = sum(build_w)
                for idx, bw in enumerate(build_w, start=1):
                    w[idx] = rem * (bw / bsum)
            outflow_pcts["member_rent"] = _normalize_pct_list(w)
            row_explanations["member_rent"] = (
                f"Advance {upfront_rent_months} of {rent_duration_months} mos paid at Year 0 ({outflow_pcts['member_rent'][0]:.1f}%); ongoing escalated rent paid Years 1–{oc_year}."
            )

        if cost_totals_cr.get("member_shifting_paaa", 0.0) > 0:
            w = [0.0] * n_cols
            w[0] = 100.0
            outflow_pcts["member_shifting_paaa"] = w
            row_explanations["member_shifting_paaa"] = (
                "Shifting/brokerage and PAAA stamp duty are paid 100% upfront in Year 0 when society members execute agreements and vacate."
            )

        if cost_totals_cr.get("rehab_const", 0.0) > 0:
            rehab_yrs = max(2, min(oc_year, int(math.ceil(oc_year * 0.85))))
            bw = _bell_weights(rehab_yrs, front_load=0.25)
            w = [0.0] * n_cols
            for idx, v in enumerate(bw, start=1):
                w[idx] = v * 100.0
            outflow_pcts["rehab_const"] = _normalize_pct_list(w)
            row_explanations["rehab_const"] = (
                f"Front-weighted S/Bell curve across Years 1–{rehab_yrs} so member rehab tower tops out cleanly ahead of sale handover."
            )

    # 4. Saleable Construction (Bell / S-Curve across Y1..oc_year)
    if cost_totals_cr.get("sale_const", 0.0) > 0:
        bw = _bell_weights(oc_year, front_load=0.0)
        w = [0.0] * n_cols
        for idx, v in enumerate(bw, start=1):
            w[idx] = v * 100.0
        outflow_pcts["sale_const"] = _normalize_pct_list(w)
        row_explanations["sale_const"] = (
            f"Classic construction S/Bell curve across Years 1–{oc_year} (0% Year 0, peaking mid-structure/MEP, tapering into finishing)."
        )

    # 5. Marketing & Brokerage (Launch floor + sales inflow tracking)
    if cost_totals_cr.get("marketing", 0.0) > 0:
        mw = [0.0] * n_cols
        for y in range(n_cols):
            mw[y] = float(inflow_pct[y]) if y < len(inflow_pct) else 0.0
        # Blend 20% Year 1 launch readiness with 80% sales-linked curve
        launch_floor = [0.0] * n_cols
        launch_floor[1 if n_cols > 1 else 0] = 100.0
        blended = [0.20 * launch_floor[y] + 0.80 * mw[y] for y in range(n_cols)]
        outflow_pcts["marketing"] = _normalize_pct_list(blended)
        row_explanations["marketing"] = (
            "Blends a 20% Year 1 launch campaign spike with 80% brokerage/advertising paced alongside sales inflows."
        )

    overall_logic = (
        f"{'Brownfield Redevelopment' if scenario == 'redevelopment' else 'Greenfield'} cost-phasing logic over {horizon_years} years: "
        f"Land/JDA, Shifting, PAAA, and Q0 statutory premiums are front-loaded in Year 0; Rehab & Saleable construction follow S/Bell curves across Years 1–{oc_year}; "
        f"Marketing tracks launch + sales inflows."
    )
    return outflow_pcts, row_explanations, overall_logic


def predict_cost_cash_outflow(payload: dict[str, Any], horizon_years: int | None = None) -> dict[str, Any]:
    """API-ready Smart Cost Outflow Predictor supporting both Greenfield and Brownfield."""
    ev5 = evaluate_section5(payload)
    if not ev5.get("checkpoint"):
        raise ValueError("Complete valid Sections 1–2 inputs before predicting outflows.")
    cp5 = ev5["checkpoint"]
    cf_state = cp5["cashflow_table_state"]
    target_h = int(horizon_years or cf_state["horizon_years"])
    target_h = max(2, min(8, target_h))

    inflow_pct = list(cf_state["inflow_pct"])
    if len(inflow_pct) != target_h + 1:
        inflow_pct = _normalize_pct_list(
            (inflow_pct + [0.0] * (target_h + 1))[: target_h + 1]
        )

    s2_in = payload.get("section2") or {}
    s4_in = payload.get("section4") or {}
    cp4 = ev5["section4_eval"]["checkpoint"]
    cp2 = ev5["section4_eval"]["section3_eval"]["section2_eval"]["checkpoint"]
    mem2 = cp2["member_outflows"]
    cp1 = cp2  # scenario metadata from cp5

    const_qtrs = int(cp5["horizon"]["construction_quarters"])
    const_years = max(1, min(target_h, int(math.ceil(const_qtrs / 4.0))))
    stat_up = _to_float(s4_in.get("statutory_upfront_pct"), 50.0)
    corp_up = _to_float(s2_in.get("corpus_upfront_pct"), 50.0)
    up_rent_m = int(_to_float(s2_in.get("upfront_rent_months"), mem2.get("upfront_rent_months", 12)))
    rent_dur_m = int(_to_float(s2_in.get("rent_duration_months"), max(12, const_qtrs * 3)))

    outflow_pcts, row_explanations, overall_logic = build_smart_outflow_schedule(
        scenario=cp5["scenario"],
        acq=cp5.get("acquisition_structure"),
        horizon_years=target_h,
        const_years=const_years,
        stat_upfront_pct=stat_up,
        corpus_upfront_pct=corp_up,
        upfront_rent_months=up_rent_m,
        rent_duration_months=rent_dur_m,
        inflow_pct=inflow_pct,
        cost_totals_cr=cf_state["cost_totals_cr"],
    )
    return {
        "horizon_years": target_h,
        "scenario": cp5["scenario"],
        "outflow_pcts": outflow_pcts,
        "row_explanations": row_explanations,
        "overall_logic": overall_logic,
    }


def _run_annual_cashflow_model(
    *,
    horizon_years: int,
    oc_year: int,
    dev_escalated_rev_cr: float,
    cost_totals_cr: dict[str, float],
    inflow_pct: list[float],
    outflow_pcts: dict[str, list[float]],
    refundable_deposit_cr: float,
    max_debt_cr: float,
    interest_rate_pa: float,
    wacc_pa: float,
    tax_rate_pct: float,
) -> dict[str, Any]:
    """Runs Year 0 .. Year N unlevered/levered cash flow ledger, Debt/IDC sweep, Tax, IRR, NPV & Payback."""
    n_cols = horizon_years + 1
    inflows_cr = [dev_escalated_rev_cr * (float(inflow_pct[y]) / 100.0) for y in range(n_cols)]

    outflow_by_key_y: dict[str, list[float]] = {}
    outflows_cr = [0.0] * n_cols
    for key, tot_cr in cost_totals_cr.items():
        if tot_cr <= 0:
            outflow_by_key_y[key] = [0.0] * n_cols
            continue
        pct_vec = outflow_pcts.get(key) or ([100.0] + [0.0] * horizon_years)
        line = [tot_cr * (float(pct_vec[y]) / 100.0) for y in range(n_cols)]
        outflow_by_key_y[key] = line
        for y in range(n_cols):
            outflows_cr[y] += line[y]

    deposit_out = [0.0] * n_cols
    deposit_in = [0.0] * n_cols
    if refundable_deposit_cr > 0:
        deposit_out[0] = refundable_deposit_cr
        deposit_in[min(horizon_years, max(1, oc_year))] = refundable_deposit_cr

    op_cf_pre_tax = [
        inflows_cr[y] + deposit_in[y] - outflows_cr[y] - deposit_out[y] for y in range(n_cols)
    ]

    # Annual Debt Drawdown, IDC & Cash Sweep (Y0 sponsor-equity funded; Y1..YN facility active)
    ann_rate = interest_rate_pa / 100.0
    debt_drawn_y = [0.0] * n_cols
    debt_repaid_y = [0.0] * n_cols
    interest_y = [0.0] * n_cols
    debt_balance_y = [0.0] * n_cols
    levered_pbt_cf = [0.0] * n_cols

    debt_bal = 0.0
    levered_pbt_cf[0] = op_cf_pre_tax[0]
    for y in range(1, n_cols):
        opening = debt_bal
        interest = opening * ann_rate
        interest_y[y] = interest
        net_before_debt = op_cf_pre_tax[y] - interest
        if net_before_debt < 0:
            draw = min(-net_before_debt, max(0.0, max_debt_cr - debt_bal))
            debt_bal += draw
            debt_drawn_y[y] = draw
            levered_pbt_cf[y] = net_before_debt + draw
        else:
            repay = min(net_before_debt, debt_bal)
            debt_bal -= repay
            debt_repaid_y[y] = repay
            levered_pbt_cf[y] = net_before_debt - repay
        debt_balance_y[y] = debt_bal

    total_idc_cr = round(sum(interest_y), 2)
    peak_debt_cr = round(max(debt_balance_y), 2)

    total_unlevered_cost_cr = round(sum(cost_totals_cr.values()), 2)
    gross_profit_cr = round(dev_escalated_rev_cr - total_unlevered_cost_cr, 2)
    gross_margin_pct = round((gross_profit_cr / dev_escalated_rev_cr) * 100.0, 2) if dev_escalated_rev_cr > 0 else 0.0
    pbt_cr = round(gross_profit_cr - total_idc_cr, 2)

    tax_factor = tax_rate_pct / 100.0
    total_unlev_tax = max(0.0, gross_profit_cr) * tax_factor
    total_lev_tax = max(0.0, pbt_cr) * tax_factor

    unlev_tax_y = [0.0] * n_cols
    lev_tax_y = [0.0] * n_cols
    pos_unlev = sum(max(0.0, c) for c in op_cf_pre_tax)
    pos_lev = sum(max(0.0, c) for c in levered_pbt_cf)
    for y in range(n_cols):
        if pos_unlev > 0 and op_cf_pre_tax[y] > 0:
            unlev_tax_y[y] = total_unlev_tax * (op_cf_pre_tax[y] / pos_unlev)
        if pos_lev > 0 and levered_pbt_cf[y] > 0:
            lev_tax_y[y] = total_lev_tax * (levered_pbt_cf[y] / pos_lev)

    unlevered_cf = [op_cf_pre_tax[y] - unlev_tax_y[y] for y in range(n_cols)]
    equity_cf = [levered_pbt_cf[y] - lev_tax_y[y] for y in range(n_cols)]

    net_profit_cr = round(pbt_cr - total_lev_tax, 2)
    net_margin_pct = round((net_profit_cr / dev_escalated_rev_cr) * 100.0, 2) if dev_escalated_rev_cr > 0 else 0.0

    cum_unlev: list[float] = []
    cum_eq: list[float] = []
    ru, re_val = 0.0, 0.0
    for y in range(n_cols):
        ru += unlevered_cf[y]
        re_val += equity_cf[y]
        cum_unlev.append(ru)
        cum_eq.append(re_val)

    min_u = min(cum_unlev)
    min_e = min(cum_eq)
    unlev_peak_y = cum_unlev.index(min_u)
    eq_peak_y = cum_eq.index(min_e)

    peak_unlevered_funding_cr = round(abs(min(0.0, min_u)), 2)
    peak_equity_funding_cr = round(abs(min(0.0, min_e)), 2)

    payback_years: float | None = None
    for y in range(max(1, eq_peak_y), n_cols):
        if cum_eq[y] >= 0 and cum_eq[y - 1] < 0:
            denom = cum_eq[y] - cum_eq[y - 1]
            frac = (-cum_eq[y - 1]) / denom if denom > 1e-9 else 0.0
            payback_years = round((y - 1) + frac, 2)
            break
        elif cum_eq[0] >= 0 and y == 1 and cum_eq[1] >= 0:
            payback_years = 0.0
            break

    project_irr = _irr_annual_pct(unlevered_cf, periods_per_year=1)
    equity_irr = _irr_annual_pct(equity_cf, periods_per_year=1)
    project_npv_cr = round(_npv_periodic(unlevered_cf, wacc_pa, periods_per_year=1), 2)

    schedule = []
    cum_inflow_pct = 0.0
    for y in range(n_cols):
        p_in = round(float(inflow_pct[y]), 1)
        cum_inflow_pct = round(min(100.0, cum_inflow_pct + p_in), 1)
        schedule.append(
            {
                "year_idx": y,
                "quarter_idx": y,
                "label": f"Y{y}",
                "booked_pct": p_in,
                "cum_booked_pct": cum_inflow_pct,
                "dev_collections_cr": round(inflows_cr[y], 2),
                "deposit_flow_cr": round(deposit_in[y] - deposit_out[y], 2),
                "total_outflows_cr": round(outflows_cr[y] + deposit_out[y], 2),
                "cost_outflows_excl_dep_cr": round(outflows_cr[y], 2),
                "op_cf_pre_tax_cr": round(op_cf_pre_tax[y], 2),
                "unlevered_cf_cr": round(unlevered_cf[y], 2),
                "debt_drawn_cr": round(debt_drawn_y[y], 2),
                "interest_cr": round(interest_y[y], 2),
                "debt_repaid_cr": round(debt_repaid_y[y], 2),
                "debt_balance_cr": round(debt_balance_y[y], 2),
                "tax_cr": round(lev_tax_y[y], 2),
                "equity_cf_cr": round(equity_cf[y], 2),
                "cum_unlevered_cr": round(cum_unlev[y], 2),
                "cum_equity_cr": round(cum_eq[y], 2),
            }
        )

    return {
        "total_unlevered_cost_cr": total_unlevered_cost_cr,
        "total_idc_cr": total_idc_cr,
        "peak_debt_cr": peak_debt_cr,
        "total_tax_cr": round(total_lev_tax, 2),
        "gross_profit_cr": gross_profit_cr,
        "gross_margin_pct": gross_margin_pct,
        "pbt_cr": pbt_cr,
        "net_profit_cr": net_profit_cr,
        "net_margin_pct": net_margin_pct,
        "project_irr_pct": project_irr,
        "equity_irr_pct": equity_irr,
        "project_npv_cr": project_npv_cr,
        "peak_unlevered_funding_cr": peak_unlevered_funding_cr,
        "unlevered_peak_quarter": f"Y{unlev_peak_y}",
        "peak_equity_funding_cr": peak_equity_funding_cr,
        "equity_peak_quarter": f"Y{eq_peak_y}",
        "payback_quarters": round(payback_years * 4.0, 1) if payback_years is not None else None,
        "payback_years": payback_years,
        "schedule": schedule,
        "outflow_by_key_y": {k: [round(x, 2) for x in v] for k, v in outflow_by_key_y.items()},
    }


def evaluate_section5(payload: dict[str, Any]) -> dict[str, Any]:
    s1_in = payload.get("section1") or {}
    s2_in = payload.get("section2") or {}
    s3_in = payload.get("section3") or {}
    s4_in = payload.get("section4") or {}
    s5_in = payload.get("section5") or {}

    s4_eval = evaluate_section4(
        {"section1": s1_in, "section2": s2_in, "section3": s3_in, "section4": s4_in}
    )
    if not s4_eval.get("checkpoint"):
        return {
            "valid": False,
            "errors": [{"field": "section4", "message": "Complete valid Sections 1–4 inputs first."}],
            "warnings": [],
            "section4_eval": s4_eval,
            "checkpoint": None,
        }

    defs = get_section5_defaults(s1_in, s2_in, s3_in, s4_in)["defaults"]

    cp4 = s4_eval["checkpoint"]
    cb4 = cp4["cost_breakdown"]
    s3_eval = s4_eval["section3_eval"]
    cp3 = s3_eval["checkpoint"]
    area = cp3["area_statement"]
    s2_eval = s3_eval["section2_eval"]
    cp2 = s2_eval["checkpoint"]
    mem2 = cp2["member_outflows"]
    cp1 = s2_eval["section1_eval"]["checkpoint"]
    bm1 = cp1["branch_metrics"]

    scenario = cp1["scenario"]
    acq = bm1.get("acquisition_structure")

    errors: list[dict[str, str]] = list(s4_eval.get("errors", []))
    warnings: list[str] = []

    base_res_price = _to_float(s5_in.get("base_res_price_sqft"), defs["base_res_price_sqft"])
    base_comm_price = _to_float(s5_in.get("base_comm_price_sqft"), defs["base_comm_price_sqft"])
    price_esc_pa = _to_float(s5_in.get("price_escalation_pa_pct"), defs["price_escalation_pa_pct"])
    const_qtrs = int(round(_to_float(s5_in.get("construction_quarters"), defs["construction_quarters"])))
    launch_pct = _to_float(s5_in.get("launch_presales_pct"), defs["launch_presales_pct"])
    qtr_abs_pct = _to_float(s5_in.get("quarterly_absorption_pct"), defs["quarterly_absorption_pct"])
    collection_mode = str(s5_in.get("collection_mode", defs["collection_mode"]))
    debt_ratio_pct = _to_float(s5_in.get("debt_ratio_pct"), defs["debt_ratio_pct"])
    interest_rate_pa = _to_float(s5_in.get("interest_rate_pa_pct"), defs["interest_rate_pa_pct"])
    wacc_pa = _to_float(s5_in.get("wacc_hurdle_pa_pct"), defs["wacc_hurdle_pa_pct"])
    tax_rate_pct = _to_float(s5_in.get("tax_rate_pct"), defs["tax_rate_pct"])

    if base_res_price < 0 or base_comm_price < 0:
        errors.append({"field": "price", "message": "Selling prices cannot be negative."})
    if not (4 <= const_qtrs <= 32):
        errors.append({"field": "construction_quarters", "message": "Construction duration must be between 4 and 32 quarters."})
    if not (0 <= launch_pct <= 100):
        errors.append({"field": "launch_presales_pct", "message": "Launch pre-sales % must be between 0% and 100%."})
    if qtr_abs_pct <= 0 or qtr_abs_pct > 50:
        errors.append({"field": "quarterly_absorption_pct", "message": "Quarterly absorption velocity must be > 0% and <= 50%."})
    if not (0 <= debt_ratio_pct <= 85):
        errors.append({"field": "debt_ratio_pct", "message": "Debt ratio must be between 0% and 85%."})
    if not (0 <= interest_rate_pa <= 30) or not (1 <= wacc_pa <= 35):
        errors.append({"field": "rates", "message": "Interest rate or WACC is outside valid bounds."})
    if not (0 <= tax_rate_pct <= 45):
        errors.append({"field": "tax_rate_pct", "message": "Effective tax rate must be between 0% and 45%."})

    # 1. Baseline Sales Bookings & CLP Collections (determines Total Escalated Revenue & Default Inflow %)
    res_carpet = float(area["dev_res_carpet_sqft"])
    comm_carpet = float(area["dev_comm_carpet_sqft"])

    booked_pct_by_q: dict[int, float] = {}
    cum_sold = 0.0
    q = 1
    max_horizon = max(const_qtrs + 12, 24)
    while cum_sold < 99.999 and q <= max_horizon:
        if q == 1:
            step = min(100.0, launch_pct)
        else:
            step = min(100.0 - cum_sold, qtr_abs_pct)
        if q == max_horizon and cum_sold + step < 100.0:
            step = 100.0 - cum_sold
        booked_pct_by_q[q] = step
        cum_sold += step
        q += 1

    last_sales_q = max(booked_pct_by_q.keys()) if booked_pct_by_q else const_qtrs
    total_quarters = max(const_qtrs, last_sales_q)

    if last_sales_q > const_qtrs:
        warnings.append(
            f"At {qtr_abs_pct:.1f}%/qtr absorption, full sellout takes {last_sales_q} quarters ({last_sales_q - const_qtrs} post-OC tail quarters)."
        )

    booked_gross_rev_cr = [0.0] * (total_quarters + 1)
    gross_collections_cr = [0.0] * (total_quarters + 1)
    const_s_weights = _bell_weights(const_qtrs, front_load=0.0)
    cum_s = [0.0] * (const_qtrs + 1)
    for t in range(1, const_qtrs + 1):
        cum_s[t] = cum_s[t - 1] + const_s_weights[t - 1]

    mode_norm, c_book_pct, c_const_pct, c_oc_pct, collection_label = _resolve_clp_weights(collection_mode)

    for k, pct_sold in booked_pct_by_q.items():
        years_elapsed = (k - 1) / 4.0
        esc_mult = (1.0 + price_esc_pa / 100.0) ** years_elapsed
        rev_k = (
            (res_carpet * (pct_sold / 100.0) * base_res_price * esc_mult)
            + (comm_carpet * (pct_sold / 100.0) * base_comm_price * esc_mult)
        ) / CRORE
        booked_gross_rev_cr[k] = rev_k

        if mode_norm == "uniform":
            gross_collections_cr[k] += rev_k
        else:
            if k <= const_qtrs:
                catchup = cum_s[k]
                gross_collections_cr[k] += rev_k * (c_book_pct + c_const_pct * catchup)
                for t in range(k + 1, const_qtrs + 1):
                    gross_collections_cr[t] += rev_k * (c_const_pct * const_s_weights[t - 1])
                gross_collections_cr[const_qtrs] += rev_k * c_oc_pct
            else:
                gross_collections_cr[k] += rev_k

    dev_share_factor = (
        float(bm1["developer_share_pct"]) / 100.0
        if (scenario == "greenfield" and acq == "jv_revenue_share")
        else 1.0
    )
    dev_collections_cr = [g * dev_share_factor for g in gross_collections_cr]
    gross_escalated_gdv_cr = round(sum(booked_gross_rev_cr), 2)
    dev_escalated_rev_cr = round(sum(dev_collections_cr), 2)

    raw_mktg = s4_in.get("marketing_pct")
    mktg_pct = (float(raw_mktg) if raw_mktg is not None else float(cb4.get("marketing_pct", 3.5))) / 100.0
    total_mktg_escalated_cr = round(gross_escalated_gdv_cr * mktg_pct, 2)

    # 2. Itemized Step 2 Cost Buckets (summing cleanly to total_unlevered_cost)
    if scenario == "redevelopment":
        c_corp = float(mem2.get("corpus_total_cr", 0.0))
        c_rent = float(mem2.get("rent_total_cr", 0.0))
        c_sp = round(max(0.0, float(cb4["member_outflows_cr"]) - c_corp - c_rent), 2)
        cost_totals_cr: dict[str, float] = {
            "statutory": float(cb4["total_statutory_cr"]),
            "member_corpus": c_corp,
            "member_rent": c_rent,
            "member_shifting_paaa": c_sp,
            "rehab_const": float(cb4["rehab_total_const_cr"]),
            "sale_const": float(cb4["sale_total_const_cr"]),
            "marketing": total_mktg_escalated_cr,
        }
    else:
        cost_totals_cr = {
            "land_or_jda": float(cb4["land_or_jda_cr"]),
            "statutory": float(cb4["total_statutory_cr"]),
            "sale_const": float(cb4["sale_total_const_cr"]),
            "marketing": total_mktg_escalated_cr,
        }

    # 3. Resolve Annual Phasing (Y0 .. YN): custom Step 3 overrides vs default smart phasing
    ann_in = s5_in.get("annual_cashflow") or {}
    use_custom = bool(ann_in.get("use_custom"))

    default_horizon_y = max(3, min(8, int(math.ceil(total_quarters / 4.0))))
    horizon_years = int(ann_in.get("horizon_years") or default_horizon_y) if use_custom else default_horizon_y
    horizon_years = max(2, min(8, horizon_years))
    const_years = max(1, min(horizon_years, int(math.ceil(const_qtrs / 4.0))))

    default_inflow_pct = _normalize_pct_list(_aggregate_q_to_year_weights(dev_collections_cr, horizon_years))

    booking_schedule: list[dict[str, Any]] = []
    cum_booked = 0.0
    total_dev_coll = sum(dev_collections_cr)
    for k in range(1, total_quarters + 1):
        b_pct = round(booked_pct_by_q.get(k, 0.0), 2)
        cum_booked = round(min(100.0, cum_booked + b_pct), 2)
        slab_q_pct = round(const_s_weights[k - 1] * 100.0, 1) if k <= const_qtrs else 0.0
        cum_slab_pct = round(cum_s[k] * 100.0, 1) if k <= const_qtrs else 100.0
        esc_mult = (1.0 + price_esc_pa / 100.0) ** ((k - 1) / 4.0)
        dev_booked_cr = round(booked_gross_rev_cr[k] * dev_share_factor, 2)
        coll_cr = round(dev_collections_cr[k], 2)
        coll_pct = round((dev_collections_cr[k] / total_dev_coll) * 100.0, 2) if total_dev_coll > 0 else 0.0
        y_idx = min(horizon_years, ((k - 1) // 4) + 1)
        booking_schedule.append(
            {
                "quarter_idx": k,
                "label": f"Q{k}",
                "year_label": f"Y{y_idx}",
                "phase": "OC" if k == const_qtrs else ("Post-OC" if k > const_qtrs else "Build"),
                "booked_pct": b_pct,
                "cum_booked_pct": cum_booked,
                "slab_progress_pct": slab_q_pct,
                "cum_slab_pct": cum_slab_pct,
                "escalation_mult": round(esc_mult, 4),
                "dev_booked_rev_cr": dev_booked_cr,
                "clp_collection_cr": coll_cr,
                "clp_collection_pct": coll_pct,
            }
        )

    if use_custom and isinstance(ann_in.get("inflow_pct"), list) and len(ann_in["inflow_pct"]) == horizon_years + 1:
        inflow_pct = [max(0.0, float(x or 0.0)) for x in ann_in["inflow_pct"]]
    else:
        inflow_pct = default_inflow_pct

    raw_stat_up = s4_in.get("statutory_upfront_pct")
    stat_up_val = float(raw_stat_up) if raw_stat_up is not None else 50.0
    raw_corp_up = s2_in.get("corpus_upfront_pct")
    corp_up_val = float(raw_corp_up) if raw_corp_up is not None else 50.0
    raw_up_rent = s2_in.get("upfront_rent_months")
    up_rent_val = int(raw_up_rent) if raw_up_rent is not None else int(mem2.get("upfront_rent_months", 12))
    raw_rent_dur = s2_in.get("rent_duration_months")
    rent_dur_val = int(raw_rent_dur) if raw_rent_dur is not None else max(12, const_qtrs * 3)

    default_outflow_pcts, row_explanations, default_outflow_logic = build_smart_outflow_schedule(
        scenario=scenario,
        acq=acq,
        horizon_years=horizon_years,
        const_years=const_years,
        stat_upfront_pct=stat_up_val,
        corpus_upfront_pct=corp_up_val,
        upfront_rent_months=up_rent_val,
        rent_duration_months=rent_dur_val,
        inflow_pct=inflow_pct,
        cost_totals_cr=cost_totals_cr,
    )

    outflow_pcts: dict[str, list[float]] = {}
    custom_out_in = ann_in.get("outflow_pcts") if (use_custom and isinstance(ann_in.get("outflow_pcts"), dict)) else {}
    for k, tot_cr in cost_totals_cr.items():
        if tot_cr <= 0:
            continue
        if isinstance(custom_out_in.get(k), list) and len(custom_out_in[k]) == horizon_years + 1:
            outflow_pcts[k] = [max(0.0, float(x or 0.0)) for x in custom_out_in[k]]
        else:
            outflow_pcts[k] = default_outflow_pcts[k]

    # Validate row sums == 100% when custom Step 3 percentages are active
    if use_custom:
        in_sum = sum(inflow_pct)
        if abs(in_sum - 100.0) > 0.5:
            errors.append(
                {"field": "annual_inflow_pct", "message": f"Revenue Inflow % sums to {in_sum:.1f}% (must equal 100%)."}
            )
        for k, vec in outflow_pcts.items():
            row_sum = sum(vec)
            if abs(row_sum - 100.0) > 0.5:
                errors.append(
                    {"field": f"outflow_{k}", "message": f"Outflow row '{k}' sums to {row_sum:.1f}% (must equal 100%)."}
                )

    ref_dep_cr = float(bm1.get("refundable_deposit_cr", 0.0)) if (scenario == "greenfield" and acq in ("jv_revenue_share", "jv_area_share")) else 0.0
    max_debt_cr = (float(cb4["total_const_cr"]) + float(cb4["total_statutory_cr"])) * (debt_ratio_pct / 100.0)

    ann_model = _run_annual_cashflow_model(
        horizon_years=horizon_years,
        oc_year=const_years,
        dev_escalated_rev_cr=dev_escalated_rev_cr,
        cost_totals_cr=cost_totals_cr,
        inflow_pct=inflow_pct,
        outflow_pcts=outflow_pcts,
        refundable_deposit_cr=ref_dep_cr,
        max_debt_cr=max_debt_cr,
        interest_rate_pa=interest_rate_pa,
        wacc_pa=wacc_pa,
        tax_rate_pct=tax_rate_pct,
    )

    project_irr = ann_model["project_irr_pct"]
    project_npv_cr = ann_model["project_npv_cr"]
    if project_irr is not None and project_irr < wacc_pa:
        warnings.append(
            f"Project IRR ({project_irr}%) is below WACC hurdle ({wacc_pa}%); project NPV is negative (₹{project_npv_cr} Cr)."
        )

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "section4_eval": s4_eval,
        "checkpoint": {
            "scenario": scenario,
            "location_id": cp1["location_id"],
            "micro_market": cp1["micro_market"],
            "acquisition_structure": acq,
            "horizon": {
                "construction_quarters": const_qtrs,
                "sellout_quarters": last_sales_q,
                "total_quarters": total_quarters,
                "horizon_years": horizon_years,
                "const_years": const_years,
            },
            "revenue_summary": {
                "base_res_price_sqft": base_res_price,
                "base_comm_price_sqft": base_comm_price,
                "price_escalation_pa_pct": price_esc_pa,
                "collection_mode": mode_norm,
                "collection_label": collection_label,
                "gross_escalated_gdv_cr": gross_escalated_gdv_cr,
                "dev_escalated_rev_cr": dev_escalated_rev_cr,
                "escalation_lift_cr": round(gross_escalated_gdv_cr - float(cp3["mix_summary"]["indicative_gdv_cr"]), 2),
            },
            "cost_and_margin": {
                "total_unlevered_cost_cr": ann_model["total_unlevered_cost_cr"],
                "total_mktg_escalated_cr": total_mktg_escalated_cr,
                "total_idc_cr": ann_model["total_idc_cr"],
                "total_tax_cr": ann_model["total_tax_cr"],
                "gross_profit_cr": ann_model["gross_profit_cr"],
                "gross_margin_pct": ann_model["gross_margin_pct"],
                "pbt_cr": ann_model["pbt_cr"],
                "net_profit_cr": ann_model["net_profit_cr"],
                "net_margin_pct": ann_model["net_margin_pct"],
            },
            "returns_and_funding": {
                "project_irr_pct": project_irr,
                "equity_irr_pct": ann_model["equity_irr_pct"],
                "project_npv_cr": project_npv_cr,
                "wacc_hurdle_pa_pct": wacc_pa,
                "peak_unlevered_funding_cr": ann_model["peak_unlevered_funding_cr"],
                "unlevered_peak_quarter": ann_model["unlevered_peak_quarter"],
                "peak_equity_funding_cr": ann_model["peak_equity_funding_cr"],
                "equity_peak_quarter": ann_model["equity_peak_quarter"],
                "peak_debt_cr": ann_model["peak_debt_cr"],
                "max_debt_facility_cr": round(max_debt_cr, 2),
                "payback_quarters": ann_model["payback_quarters"],
                "payback_years": ann_model["payback_years"],
            },
            "cashflow_table_state": {
                "use_custom": use_custom,
                "horizon_years": horizon_years,
                "const_years": const_years,
                "rev_total_cr": dev_escalated_rev_cr,
                "refundable_deposit_cr": ref_dep_cr,
                "inflow_pct": [round(float(x), 1) for x in inflow_pct],
                "outflow_pcts": outflow_pcts,
                "cost_totals_cr": cost_totals_cr,
                "outflow_by_key_y": ann_model["outflow_by_key_y"],
                "row_explanations": row_explanations,
                "default_outflow_logic": default_outflow_logic,
            },
            "booking_schedule": booking_schedule,
            "schedule": ann_model["schedule"],
        },
    }
