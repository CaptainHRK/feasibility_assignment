"""
Section 5 Deterministic Engine: Revenue Phasing, Sales Velocity,
Construction S-Curve, Debt/IDC Financing, and Return Metrics (IRR/NPV/Peak/Payback).

Maintains strict continuity from Sections 1, 2, 3, and 4.
"""

from __future__ import annotations

import math
from typing import Any

from engine.cost_engine import evaluate_section4
from engine.market_data import CRORE, get_market_context


def _to_float(val: Any, fallback: float) -> float:
    if val is None or val == "":
        return fallback
    try:
        return float(val)
    except (TypeError, ValueError):
        return fallback


def _bell_weights(n: int, front_load: float = 0.0) -> list[float]:
    """Generates smooth normalized S-curve weights over n quarters."""
    if n <= 0:
        return []
    if n == 1:
        return [1.0]
    raw = []
    for i in range(n):
        x = (i + 0.5) / n  # 0..1
        # Sin^1.2 bell curve, optional front-load shift
        w = math.sin(math.pi * x) ** 1.15 + 0.22
        if front_load > 0:
            w *= 1.0 + front_load * (1.0 - x)
        raw.append(w)
    tot = sum(raw)
    return [w / tot for w in raw]


def _npv(cashflows: list[float], annual_rate_pct: float) -> float:
    r_annual = annual_rate_pct / 100.0
    if r_annual <= -1.0:
        return 0.0
    r_q = (1.0 + r_annual) ** 0.25 - 1.0
    return sum(cf / ((1.0 + r_q) ** t) for t, cf in enumerate(cashflows))


