"""
Section 4 Deterministic Engine: Cost Structure & Statutory Outflows.

Maintains strict continuity from Sections 1, 2, and 3:
  - S1: Land acquisition / JV structure & refundable deposit
  - S2: Statutory FSI/TDR/Fungible premiums & Track 2 member rehab outflows
  - S3: Split Construction BUA (Rehab vs. Sale Res vs. Sale Comm) & Base GDV
"""

from __future__ import annotations

from typing import Any

from engine.market_data import CRORE, get_market_context
from engine.product_mix_engine import evaluate_section3


def _to_float(val: Any, fallback: float) -> float:
    if val is None or val == "":
        return fallback
    try:
        return float(val)
    except (TypeError, ValueError):
        return fallback


def get_section4_defaults(
    section1_payload: dict[str, Any],
    section2_payload: dict[str, Any] | None = None,
    section3_payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    s3_eval = evaluate_section3(
        {
            "section1": section1_payload,
            "section2": section2_payload or {},
            "section3": section3_payload or {},
        }
    )
    if not s3_eval.get("checkpoint"):
        raise ValueError("Complete valid Sections 1–3 inputs first.")

    loc_id = s3_eval["checkpoint"]["location_id"]
    ctx = get_market_context(loc_id)
    reg = ctx["regulatory"]
    cf = reg["cost_and_finance_defaults"]
    gf = reg["greenfield_defaults"]

    return {
        "defaults": {
            "jda_stamp_duty_pct": round(float(gf["jda_stamp_duty_pct"]) * 100.0, 1),
            "approval_fees_sqft_bua": float(cf["approval_other_fees_sqft_bua"]),
            "statutory_upfront_pct": 50.0,
            "rehab_hard_cost_sqft": float(cf["hard_cost_rehab_res_sqft_bua"]),
            "sale_res_hard_cost_sqft": float(cf["hard_cost_sale_res_sqft_bua"]),
            "sale_comm_hard_cost_sqft": float(cf["hard_cost_comm_sqft_bua"]),
            "soft_cost_pct": round(float(cf["soft_cost_pct_of_hard"]) * 100.0, 1),
            "contingency_pct": 5.0,
            "marketing_pct": round(float(cf["marketing_sales_pct_of_rev"]) * 100.0, 1),
        }
    }


def evaluate_section4(payload: dict[str, Any]) -> dict[str, Any]:
    s1_in = payload.get("section1") or {}
    s2_in = payload.get("section2") or {}
    s3_in = payload.get("section3") or {}
    s4_in = payload.get("section4") or {}

    s3_eval = evaluate_section3({"section1": s1_in, "section2": s2_in, "section3": s3_in})
    if not s3_eval.get("checkpoint"):
        return {
            "valid": False,
            "errors": [{"field": "section3", "message": "Complete valid Sections 1–3 inputs first."}],
            "warnings": [],
            "section3_eval": s3_eval,
            "checkpoint": None,
        }

    defs = get_section4_defaults(s1_in, s2_in, s3_in)["defaults"]
    cp3 = s3_eval["checkpoint"]
    s2_eval = s3_eval["section2_eval"]
    cp2 = s2_eval["checkpoint"]
    s1_eval = s2_eval["section1_eval"]
    cp1 = s1_eval["checkpoint"]

    scenario = cp1["scenario"]
    acq = cp1["branch_metrics"].get("acquisition_structure")
    area = cp3["area_statement"]
    ms = cp3["mix_summary"]
    bm1 = cp1["branch_metrics"]
    stat2 = cp2["statutory_outflows"]
    mem2 = cp2["member_outflows"]

    errors: list[dict[str, str]] = list(s3_eval.get("errors", []))
    warnings: list[str] = []

    jda_sd_pct = _to_float(s4_in.get("jda_stamp_duty_pct"), defs["jda_stamp_duty_pct"])
    approval_fees_sqft = _to_float(s4_in.get("approval_fees_sqft_bua"), defs["approval_fees_sqft_bua"])
    stat_upfront_pct = _to_float(s4_in.get("statutory_upfront_pct"), defs["statutory_upfront_pct"])
    rehab_hard_sqft = _to_float(s4_in.get("rehab_hard_cost_sqft"), defs["rehab_hard_cost_sqft"])
    sale_res_hard_sqft = _to_float(s4_in.get("sale_res_hard_cost_sqft"), defs["sale_res_hard_cost_sqft"])
    sale_comm_hard_sqft = _to_float(s4_in.get("sale_comm_hard_cost_sqft"), defs["sale_comm_hard_cost_sqft"])
    soft_cost_pct = _to_float(s4_in.get("soft_cost_pct"), defs["soft_cost_pct"])
    contingency_pct = _to_float(s4_in.get("contingency_pct"), defs["contingency_pct"])
    marketing_pct = _to_float(s4_in.get("marketing_pct"), defs["marketing_pct"])

    if approval_fees_sqft < 0 or rehab_hard_sqft < 0 or sale_res_hard_sqft < 0 or sale_comm_hard_sqft < 0:
        errors.append({"field": "hard_cost", "message": "Unit construction and approval costs cannot be negative."})
    if not (0 <= stat_upfront_pct <= 100):
        errors.append({"field": "statutory_upfront_pct", "message": "Statutory upfront % must be between 0% and 100%."})
    if not (0 <= soft_cost_pct <= 40) or not (0 <= contingency_pct <= 25) or not (0 <= marketing_pct <= 20):
        errors.append({"field": "pct_bounds", "message": "Soft cost, contingency, or marketing % is outside realistic bounds."})

    # 1. Land / JDA Acquisition Costs
    if scenario == "greenfield":
        if acq == "outright":
            land_pnl_cr = float(bm1["total_acquisition_cr"])
            jda_stamp_duty_cr = 0.0
            refundable_deposit_cr = 0.0
            q0_land_cash_cr = land_pnl_cr
        else:
            bench_land_cr = float(s1_eval["resolved_defaults"]["benchmark_land_cost_cr"])
            share_pct = float(bm1["landowner_share_pct"])
            jda_stamp_duty_cr = round(bench_land_cr * (jda_sd_pct / 100.0) * (share_pct / 100.0), 2)
            land_pnl_cr = jda_stamp_duty_cr
            refundable_deposit_cr = float(bm1["refundable_deposit_cr"])
            q0_land_cash_cr = round(jda_stamp_duty_cr + refundable_deposit_cr, 2)
    else:
        land_pnl_cr = 0.0
        jda_stamp_duty_cr = 0.0
        refundable_deposit_cr = 0.0
        q0_land_cash_cr = 0.0

    # 2. Statutory Approvals & FSI/TDR Premiums
    fsi_tdr_premium_cr = float(stat2["total_fsi_tdr_premium_cr"])
    municipal_approvals_cr = round((area["total_permissible_bua_sqft"] * approval_fees_sqft) / CRORE, 2)
    total_statutory_cr = round(fsi_tdr_premium_cr + municipal_approvals_cr, 2)
    q0_statutory_cr = round(total_statutory_cr * (stat_upfront_pct / 100.0), 2)

    # 3. Construction Hard, Soft & Contingency (Split Rehab vs Saleable)
    rehab_hard_cr = round((area["rehab_bua_sqft"] * rehab_hard_sqft) / CRORE, 2)
    sale_res_hard_cr = round((area["res_sale_bua_sqft"] * sale_res_hard_sqft) / CRORE, 2)
    sale_comm_hard_cr = round((area["comm_sale_bua_sqft"] * sale_comm_hard_sqft) / CRORE, 2)
    sale_hard_cr = round(sale_res_hard_cr + sale_comm_hard_cr, 2)

    soft_factor = soft_cost_pct / 100.0
    cont_factor = contingency_pct / 100.0

    rehab_soft_cr = round(rehab_hard_cr * soft_factor, 2)
    rehab_cont_cr = round(rehab_hard_cr * cont_factor, 2)
    rehab_total_const_cr = round(rehab_hard_cr + rehab_soft_cr + rehab_cont_cr, 2)

    sale_soft_cr = round(sale_hard_cr * soft_factor, 2)
    sale_cont_cr = round(sale_hard_cr * cont_factor, 2)
    sale_total_const_cr = round(sale_hard_cr + sale_soft_cr + sale_cont_cr, 2)

    total_hard_cr = round(rehab_hard_cr + sale_hard_cr, 2)
    total_soft_cr = round(rehab_soft_cr + sale_soft_cr, 2)
    total_cont_cr = round(rehab_cont_cr + sale_cont_cr, 2)
    total_const_cr = round(rehab_total_const_cr + sale_total_const_cr, 2)

    # 4. Member Rehab Outflows (Track 2)
    member_total_cr = float(mem2.get("total_member_outflows_cr", 0.0))
    q0_member_cr = float(mem2.get("q0_upfront_member_outflows_cr", 0.0))

    # 5. Marketing & Sales Overheads (Indicative on Base GDV)
    gross_base_gdv_cr = float(ms["indicative_gdv_cr"])
    est_marketing_cr = round(gross_base_gdv_cr * (marketing_pct / 100.0), 2)

    # Totals
    total_unlevered_cost_cr = round(
        land_pnl_cr + total_statutory_cr + member_total_cr + total_const_cr + est_marketing_cr,
        2,
    )
    q0_upfront_cash_cr = round(q0_land_cash_cr + q0_statutory_cr + q0_member_cr, 2)

    # Developer effective GDV (accounting for JV Revenue Share)
    dev_share_factor = (float(bm1["developer_share_pct"]) / 100.0) if (scenario == "greenfield" and acq == "jv_revenue_share") else 1.0
    dev_base_gdv_cr = round(gross_base_gdv_cr * dev_share_factor, 2)

    pre_finance_margin_cr = round(dev_base_gdv_cr - total_unlevered_cost_cr, 2)
    pre_finance_margin_pct = round((pre_finance_margin_cr / dev_base_gdv_cr) * 100.0, 1) if dev_base_gdv_cr > 0 else 0.0

    const_cost_per_total_bua = (
        round((total_const_cr * CRORE) / area["total_permissible_bua_sqft"], 0)
        if area["total_permissible_bua_sqft"] > 0
        else 0.0
    )
    all_in_cost_per_dev_carpet = (
        round((total_unlevered_cost_cr * CRORE) / area["net_dev_saleable_carpet_sqft"], 0)
        if area["net_dev_saleable_carpet_sqft"] > 0
        else 0.0
    )

    if pre_finance_margin_pct < 15.0:
        warnings.append(
            f"Pre-finance unlevered margin cushion is tight ({pre_finance_margin_pct}% before interest & price escalation); review cost assumptions or land/rehab terms."
        )
    if scenario == "redevelopment":
        rehab_drag_pct = round(((rehab_total_const_cr + member_total_cr) / max(total_unlevered_cost_cr, 0.01)) * 100.0, 1)
        if rehab_drag_pct > 55.0:
            warnings.append(
                f"Rehab construction + member payouts consume {rehab_drag_pct}% of total project cost; peak funding sensitivity will be elevated."
            )

    def _pct(v: float) -> float:
        return round((v / total_unlevered_cost_cr) * 100.0, 1) if total_unlevered_cost_cr > 0 else 0.0

    cost_breakdown = {
        "land_or_jda_cr": land_pnl_cr,
        "land_or_jda_pct": _pct(land_pnl_cr),
        "jda_stamp_duty_cr": jda_stamp_duty_cr,
        "refundable_deposit_cr": refundable_deposit_cr,
        "fsi_tdr_premium_cr": fsi_tdr_premium_cr,
        "municipal_approvals_cr": municipal_approvals_cr,
        "total_statutory_cr": total_statutory_cr,
        "total_statutory_pct": _pct(total_statutory_cr),
        "member_outflows_cr": member_total_cr,
        "member_outflows_pct": _pct(member_total_cr),
        "rehab_hard_cr": rehab_hard_cr,
        "rehab_soft_cr": rehab_soft_cr,
        "rehab_cont_cr": rehab_cont_cr,
        "rehab_total_const_cr": rehab_total_const_cr,
        "rehab_total_const_pct": _pct(rehab_total_const_cr),
        "sale_res_hard_cr": sale_res_hard_cr,
        "sale_comm_hard_cr": sale_comm_hard_cr,
        "sale_hard_cr": sale_hard_cr,
        "sale_soft_cr": sale_soft_cr,
        "sale_cont_cr": sale_cont_cr,
        "sale_total_const_cr": sale_total_const_cr,
        "sale_total_const_pct": _pct(sale_total_const_cr),
        "total_hard_cr": total_hard_cr,
        "total_soft_cr": total_soft_cr,
        "total_cont_cr": total_cont_cr,
        "total_const_cr": total_const_cr,
        "est_marketing_cr": est_marketing_cr,
        "est_marketing_pct": _pct(est_marketing_cr),
        "marketing_pct": round(marketing_pct, 2),
        "total_unlevered_cost_cr": total_unlevered_cost_cr,
    }

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "section3_eval": s3_eval,
        "checkpoint": {
            "scenario": scenario,
            "location_id": cp1["location_id"],
            "micro_market": cp1["micro_market"],
            "acquisition_structure": acq,
            "cost_breakdown": cost_breakdown,
            "q0_cash_breakdown": {
                "q0_land_or_deposit_cr": q0_land_cash_cr,
                "q0_statutory_cr": q0_statutory_cr,
                "q0_member_cr": q0_member_cr,
                "q0_upfront_cash_cr": q0_upfront_cash_cr,
            },
            "unit_economics": {
                "const_cost_per_total_bua_sqft": const_cost_per_total_bua,
                "all_in_cost_per_dev_carpet_sqft": all_in_cost_per_dev_carpet,
                "igr_blended_price_sqft": ms["blended_price_sqft"],
                "gross_base_gdv_cr": gross_base_gdv_cr,
                "dev_base_gdv_cr": dev_base_gdv_cr,
                "pre_finance_margin_cr": pre_finance_margin_cr,
                "pre_finance_margin_pct": pre_finance_margin_pct,
            },
        },
    }
