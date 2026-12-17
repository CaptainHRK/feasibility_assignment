"""
Section 6 Deterministic Engine: Executive Summary, 5x5 Sensitivity Matrix,
Track-Specific Stress Tests, and 1-Shot Quick-Analysis Pipeline.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from engine.ai_copilot import parse_site_brief
from engine.cashflow_engine import evaluate_section5, get_section5_defaults
from engine.cost_engine import get_section4_defaults
from engine.fsi_engine import get_section2_defaults
from engine.market_data import compute_regulatory_envelope, get_market_context, load_market_demand_curves
from engine.product_mix_engine import get_section3_defaults


def _resolve_full_inputs(payload: dict[str, Any]) -> dict[str, Any]:
    s1 = deepcopy(payload.get("section1") or {})
    s2 = deepcopy(payload.get("section2") or {})
    s3 = deepcopy(payload.get("section3") or {})
    s4 = deepcopy(payload.get("section4") or {})
    s5 = deepcopy(payload.get("section5") or {})

    if not s2:
        s2 = get_section2_defaults(s1)["defaults"]
    else:
        s2_defs = get_section2_defaults(s1)["defaults"]
        for k, v in s2_defs.items():
            s2.setdefault(k, v)

    if not s3 or not s3.get("unit_mix"):
        s3 = get_section3_defaults(s1, s2)["defaults"]
    else:
        s3_defs = get_section3_defaults(s1, s2)["defaults"]
        for k, v in s3_defs.items():
            s3.setdefault(k, v)

    s4_defs = get_section4_defaults(s1, s2, s3)["defaults"]
    for k, v in s4_defs.items():
        s4.setdefault(k, v)

    s5_defs = get_section5_defaults(s1, s2, s3, s4)["defaults"]
    for k, v in s5_defs.items():
        s5.setdefault(k, v)

    return {
        "section1": s1,
        "section2": s2,
        "section3": s3,
        "section4": s4,
        "section5": s5,
    }


def _extract_cell(ev5: dict[str, Any], p_delta: int, c_delta: int) -> dict[str, Any]:
    if not ev5.get("valid") or not ev5.get("checkpoint"):
        return {
            "price_delta_pct": p_delta,
            "cost_delta_pct": c_delta,
            "valid": False,
            "equity_irr_pct": None,
            "project_irr_pct": None,
            "net_margin_pct": 0.0,
            "project_npv_cr": 0.0,
            "peak_equity_funding_cr": 0.0,
        }
    cp = ev5["checkpoint"]
    rf = cp["returns_and_funding"]
    cm = cp["cost_and_margin"]
    return {
        "price_delta_pct": p_delta,
        "cost_delta_pct": c_delta,
        "is_base": p_delta == 0 and c_delta == 0,
        "valid": True,
        "equity_irr_pct": rf["equity_irr_pct"],
        "project_irr_pct": rf["project_irr_pct"],
        "net_margin_pct": cm["net_margin_pct"],
        "project_npv_cr": rf["project_npv_cr"],
        "peak_equity_funding_cr": rf["peak_equity_funding_cr"],
    }


def evaluate_section6(payload: dict[str, Any]) -> dict[str, Any]:
    resolved = _resolve_full_inputs(payload)
    base_ev5 = evaluate_section5(resolved)
    if not base_ev5.get("checkpoint"):
        return {
            "valid": False,
            "errors": base_ev5.get("errors", [{"field": "model", "message": "Invalid upstream inputs."}]),
            "warnings": base_ev5.get("warnings", []),
            "checkpoint": None,
        }

    s1 = resolved["section1"]
    s2 = resolved["section2"]
    s3 = resolved["section3"]
    s4 = resolved["section4"]
    s5 = resolved["section5"]

    cp5 = base_ev5["checkpoint"]
    cp4 = base_ev5["section4_eval"]["checkpoint"]
    cp3 = base_ev5["section4_eval"]["section3_eval"]["checkpoint"]
    cp2 = base_ev5["section4_eval"]["section3_eval"]["section2_eval"]["checkpoint"]
    cp1 = base_ev5["section4_eval"]["section3_eval"]["section2_eval"]["section1_eval"]["checkpoint"]

    scenario = cp1["scenario"]
    location_id = cp1["location_id"]
    market_ctx = get_market_context(location_id)

    # 1. 5x5 Selling Price (-10%..+10%) x Construction Cost (-10%..+10%) Sensitivity Matrix
    price_deltas = [-10, -5, 0, 5, 10]
    cost_deltas = [-10, -5, 0, 5, 10]

    base_res_p = float(s5["base_res_price_sqft"])
    base_comm_p = float(s5["base_comm_price_sqft"])
    base_rehab_c = float(s4["rehab_hard_cost_sqft"])
    base_sale_res_c = float(s4["sale_res_hard_cost_sqft"])
    base_sale_comm_c = float(s4["sale_comm_hard_cost_sqft"])

    matrix_rows: list[dict[str, Any]] = []
    for p_d in price_deltas:
        cells = []
        p_mult = 1.0 + p_d / 100.0
        for c_d in cost_deltas:
            if p_d == 0 and c_d == 0:
                cells.append(_extract_cell(base_ev5, 0, 0))
                continue
            c_mult = 1.0 + c_d / 100.0
            mod_payload = {
                "section1": s1,
                "section2": s2,
                "section3": s3,
                "section4": {
                    **s4,
                    "rehab_hard_cost_sqft": round(base_rehab_c * c_mult, 2),
                    "sale_res_hard_cost_sqft": round(base_sale_res_c * c_mult, 2),
                    "sale_comm_hard_cost_sqft": round(base_sale_comm_c * c_mult, 2),
                },
                "section5": {
                    **s5,
                    "base_res_price_sqft": round(base_res_p * p_mult, 2),
                    "base_comm_price_sqft": round(base_comm_p * p_mult, 2),
                },
            }
            ev_cell = evaluate_section5(mod_payload)
            cells.append(_extract_cell(ev_cell, p_d, c_d))
        matrix_rows.append({"price_delta_pct": p_d, "cells": cells})

    # 2. Track-Specific Stress Tests
    track_stress: dict[str, Any] = {}
    if scenario == "redevelopment":
        base_extra = float(s2["extra_area_pct"])
        extra_stress = []
        for d_extra in (-5.0, 0.0, 5.0, 10.0):
            test_extra = max(0.0, round(base_extra + d_extra, 1))
            ev_t = evaluate_section5(
                {
                    "section1": s1,
                    "section2": {**s2, "extra_area_pct": test_extra},
                    "section3": s3,
                    "section4": s4,
                    "section5": s5,
                }
            )
            t_cp5 = ev_t.get("checkpoint") or {}
            t_area = (
                ((ev_t.get("section4_eval") or {}).get("section3_eval") or {}).get("checkpoint") or {}
            ).get("area_statement", {})
            extra_stress.append(
                {
                    "extra_area_pct": test_extra,
                    "is_base": d_extra == 0.0,
                    "valid": bool(ev_t.get("valid")),
                    "net_dev_carpet_sqft": t_area.get("net_dev_saleable_carpet_sqft", 0.0),
                    "peak_equity_funding_cr": (t_cp5.get("returns_and_funding") or {}).get("peak_equity_funding_cr", 0.0),
                    "equity_irr_pct": (t_cp5.get("returns_and_funding") or {}).get("equity_irr_pct"),
                    "net_margin_pct": (t_cp5.get("cost_and_margin") or {}).get("net_margin_pct", 0.0),
                    "project_npv_cr": (t_cp5.get("returns_and_funding") or {}).get("project_npv_cr", 0.0),
                }
            )

        base_const_q = int(s5["construction_quarters"])
        base_rent_m = int(s2["rent_duration_months"])
        s5_unlocked = {k: v for k, v in s5.items() if k != "annual_cashflow"}
        delay_stress = []
        for delay_q in (0, 2, 4):
            ev_d = evaluate_section5(
                {
                    "section1": s1,
                    "section2": {**s2, "rent_duration_months": base_rent_m + delay_q * 3},
                    "section3": s3,
                    "section4": s4,
                    "section5": {**s5_unlocked, "construction_quarters": base_const_q + delay_q},
                }
            )
            d_cp5 = ev_d["checkpoint"]
            d_mem = d_cp5["returns_and_funding"]
            d_mem2 = (
                ev_d["section4_eval"]["section3_eval"]["section2_eval"]["checkpoint"]["member_outflows"]
            )
            delay_stress.append(
                {
                    "delay_quarters": delay_q,
                    "is_base": delay_q == 0,
                    "construction_quarters": base_const_q + delay_q,
                    "rent_duration_months": base_rent_m + delay_q * 3,
                    "member_outflows_cr": d_mem2.get("total_member_outflows_cr", 0.0),
                    "peak_equity_funding_cr": d_mem["peak_equity_funding_cr"],
                    "equity_irr_pct": d_mem["equity_irr_pct"],
                    "net_margin_pct": d_cp5["cost_and_margin"]["net_margin_pct"],
                    "project_npv_cr": d_mem["project_npv_cr"],
                }
            )

        track_stress = {
            "type": "redevelopment",
            "extra_area_stress": extra_stress,
            "delay_stress": delay_stress,
        }
    else:
        # Greenfield Acquisition Comparison: Outright vs JV Revenue Share vs JV Area Share
        cur_acq = cp1["branch_metrics"]["acquisition_structure"]
        gf_defs = market_ctx["regulatory"]["greenfield_defaults"]
        acq_options = [
            ("outright", "Outright Purchase", None),
            ("jv_revenue_share", "JV Revenue Share", round(float(gf_defs["jv_revenue_share_pct"]) * 100.0, 1)),
            ("jv_area_share", "JV Area Share", round(float(gf_defs["jv_area_share_pct"]) * 100.0, 1)),
        ]
        acq_comp = []
        gf_raw_land = s1.get("land_cost_cr")
        bench_land = float(
            base_ev5["section4_eval"]["section3_eval"]["section2_eval"]["section1_eval"]["resolved_defaults"][
                "benchmark_land_cost_cr"
            ]
        )
        ref_land_val = float(gf_raw_land) if (gf_raw_land is not None and str(gf_raw_land) != "") else bench_land
        dep_pct = float(gf_defs["jv_deposit_pct_of_land"])
        s5_unlocked = {k: v for k, v in s5.items() if k != "annual_cashflow"}
        for acq_key, acq_label, def_share in acq_options:
            if acq_key == cur_acq:
                ev_a = base_ev5
            else:
                mod_s1 = {
                    **s1,
                    "acquisition_structure": acq_key,
                    "land_cost_cr": ref_land_val if acq_key == "outright" else None,
                    "landowner_share_pct": def_share,
                    "refundable_deposit_cr": round(ref_land_val * dep_pct, 2) if acq_key != "outright" else None,
                }
                ev_a = evaluate_section5(
                    {
                        "section1": mod_s1,
                        "section2": s2,
                        "section3": s3,
                        "section4": s4,
                        "section5": s5_unlocked,
                    }
                )
            a_cp5 = ev_a["checkpoint"]
            acq_comp.append(
                {
                    "structure": acq_key,
                    "label": acq_label,
                    "is_current": acq_key == cur_acq,
                    "dev_rev_cr": a_cp5["revenue_summary"]["dev_escalated_rev_cr"],
                    "total_cost_cr": a_cp5["cost_and_margin"]["total_unlevered_cost_cr"],
                    "net_profit_cr": a_cp5["cost_and_margin"]["net_profit_cr"],
                    "net_margin_pct": a_cp5["cost_and_margin"]["net_margin_pct"],
                    "peak_equity_funding_cr": a_cp5["returns_and_funding"]["peak_equity_funding_cr"],
                    "project_irr_pct": a_cp5["returns_and_funding"]["project_irr_pct"],
                    "equity_irr_pct": a_cp5["returns_and_funding"]["equity_irr_pct"],
                    "project_npv_cr": a_cp5["returns_and_funding"]["project_npv_cr"],
                }
            )
        track_stress = {
            "type": "greenfield",
            "acquisition_comparison": acq_comp,
        }

    cb4 = cp4["cost_breakdown"]
    rev5 = cp5["revenue_summary"]
    cm5 = cp5["cost_and_margin"]
    jv_share_deducted_cr = round(rev5["gross_escalated_gdv_cr"] - rev5["dev_escalated_rev_cr"], 2)

    area_st = cp3["area_statement"]
    # Mandatory building parking depends on total residential & commercial carpet (incl. JV landowner & Rehab)
    total_res_for_parking = float(area_st.get("res_gross_carpet_sqft") or 0.0) + float(area_st.get("rehab_carpet_sqft") or 0.0)
    total_comm_for_parking = float(area_st.get("comm_gross_carpet_sqft") or 0.0)
    reg_envelope = compute_regulatory_envelope(
        location_id=location_id,
        plot_area_sqm=float(cp1["plot_area_sqm"]),
        road_width_m=float(cp1["road_width_m"]),
        total_permissible_bua_sqft=float(area_st["total_permissible_bua_sqft"]),
        total_res_carpet_sqft=total_res_for_parking,
        total_comm_carpet_sqft=total_comm_for_parking,
    )

    return {
        "valid": bool(base_ev5["valid"]),
        "errors": base_ev5.get("errors", []),
        "warnings": base_ev5.get("warnings", []),
        "resolved_inputs": resolved,
        "executive_summary": {
            "project_name": s1.get("project_name") or f"{cp1['micro_market']} {scenario.title()}",
            "scenario": scenario,
            "location_id": location_id,
            "micro_market": cp1["micro_market"],
            "regime": cp1["regime"],
            "acquisition_structure": cp1["branch_metrics"].get("acquisition_structure"),
            "area_statement": area_st,
            "regulatory_envelope": reg_envelope,
            "unit_mix": cp3["unit_mix"],
            "mix_summary": cp3["mix_summary"],
            "fsi_stack": cp2["fsi_stack"],
            "member_outflows": cp2["member_outflows"],
            "statutory_outflows": cp2["statutory_outflows"],
            "cost_detail": cb4,
            "q0_cash_breakdown": cp4["q0_cash_breakdown"],
            "unit_economics": cp4["unit_economics"],
            "revenue_and_cost": {
                "gross_escalated_gdv_cr": rev5["gross_escalated_gdv_cr"],
                "jv_rev_share_deduction_cr": jv_share_deducted_cr,
                "dev_escalated_rev_cr": rev5["dev_escalated_rev_cr"],
                "escalation_lift_cr": rev5["escalation_lift_cr"],
                "land_or_jda_cr": cb4["land_or_jda_cr"],
                "total_statutory_cr": cb4["total_statutory_cr"],
                "member_outflows_cr": cb4["member_outflows_cr"],
                "rehab_total_const_cr": cb4["rehab_total_const_cr"],
                "sale_total_const_cr": cb4["sale_total_const_cr"],
                "total_mktg_escalated_cr": cm5["total_mktg_escalated_cr"],
                "total_unlevered_cost_cr": cm5["total_unlevered_cost_cr"],
                "total_idc_cr": cm5["total_idc_cr"],
                "total_tax_cr": cm5["total_tax_cr"],
                "gross_profit_cr": cm5["gross_profit_cr"],
                "gross_margin_pct": cm5["gross_margin_pct"],
                "net_profit_cr": cm5["net_profit_cr"],
                "net_margin_pct": cm5["net_margin_pct"],
            },
            "returns_and_funding": cp5["returns_and_funding"],
            "horizon": cp5["horizon"],
            "cashflow_table_state": cp5["cashflow_table_state"],
            "booking_schedule": cp5.get("booking_schedule", []),
            "schedule": cp5["schedule"],
            "sensitivity_matrix": {
                "price_deltas": price_deltas,
                "cost_deltas": cost_deltas,
                "rows": matrix_rows,
            },
            "track_stress": track_stress,
            "market_benchmarks": {
                "igr_summary": market_ctx["igr_summary"],
                "rera_summary": market_ctx["rera_summary"],
            },
        },
    }


def run_quick_analysis(brief_text: str) -> dict[str, Any]:
    """
    Automated Quick-Analysis Mode:
    Parses natural language brief -> auto-fills missing S1/S2/S3/S4/S5 from IGR/RERA/Regulatory
    -> evaluates complete Section 6 feasibility dashboard in one call.
    """
    parsed = parse_site_brief(brief_text)
    scenario = parsed.get("scenario") or "greenfield"
    location_id = parsed.get("location_id") or "MUM_BANDRA_W"
    market_name = get_market_context(location_id)["micro_market"]

    s1: dict[str, Any] = {
        "scenario": scenario,
        "location_id": location_id,
        "project_name": parsed.get("project_name") or f"{market_name} Quick Analysis",
        "plot_area_sqm": parsed.get("plot_area_sqm") or 2500.0,
        "road_width_m": parsed.get("road_width_m") or 18.3,
        "zoning": parsed.get("zoning") or "Residential",
    }

    if scenario == "greenfield":
        s1["acquisition_structure"] = parsed.get("acquisition_structure") or "outright"
        if parsed.get("land_cost_cr") is not None:
            s1["land_cost_cr"] = parsed["land_cost_cr"]
        if parsed.get("landowner_share_pct") is not None:
            s1["landowner_share_pct"] = parsed["landowner_share_pct"]
    else:
        s1["existing_members_count"] = parsed.get("existing_members_count") or 28
        s1["existing_carpet_sqft"] = parsed.get("existing_carpet_sqft") or 20000.0
        s1["society_category"] = parsed.get("society_category") or "Standard CHSL"

    s6 = evaluate_section6({"section1": s1})
    return {
        "parsed_brief": parsed,
        "section6": s6,
    }


def optimize_mix_and_pricing(payload: dict[str, Any]) -> dict[str, Any]:
    """
    Deterministic Ticket-Size & Product Mix Optimizer grounded in synthetic
    market_demand_curves.json (IGR medians + RERA absorption + price elasticity).
    Evaluates candidate unit-mix presets across -10%..+10% pricing corridors
    using full cash-flow & IRR simulation. Never alters Track 2 rehab area.
    """
    resolved = _resolve_full_inputs(payload)
    resolved.get("section5", {}).pop("annual_cashflow", None)
    base_ev5 = evaluate_section5(resolved)
    if not base_ev5.get("checkpoint") or not base_ev5.get("valid"):
        raise ValueError("Complete valid site & area inputs before running optimization.")

    s1 = resolved["section1"]
    s2 = resolved["section2"]
    s3 = resolved["section3"]
    s4 = resolved["section4"]
    s5 = resolved["section5"]

    cp5 = base_ev5["checkpoint"]
    cp3 = base_ev5["section4_eval"]["section3_eval"]["checkpoint"]
    loc_id = cp5["location_id"]
    res_bua_pct = float(s3.get("residential_bua_pct", 100.0))
    comm_bua_pct = float(s3.get("commercial_bua_pct", 0.0))

    curves_bundle = load_market_demand_curves().get("demand_curves", {})
    loc_curves = (curves_bundle.get(loc_id) or {}).get("configurations") or {}

    base_mix = deepcopy(s3["unit_mix"])
    base_res_p = float(s5["base_res_price_sqft"])
    base_comm_p = float(s5["base_comm_price_sqft"])
    base_abs = float(s5["quarterly_absorption_pct"])
    base_launch = float(s5["launch_presales_pct"])

    if res_bua_pct > 0:
        if loc_id == "MUM_BANDRA_W":
            mix_strategies = [
                ("current", "Current Mix", None),
                ("velocity_2_3", "Liquid Core (45% 2BHK / 55% 3BHK)", {"1BHK": 0.0, "2BHK": 45.0, "3BHK": 55.0, "4BHK": 0.0}),
                ("balanced_lux", "Balanced (30% 2BHK / 50% 3BHK / 20% 4BHK)", {"1BHK": 0.0, "2BHK": 30.0, "3BHK": 50.0, "4BHK": 20.0}),
                ("luxury_focus", "Luxury Tilt (15% 2BHK / 50% 3BHK / 35% 4BHK)", {"1BHK": 0.0, "2BHK": 15.0, "3BHK": 50.0, "4BHK": 35.0}),
            ]
        else:
            mix_strategies = [
                ("current", "Current Mix", None),
                ("mass_velocity", "Fast-Turnover (35% 1BHK / 50% 2BHK / 15% 3BHK)", {"1BHK": 35.0, "2BHK": 50.0, "3BHK": 15.0, "4BHK": 0.0}),
                ("balanced_core", "Balanced Core (15% 1BHK / 55% 2BHK / 30% 3BHK)", {"1BHK": 15.0, "2BHK": 55.0, "3BHK": 30.0, "4BHK": 0.0}),
                ("upgrade_2_3", "Premium 2-3BHK (60% 2BHK / 40% 3BHK)", {"1BHK": 0.0, "2BHK": 60.0, "3BHK": 40.0, "4BHK": 0.0}),
            ]
    else:
        mix_strategies = [("current", "Commercial / Retail", None)]

    price_deltas = [-10, -5, 0, 5, 10]
    candidates: list[dict[str, Any]] = []

    def _build_mix(weights: dict[str, float] | None) -> list[dict[str, Any]]:
        if weights is None:
            return deepcopy(base_mix)
        out = deepcopy(base_mix)
        for row in out:
            if row["asset_class"] == "Residential":
                w = float(weights.get(row["config"], 0.0))
                row["active"] = w > 0.0
                row["share_pct"] = w
        return out

    def _row_ref_rate(row: dict[str, Any]) -> float:
        cfg_c = loc_curves.get(row["config"]) or {}
        if row.get("igr_rate_source") == "user_override" and row.get("igr_rate_sqft") is not None:
            return float(row["igr_rate_sqft"])
        return float(cfg_c.get("igr_median_rate_sqft") or row.get("igr_rate_sqft") or base_res_p)

    def _mix_demand_profile(mix_rows: list[dict[str, Any]]) -> tuple[float, float, float]:
        tot_w = 0.0
        w_rate = 0.0
        w_abs = 0.0
        w_elas = 0.0
        for row in mix_rows:
            if not row.get("active") or float(row.get("share_pct", 0.0)) <= 0:
                continue
            is_res = row["asset_class"] == "Residential"
            asset_wt = (res_bua_pct / 100.0) if is_res else (comm_bua_pct / 100.0)
            wt = asset_wt * (float(row["share_pct"]) / 100.0)
            cfg_c = loc_curves.get(row["config"]) or {}
            cfg_rate = _row_ref_rate(row)
            cfg_abs = float(cfg_c.get("base_qtr_absorption_pct") or base_abs)
            cfg_elas = float(cfg_c.get("price_elasticity") or -1.6)
            tot_w += wt
            w_rate += wt * cfg_rate
            w_abs += wt * cfg_abs
            w_elas += wt * cfg_elas
        if tot_w <= 0:
            return base_res_p, base_abs, -1.6
        return w_rate / tot_w, w_abs / tot_w, w_elas / tot_w

    cur_ref_rate, cur_ref_abs, _ = _mix_demand_profile(base_mix)
    user_price_factor = (base_res_p / cur_ref_rate) if (res_bua_pct > 0 and cur_ref_rate > 0) else 1.0
    user_abs_factor = (base_abs / cur_ref_abs) if cur_ref_abs > 0 else 1.0

    for strat_id, strat_label, weights in mix_strategies:
        cand_mix = _build_mix(weights)
        _, mix_abs, mix_elas = _mix_demand_profile(cand_mix)

        res_wt_sum = sum(
            float(r["share_pct"]) for r in cand_mix if r.get("active") and r["asset_class"] == "Residential"
        )
        if res_wt_sum > 0:
            cand_res_base = sum(
                (float(r["share_pct"]) / res_wt_sum) * _row_ref_rate(r)
                for r in cand_mix
                if r.get("active") and r["asset_class"] == "Residential"
            ) * user_price_factor
        else:
            cand_res_base = base_res_p

        for p_delta in price_deltas:
            p_mult = 1.0 + (p_delta / 100.0)
            # Asymmetric over-pricing demand resistance + launch pre-sales velocity penalty
            eff_elas = mix_elas * (1.40 if p_delta > 0 else 0.85)
            adj_abs = round(min(40.0, max(1.5, mix_abs * user_abs_factor * (p_mult ** eff_elas))), 2)
            adj_launch = round(min(40.0, max(2.0, base_launch * (p_mult ** (eff_elas * 0.85)))), 1)
            cand_res_price = round(cand_res_base * p_mult, 0)
            cand_comm_price = round(base_comm_p * p_mult, 0)

            priced_cand_mix = deepcopy(cand_mix)
            for row in priced_cand_mix:
                if row["asset_class"] == "Residential":
                    row["igr_rate_sqft"] = round(_row_ref_rate(row) * user_price_factor * p_mult, 0)
                else:
                    row["igr_rate_sqft"] = cand_comm_price
                if p_delta != 0:
                    row["igr_rate_source"] = "user_override"

            ev = evaluate_section5(
                {
                    "section1": s1,
                    "section2": s2,
                    "section3": {**s3, "unit_mix": priced_cand_mix},
                    "section4": s4,
                    "section5": {
                        **s5,
                        "base_res_price_sqft": cand_res_price,
                        "base_comm_price_sqft": cand_comm_price,
                        "launch_presales_pct": adj_launch,
                        "quarterly_absorption_pct": adj_abs,
                    },
                }
            )
            if not ev.get("valid") or not ev.get("checkpoint"):
                continue
            ecp5 = ev["checkpoint"]
            erf = ecp5["returns_and_funding"]
            ecm = ecp5["cost_and_margin"]
            ehor = ecp5["horizon"]
            ecp3 = ev["section4_eval"]["section3_eval"]["checkpoint"]

            candidates.append(
                {
                    "strategy_id": strat_id,
                    "strategy_label": strat_label,
                    "price_delta_pct": p_delta,
                    "is_current_base": strat_id == "current" and p_delta == 0,
                    "base_res_price_sqft": cand_res_price,
                    "base_comm_price_sqft": cand_comm_price,
                    "launch_presales_pct": adj_launch,
                    "quarterly_absorption_pct": adj_abs,
                    "sellout_quarters": ehor["sellout_quarters"],
                    "total_units": ecp3["mix_summary"]["total_units"],
                    "avg_ticket_cr": ecp3["mix_summary"]["avg_ticket_cr"],
                    "dev_escalated_rev_cr": ecp5["revenue_summary"]["dev_escalated_rev_cr"],
                    "net_margin_pct": ecm["net_margin_pct"],
                    "project_irr_pct": erf["project_irr_pct"],
                    "equity_irr_pct": erf["equity_irr_pct"],
                    "project_npv_cr": erf["project_npv_cr"],
                    "peak_equity_funding_cr": erf["peak_equity_funding_cr"],
                    "payback_years": erf["payback_years"],
                    "apply_overrides": {
                        "section3": {"unit_mix": priced_cand_mix},
                        "section5": {
                            "base_res_price_sqft": cand_res_price,
                            "base_comm_price_sqft": cand_comm_price,
                            "launch_presales_pct": adj_launch,
                            "quarterly_absorption_pct": adj_abs,
                        },
                    },
                }
            )

    if not candidates:
        raise ValueError("No feasible mix/pricing combinations produced a valid model.")

    # Pick 3 distinct actionable trade-offs: Max Equity IRR, High NPV Trade-Off, Lowest Peak Equity
    wacc = float(s5.get("wacc_hurdle_pa_pct", 14.5))
    valid_irr = [c for c in candidates if c["equity_irr_pct"] is not None]
    best_irr = max(valid_irr or candidates, key=lambda c: (c["equity_irr_pct"] or -999.0, c["project_npv_cr"]))
    seen = {(best_irr["strategy_id"], best_irr["price_delta_pct"])}

    npv_pool = [c for c in candidates if (c["strategy_id"], c["price_delta_pct"]) not in seen] or candidates
    best_npv = max(npv_pool, key=lambda c: (c["project_npv_cr"], c["equity_irr_pct"] or -999.0))
    seen.add((best_npv["strategy_id"], best_npv["price_delta_pct"]))

    viable_peak_pool = [
        c
        for c in candidates
        if c["project_npv_cr"] > 0
        and (c["equity_irr_pct"] or 0.0) >= wacc
        and (c["strategy_id"], c["price_delta_pct"]) not in seen
    ]
    if not viable_peak_pool:
        viable_peak_pool = [c for c in candidates if (c["strategy_id"], c["price_delta_pct"]) not in seen] or candidates
    best_peak = min(viable_peak_pool, key=lambda c: (c["peak_equity_funding_cr"], -(c["equity_irr_pct"] or 0.0)))

    npv_badge = "Max Project NPV" if best_npv["project_npv_cr"] >= best_irr["project_npv_cr"] else "Balanced Value (NPV)"
    recommendations = [
        {"badge": "Max Equity IRR", "goal": "Best Capital Velocity & IRR", **best_irr},
        {"badge": npv_badge, "goal": "Strong Total Value Creation (₹ Cr)", **best_npv},
        {"badge": "Lowest Peak Equity", "goal": "Minimum Upfront Capital Risk", **best_peak},
    ]

    base_rf = cp5["returns_and_funding"]
    base_cm = cp5["cost_and_margin"]
    return {
        "location_id": loc_id,
        "micro_market": cp5["micro_market"],
        "candidates_tested": len(candidates),
        "baseline": {
            "equity_irr_pct": base_rf["equity_irr_pct"],
            "project_irr_pct": base_rf["project_irr_pct"],
            "project_npv_cr": base_rf["project_npv_cr"],
            "peak_equity_funding_cr": base_rf["peak_equity_funding_cr"],
            "net_margin_pct": base_cm["net_margin_pct"],
            "sellout_quarters": cp5["horizon"]["sellout_quarters"],
            "base_res_price_sqft": base_res_p,
            "launch_presales_pct": base_launch,
            "quarterly_absorption_pct": base_abs,
            "avg_ticket_cr": cp3["mix_summary"]["avg_ticket_cr"],
        },
        "recommendations": recommendations,
        "demand_curves": loc_curves,
    }
