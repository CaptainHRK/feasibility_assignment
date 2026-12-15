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
from engine.market_data import get_market_context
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
        delay_stress = []
        for delay_q in (0, 2, 4):
            ev_d = evaluate_section5(
                {
                    "section1": s1,
                    "section2": {**s2, "rent_duration_months": base_rent_m + delay_q * 3},
                    "section3": s3,
                    "section4": s4,
                    "section5": {**s5, "construction_quarters": base_const_q + delay_q},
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
        for acq_key, acq_label, def_share in acq_options:
            if acq_key == cur_acq:
                ev_a = base_ev5
            else:
                mod_s1 = {
                    **s1,
                    "acquisition_structure": acq_key,
                    "land_cost_cr": None if acq_key == "outright" else s1.get("land_cost_cr"),
                    "landowner_share_pct": def_share,
                    "refundable_deposit_cr": None,
                }
                ev_a = evaluate_section5(
                    {
                        "section1": mod_s1,
                        "section2": s2,
                        "section3": s3,
                        "section4": s4,
                        "section5": s5,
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
            "area_statement": cp3["area_statement"],
            "unit_mix": cp3["unit_mix"],
            "mix_summary": cp3["mix_summary"],
            "fsi_stack": cp2["fsi_stack"],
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