def _irr_annual_pct(cashflows: list[float]) -> float | None:
    """Computes annualized IRR (%) from quarterly cash flows via bisection."""
    has_pos = any(cf > 1e-6 for cf in cashflows)
    has_neg = any(cf < -1e-6 for cf in cashflows)
    if not (has_pos and has_neg):
        return None

    def f(rq: float) -> float:
        return sum(cf / ((1.0 + rq) ** t) for t, cf in enumerate(cashflows))

    low, high = -0.85, 3.0
    f_low, f_high = f(low), f(high)
    if f_low * f_high > 0:
        # Try scanning for sign change
        grid = [low + i * 0.02 for i in range(180)]
        found = False
        for a, b in zip(grid, grid[1:]):
            if f(a) * f(b) <= 0:
                low, high = a, b
                found = True
                break
        if not found:
            return None

    for _ in range(80):
        mid = 0.5 * (low + high)
        f_mid = f(mid)
        if abs(f_mid) < 1e-8 or (high - low) < 1e-8:
            rq = mid
            break
        if f(low) * f_mid <= 0:
            high = mid
        else:
            low = mid
    else:
        rq = 0.5 * (low + high)

    if rq <= -0.99:
        return None
    annual = ((1.0 + rq) ** 4) - 1.0
    return round(annual * 100.0, 2)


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
            "collection_mode": "milestone",  # "milestone" | "uniform"
            "debt_ratio_pct": round(float(cf["debt_to_cost_ratio"]) * 100.0, 1),
            "interest_rate_pa_pct": round(float(cf["interest_rate_pa"]) * 100.0, 2),
            "wacc_hurdle_pa_pct": round(float(cf["discount_rate_wacc_pa"]) * 100.0, 2),
            "tax_rate_pct": 25.17,
        }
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
    q0_4 = cp4["q0_cash_breakdown"]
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

    # 1. Sales Phasing Schedule (Q1 .. last_sales_q)
    # Use reconciled developer carpet from Section 3 (or net dev carpet)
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

    # 2. Escalated Bookings & RERA Milestone Collections
    booked_gross_rev_cr = [0.0] * (total_quarters + 1)
    gross_collections_cr = [0.0] * (total_quarters + 1)
    const_s_weights = _bell_weights(const_qtrs, front_load=0.0)
    cum_s = [0.0] * (const_qtrs + 1)
    for t in range(1, const_qtrs + 1):
        cum_s[t] = cum_s[t - 1] + const_s_weights[t - 1]

    for k, pct_sold in booked_pct_by_q.items():
        years_elapsed = (k - 1) / 4.0
        esc_mult = (1.0 + price_esc_pa / 100.0) ** years_elapsed
        rev_k = (
            (res_carpet * (pct_sold / 100.0) * base_res_price * esc_mult)
            + (comm_carpet * (pct_sold / 100.0) * base_comm_price * esc_mult)
        ) / CRORE
        booked_gross_rev_cr[k] = rev_k

        if collection_mode == "uniform":
            gross_collections_cr[k] += rev_k
        else:
            # 10% at booking + 85% linked to S-curve progress + 5% on OC
            if k <= const_qtrs:
                catchup = cum_s[k]
                gross_collections_cr[k] += rev_k * (0.10 + 0.85 * catchup)
                for t in range(k + 1, const_qtrs + 1):
                    gross_collections_cr[t] += rev_k * (0.85 * const_s_weights[t - 1])
                gross_collections_cr[const_qtrs] += rev_k * 0.05
            else:
                # Post-OC booking: 100% collected on booking/possession
                gross_collections_cr[k] += rev_k

    # JV Revenue Share deduction
    dev_share_factor = (
        float(bm1["developer_share_pct"]) / 100.0
        if (scenario == "greenfield" and acq == "jv_revenue_share")
        else 1.0
    )
    dev_collections_cr = [g * dev_share_factor for g in gross_collections_cr]
    gross_escalated_gdv_cr = round(sum(booked_gross_rev_cr), 2)
    dev_escalated_rev_cr = round(sum(dev_collections_cr), 2)

    # 3. Cost Outflows Phasing (Q0 .. total_quarters)
    land_outflow_cr = [0.0] * (total_quarters + 1)
    stat_outflow_cr = [0.0] * (total_quarters + 1)
    member_outflow_cr = [0.0] * (total_quarters + 1)
    rehab_const_outflow_cr = [0.0] * (total_quarters + 1)
    sale_const_outflow_cr = [0.0] * (total_quarters + 1)
    mktg_outflow_cr = [0.0] * (total_quarters + 1)
    deposit_refund_cr = [0.0] * (total_quarters + 1)

    # Q0 outflows
    land_outflow_cr[0] = float(q0_4["q0_land_or_deposit_cr"])
    stat_outflow_cr[0] = float(q0_4["q0_statutory_cr"])
    member_outflow_cr[0] = float(q0_4["q0_member_cr"])

    # Remaining statutory approvals staggered over Q1..min(4, const_qtrs)
    rem_stat = max(0.0, float(cb4["total_statutory_cr"]) - stat_outflow_cr[0])
    stat_span = min(4, const_qtrs)
    for t in range(1, stat_span + 1):
        stat_outflow_cr[t] = rem_stat / stat_span

    # Rehab construction (front-loaded within first 75% of construction quarters)
    rehab_total = float(cb4["rehab_total_const_cr"])
    if rehab_total > 0:
        rehab_span = max(3, int(round(const_qtrs * 0.75)))
        rw = _bell_weights(rehab_span, front_load=0.25)
        for idx, w in enumerate(rw, start=1):
            rehab_const_outflow_cr[idx] = rehab_total * w

    # Saleable construction across Q1..const_qtrs
    sale_total = float(cb4["sale_total_const_cr"])
    for t in range(1, const_qtrs + 1):
        sale_const_outflow_cr[t] = sale_total * const_s_weights[t - 1]

    # Track 2 Ongoing Transit Rent + Corpus OC tranche
    if scenario == "redevelopment":
        rent_ongoing = float(mem2.get("rent_ongoing_cr", 0.0))
        upfront_months = int(s2_in.get("upfront_rent_months") or 12)
        adv_qtrs = min(const_qtrs, int(upfront_months // 3))
        rent_qtrs = max(1, const_qtrs - adv_qtrs)
        for t in range(adv_qtrs + 1, const_qtrs + 1):
            member_outflow_cr[t] += rent_ongoing / rent_qtrs
        member_outflow_cr[const_qtrs] += float(mem2.get("corpus_oc_cr", 0.0))

    # JV Refundable Deposit refund at OC (const_qtrs)
    if scenario == "greenfield" and acq in ("jv_revenue_share", "jv_area_share"):
        deposit_refund_cr[const_qtrs] = float(bm1.get("refundable_deposit_cr", 0.0))

    # Marketing overhead dynamically applied to escalated bookings
    mktg_pct = float(s4_in.get("marketing_pct") or 3.5) / 100.0
    for t in range(1, total_quarters + 1):
        mktg_outflow_cr[t] = booked_gross_rev_cr[t] * mktg_pct

    # 4. Unlevered Operating Cash Flows (Pre-Tax & Pre-Debt)
    op_cf_pre_tax = []
    total_outflows_by_q = []
    for t in range(total_quarters + 1):
        out_t = (
            land_outflow_cr[t]
            + stat_outflow_cr[t]
            + member_outflow_cr[t]
            + rehab_const_outflow_cr[t]
            + sale_const_outflow_cr[t]
            + mktg_outflow_cr[t]
        )
        in_t = dev_collections_cr[t] + deposit_refund_cr[t]
        total_outflows_by_q.append(out_t)
        op_cf_pre_tax.append(in_t - out_t)

    # 5. Debt Financing, IDC & Cash Sweep Waterfall
    max_debt_cr = (float(cb4["total_const_cr"]) + float(cb4["total_statutory_cr"])) * (debt_ratio_pct / 100.0)
    q_int_rate = (interest_rate_pa / 100.0) / 4.0

    debt_drawn_q = [0.0] * (total_quarters + 1)
    debt_repaid_q = [0.0] * (total_quarters + 1)
    interest_q = [0.0] * (total_quarters + 1)
    debt_balance_q = [0.0] * (total_quarters + 1)
    levered_pbt_cf = [0.0] * (total_quarters + 1)

    debt_bal = 0.0
    # Q0 funded by sponsor equity
    levered_pbt_cf[0] = op_cf_pre_tax[0]

    for t in range(1, total_quarters + 1):
        opening = debt_bal
        interest = opening * q_int_rate
        interest_q[t] = interest
        net_before_debt = op_cf_pre_tax[t] - interest

        if net_before_debt < 0:
            draw = min(-net_before_debt, max(0.0, max_debt_cr - debt_bal))
            debt_bal += draw
            debt_drawn_q[t] = draw
            levered_pbt_cf[t] = net_before_debt + draw
        else:
            repay = min(net_before_debt, debt_bal)
            debt_bal -= repay
            debt_repaid_q[t] = repay
            levered_pbt_cf[t] = net_before_debt - repay

        debt_balance_q[t] = debt_bal

    total_idc_cr = round(sum(interest_q), 2)
    peak_debt_cr = round(max(debt_balance_q), 2)

    # 6. Corporate Tax & Post-Tax Cash Flows (cumulative PBT recognition)
    total_mktg_escalated_cr = round(sum(mktg_outflow_cr), 2)
    total_unlevered_cost_cr = round(
        float(cb4["land_or_jda_cr"])
        + float(cb4["total_statutory_cr"])
        + float(cb4["member_outflows_cr"])
        + float(cb4["total_const_cr"])
        + total_mktg_escalated_cr,
        2,
    )

    gross_profit_cr = round(dev_escalated_rev_cr - total_unlevered_cost_cr, 2)
    gross_margin_pct = round((gross_profit_cr / dev_escalated_rev_cr) * 100.0, 2) if dev_escalated_rev_cr > 0 else 0.0
    pbt_cr = round(gross_profit_cr - total_idc_cr, 2)

    # Pro-rata tax across positive operating cash flow quarters once cumulative profit turns positive
    tax_factor = tax_rate_pct / 100.0
    unlev_tax_q = [0.0] * (total_quarters + 1)
    lev_tax_q = [0.0] * (total_quarters + 1)

    total_unlev_tax = max(0.0, gross_profit_cr) * tax_factor
    total_lev_tax = max(0.0, pbt_cr) * tax_factor

    pos_unlev_sum = sum(max(0.0, c) for c in op_cf_pre_tax)
    pos_lev_sum = sum(max(0.0, c) for c in levered_pbt_cf)

    for t in range(total_quarters + 1):
        if pos_unlev_sum > 0 and op_cf_pre_tax[t] > 0:
            unlev_tax_q[t] = total_unlev_tax * (op_cf_pre_tax[t] / pos_unlev_sum)
        if pos_lev_sum > 0 and levered_pbt_cf[t] > 0:
            lev_tax_q[t] = total_lev_tax * (levered_pbt_cf[t] / pos_lev_sum)

    unlevered_cf = [op_cf_pre_tax[t] - unlev_tax_q[t] for t in range(total_quarters + 1)]
    equity_cf = [levered_pbt_cf[t] - lev_tax_q[t] for t in range(total_quarters + 1)]

    net_profit_cr = round(pbt_cr - total_lev_tax, 2)
    net_margin_pct = round((net_profit_cr / dev_escalated_rev_cr) * 100.0, 2) if dev_escalated_rev_cr > 0 else 0.0

    # 7. Cumulative Curves, Peak Funding, Payback, IRR, NPV
    cum_unlev = []
    cum_eq = []
    run_u = 0.0
    run_e = 0.0
    for t in range(total_quarters + 1):
        run_u += unlevered_cf[t]
        run_e += equity_cf[t]
        cum_unlev.append(run_u)
        cum_eq.append(run_e)

    min_u = min(cum_unlev)
    min_e = min(cum_eq)
    unlev_peak_q = cum_unlev.index(min_u)
    eq_peak_q = cum_eq.index(min_e)

    peak_unlevered_funding_cr = round(abs(min(0.0, min_u)), 2)
    peak_equity_funding_cr = round(abs(min(0.0, min_e)), 2)

    # Interpolated Payback Period on Equity Cash Flow (after trough)
    payback_quarters: float | None = None
    for t in range(max(1, eq_peak_q), total_quarters + 1):
        if cum_eq[t] >= 0 and cum_eq[t - 1] < 0:
            denom = cum_eq[t] - cum_eq[t - 1]
            frac = (-cum_eq[t - 1]) / denom if denom > 1e-9 else 0.0
            payback_quarters = round((t - 1) + frac, 1)
            break
        elif cum_eq[0] >= 0 and t == 1 and cum_eq[1] >= 0:
            payback_quarters = 0.0
            break

    project_irr = _irr_annual_pct(unlevered_cf)
    equity_irr = _irr_annual_pct(equity_cf)
    project_npv_cr = round(_npv(unlevered_cf, wacc_pa), 2)

    if project_irr is not None and project_irr < wacc_pa:
        warnings.append(
            f"Project IRR ({project_irr}%) is below WACC hurdle ({wacc_pa}%); project NPV is negative (₹{project_npv_cr} Cr)."
        )

    schedule = []
    cum_booked_pct = 0.0
    for t in range(total_quarters + 1):
        cum_booked_pct += booked_pct_by_q.get(t, 0.0)
        schedule.append(
            {
                "quarter_idx": t,
                "label": f"Q{t}",
                "booked_pct": round(booked_pct_by_q.get(t, 0.0), 1),
                "cum_booked_pct": round(min(100.0, cum_booked_pct), 1),
                "gross_bookings_cr": round(booked_gross_rev_cr[t], 2),
                "dev_collections_cr": round(dev_collections_cr[t], 2),
                "total_outflows_cr": round(total_outflows_by_q[t], 2),
                "unlevered_cf_cr": round(unlevered_cf[t], 2),
                "debt_drawn_cr": round(debt_drawn_q[t], 2),
                "interest_cr": round(interest_q[t], 2),
                "debt_repaid_cr": round(debt_repaid_q[t], 2),
                "debt_balance_cr": round(debt_balance_q[t], 2),
                "tax_cr": round(lev_tax_q[t], 2),
                "equity_cf_cr": round(equity_cf[t], 2),
                "cum_unlevered_cr": round(cum_unlev[t], 2),
                "cum_equity_cr": round(cum_eq[t], 2),
            }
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
            },
            "revenue_summary": {
                "base_res_price_sqft": base_res_price,
                "base_comm_price_sqft": base_comm_price,
                "price_escalation_pa_pct": price_esc_pa,
                "gross_escalated_gdv_cr": gross_escalated_gdv_cr,
                "dev_escalated_rev_cr": dev_escalated_rev_cr,
                "escalation_lift_cr": round(gross_escalated_gdv_cr - float(cp3["mix_summary"]["indicative_gdv_cr"]), 2),
            },
            "cost_and_margin": {
                "total_unlevered_cost_cr": total_unlevered_cost_cr,
                "total_mktg_escalated_cr": total_mktg_escalated_cr,
                "total_idc_cr": total_idc_cr,
                "total_tax_cr": round(total_lev_tax, 2),
                "gross_profit_cr": gross_profit_cr,
                "gross_margin_pct": gross_margin_pct,
                "pbt_cr": pbt_cr,
                "net_profit_cr": net_profit_cr,
                "net_margin_pct": net_margin_pct,
            },
            "returns_and_funding": {
                "project_irr_pct": project_irr,
                "equity_irr_pct": equity_irr,
                "project_npv_cr": project_npv_cr,
                "wacc_hurdle_pa_pct": wacc_pa,
                "peak_unlevered_funding_cr": peak_unlevered_funding_cr,
                "unlevered_peak_quarter": f"Q{unlev_peak_q}",
                "peak_equity_funding_cr": peak_equity_funding_cr,
                "equity_peak_quarter": f"Q{eq_peak_q}",
                "peak_debt_cr": peak_debt_cr,
                "max_debt_facility_cr": round(max_debt_cr, 2),
                "payback_quarters": payback_quarters,
                "payback_years": round(payback_quarters / 4.0, 2) if payback_quarters is not None else None,
            },
            "schedule": schedule,
        },
    }
