"""
Section 2 Deterministic Engine: Regulatory FSI Build-Up, Statutory Premiums,
and Redevelopment Member Entitlements.

Connects Section 1 baseline + IGR Ready Reckoner rates + RERA duration norms
into an exact Area Waterfall and Pre-Construction / Entitlement Outflow sheet.
"""

from __future__ import annotations

from typing import Any

from engine.market_data import (
    CRORE,
    SQM_TO_SQFT,
    evaluate_section1,
    get_market_context,
    resolve_fsi_slab,
)


def _to_float(val: Any, fallback: float) -> float:
    if val is None or val == "":
        return fallback
    try:
        return float(val)
    except (TypeError, ValueError):
        return fallback


def _to_bool(val: Any, fallback: bool) -> bool:
    if val is None:
        return fallback
    if isinstance(val, bool):
        return val
    if isinstance(val, str):
        return val.strip().lower() in ("true", "1", "yes")
    return bool(val)


def _blended_fungible_pct(slab: dict[str, Any], zoning: str) -> float:
    if zoning == "Residential":
        return round(slab["fungible_res_pct"] * 100.0, 2)
    if zoning == "Commercial":
        return round(slab["fungible_comm_pct"] * 100.0, 2)
    return round((0.85 * slab["fungible_res_pct"] + 0.15 * slab["fungible_comm_pct"]) * 100.0, 2)


def _blended_rr_and_fungible_rate(
    reg: dict[str, Any], igr: dict[str, Any], zoning: str
) -> tuple[float, float]:
    rr_res = float(igr["latest_rr_res_sqft"])
    rr_comm = float(igr["latest_rr_comm_sqft"])
    prem = reg["premium_rates_pct_of_rr"]

    if zoning == "Residential":
        return rr_res, float(prem["fungible_res_pct_rr"])
    if zoning == "Commercial":
        return rr_comm, float(prem["fungible_comm_pct_rr"])
    blended_rr = round(0.85 * rr_res + 0.15 * rr_comm, 2)
    blended_fung_rr = round(
        0.85 * float(prem["fungible_res_pct_rr"]) + 0.15 * float(prem["fungible_comm_pct_rr"]),
        4,
    )
    return blended_rr, blended_fung_rr


def get_section2_defaults(section1_payload: dict[str, Any]) -> dict[str, Any]:
    """
    Returns regulatory FSI caps, statutory premium rates (from IGR RR),
    and default Section 2 inputs tailored to Section 1.
    """
    s1_eval = evaluate_section1(section1_payload)
    cp = s1_eval["checkpoint"]
    if not cp:
        raise ValueError("Invalid location or Section 1 context.")

    location_id = cp["location_id"]
    scenario = cp["scenario"]
    road_width_m = cp["road_width_m"]
    zoning = cp["zoning"]

    ctx = get_market_context(location_id)
    reg = ctx["regulatory"]
    igr = ctx["igr_summary"]
    rera = ctx["rera_summary"]
    slab = resolve_fsi_slab(location_id, road_width_m)

    max_fungible_pct = _blended_fungible_pct(slab, zoning)
    blended_rr, blended_fung_rr_pct = _blended_rr_and_fungible_rate(reg, igr, zoning)
    prem = reg["premium_rates_pct_of_rr"]
    redev = reg["redevelopment_norms"]

    bm = cp["branch_metrics"]
    members = int(bm.get("existing_members_count") or 25)
    existing_carpet = float(bm.get("existing_carpet_sqft") or 18000.0)

    # RERA mean construction duration in months + 3 months OC/grace
    default_rent_months = int(round(rera["mean_duration_quarters"] * 3.0 + 3.0))
    corpus_per_sqft = float(redev["default_corpus_per_sqft_carpet"])
    corpus_per_member_lakhs = round((existing_carpet / max(members, 1)) * corpus_per_sqft / 100_000.0, 2)

    caps = {
        "regime": ctx["regime"],
        "regime_short": ctx["regime_short"],
        "road_slab_label": slab["label"],
        "base_fsi_default": slab["base_fsi"],
        "paid_fsi_max": slab["paid_fsi"],
        "incentive_fsi_max": slab["redev_incentive_fsi"] if scenario == "redevelopment" else 0.0,
        "tdr_fsi_max": slab["max_tdr_fsi"],
        "fungible_pct_max": max_fungible_pct,
    }

    statutory_unit_rates = {
        "blended_rr_sqft": blended_rr,
        "rr_res_sqft": igr["latest_rr_res_sqft"],
        "paid_fsi_rate_sqft": round(blended_rr * prem["paid_fsi_pct_rr"], 0),
        "paid_fsi_pct_rr": round(prem["paid_fsi_pct_rr"] * 100, 1),
        "tdr_rate_sqft": round(igr["latest_rr_res_sqft"] * prem["tdr_cost_pct_rr"], 0),
        "tdr_pct_rr": round(prem["tdr_cost_pct_rr"] * 100, 1),
        "sale_fungible_rate_sqft": round(blended_rr * blended_fung_rr_pct, 0),
        "sale_fungible_pct_rr": round(blended_fung_rr_pct * 100, 1),
    }

    defaults = {
        "base_fsi": slab["base_fsi"],
        "paid_fsi": slab["paid_fsi"] if scenario == "greenfield" else 0.0,
        "incentive_fsi": slab["redev_incentive_fsi"] if scenario == "redevelopment" else 0.0,
        "tdr_fsi": slab["max_tdr_fsi"],
        "fungible_pct": max_fungible_pct,
        "rehab_fungible_concessional": True,
        "extra_area_pct": round(redev["default_extra_area_pct"] * 100.0, 1),
        "corpus_mode": "per_sqft",
        "corpus_per_sqft": corpus_per_sqft,
        "corpus_per_member_lakhs": corpus_per_member_lakhs,
        "corpus_upfront_pct": 50.0,
        "monthly_rent_per_sqft": float(redev["default_monthly_rent_per_sqft"]),
        "rent_escalation_pa_pct": round(redev["default_rent_escalation_pa"] * 100.0, 1),
        "rent_duration_months": default_rent_months,
        "upfront_rent_months": int(redev["default_upfront_rent_deposit_months"]),
        "shifting_brokerage_per_member": float(redev["default_shifting_brokerage_per_member"]),
        "rehab_paaa_stamp_duty_pct": round(redev["rehab_paaa_stamp_duty_pct"] * 100.0, 1),
        "rehab_efficiency": float(redev["rehab_efficiency"]),
    }

    return {
        "caps": caps,
        "statutory_unit_rates": statutory_unit_rates,
        "defaults": defaults,
        "rera_duration_quarters": rera["mean_duration_quarters"],
    }


def _compute_transit_rent(
    existing_carpet_sqft: float,
    monthly_rent_per_sqft: float,
    escalation_pa_pct: float,
    duration_months: int,
    upfront_months: int,
) -> tuple[float, float, float]:
    """
    Returns (total_rent_inr, advance_q0_inr, ongoing_rent_inr) with annual step-ups
    and zero double-counting between Q0 advance rent and ongoing monthly rent.
    """
    base_monthly = existing_carpet_sqft * monthly_rent_per_sqft
    esc_rate = escalation_pa_pct / 100.0
    total_rent = 0.0
    advance_q0 = 0.0
    for m in range(duration_months):
        year_idx = m // 12
        m_rent = base_monthly * ((1.0 + esc_rate) ** year_idx)
        total_rent += m_rent
        if m < upfront_months:
            advance_q0 += m_rent
    ongoing = max(0.0, total_rent - advance_q0)
    return total_rent, advance_q0, ongoing


def evaluate_section2(payload: dict[str, Any]) -> dict[str, Any]:
    """
    Full deterministic evaluation for Section 2 combining Section 1 baseline
    with Section 2 FSI stack and Track 2 member entitlements.
    """
    s1_payload = payload.get("section1") or {}
    s2_in = payload.get("section2") or {}

    s1_eval = evaluate_section1(s1_payload)
    if not s1_eval.get("checkpoint"):
        return {
            "valid": False,
            "errors": [{"field": "section1", "message": "Complete valid Section 1 site inputs first."}],
            "warnings": [],
            "section1_eval": s1_eval,
            "checkpoint": None,
        }

    defaults_bundle = get_section2_defaults(s1_payload)
    defs = defaults_bundle["defaults"]
    caps = defaults_bundle["caps"]
    rates = defaults_bundle["statutory_unit_rates"]

    cp1 = s1_eval["checkpoint"]
    scenario = cp1["scenario"]
    location_id = cp1["location_id"]
    plot_area_sqft = cp1["plot_area_sqft"]
    ctx = get_market_context(location_id)
    reg = ctx["regulatory"]
    igr = ctx["igr_summary"]
    rera = ctx["rera_summary"]
    prem = reg["premium_rates_pct_of_rr"]

    errors: list[dict[str, str]] = list(s1_eval.get("errors", []))
    warnings: list[str] = []

    base_fsi = _to_float(s2_in.get("base_fsi"), defs["base_fsi"])
    paid_fsi = _to_float(s2_in.get("paid_fsi"), defs["paid_fsi"])
    incentive_fsi = _to_float(s2_in.get("incentive_fsi"), defs["incentive_fsi"]) if scenario == "redevelopment" else 0.0
    tdr_fsi = _to_float(s2_in.get("tdr_fsi"), defs["tdr_fsi"])
    fungible_pct = _to_float(s2_in.get("fungible_pct"), defs["fungible_pct"])
    rehab_fungible_concessional = _to_bool(
        s2_in.get("rehab_fungible_concessional"), defs["rehab_fungible_concessional"]
    )

    if base_fsi <= 0:
        errors.append({"field": "base_fsi", "message": "Base FSI must be greater than 0."})
    if paid_fsi < 0 or incentive_fsi < 0 or tdr_fsi < 0:
        errors.append({"field": "fsi", "message": "Paid, Incentive, and TDR FSI cannot be negative."})
    if not (0 <= fungible_pct <= 100):
        errors.append({"field": "fungible_pct", "message": "Fungible/Ancillary FSI % must be between 0% and 100%."})

    if paid_fsi > caps["paid_fsi_max"] + 0.001:
        warnings.append(
            f"Paid FSI ({paid_fsi:.2f}) exceeds standard slab cap ({caps['paid_fsi_max']:.2f}) for {caps['road_slab_label']}."
        )
    if scenario == "redevelopment" and incentive_fsi > caps["incentive_fsi_max"] + 0.001:
        warnings.append(
            f"Incentive FSI ({incentive_fsi:.2f}) exceeds typical norm ({caps['incentive_fsi_max']:.2f}) for {caps['road_slab_label']}."
        )
    if tdr_fsi > caps["tdr_fsi_max"] + 0.001:
        warnings.append(
            f"TDR FSI ({tdr_fsi:.2f}) exceeds road-width cap ({caps['tdr_fsi_max']:.2f}) for {caps['road_slab_label']}."
        )
    if fungible_pct > caps["fungible_pct_max"] + 0.1:
        warnings.append(
            f"Fungible FSI ({fungible_pct:.1f}%) exceeds typical zoning ceiling ({caps['fungible_pct_max']:.1f}%)."
        )

    # 1. FSI & Area Build-Up
    gross_fsi_before_fungible = round(base_fsi + incentive_fsi + paid_fsi + tdr_fsi, 4)
    fungible_fsi = round(gross_fsi_before_fungible * (fungible_pct / 100.0), 4)
    total_sanctioned_fsi = round(gross_fsi_before_fungible + fungible_fsi, 4)

    base_bua_sqft = round(plot_area_sqft * base_fsi, 2)
    incentive_bua_sqft = round(plot_area_sqft * incentive_fsi, 2)
    paid_bua_sqft = round(plot_area_sqft * paid_fsi, 2)
    tdr_bua_sqft = round(plot_area_sqft * tdr_fsi, 2)
    total_permissible_bua_sqft = round(plot_area_sqft * total_sanctioned_fsi, 2)
    fungible_bua_sqft = round(
        total_permissible_bua_sqft - (base_bua_sqft + incentive_bua_sqft + paid_bua_sqft + tdr_bua_sqft),
        2,
    )

    # 2. Rehab vs Sale BUA Reconciliation
    bm1 = cp1["branch_metrics"]
    rehab_carpet_sqft = 0.0
    extra_free_carpet_sqft = 0.0
    rehab_bua_sqft = 0.0
    new_carpet_per_member_sqft = 0.0

    # Track 2 entitlement variables (populated even as defaults for cleaner typing)
    extra_area_pct = _to_float(s2_in.get("extra_area_pct"), defs["extra_area_pct"])
    corpus_mode = str(s2_in.get("corpus_mode", defs["corpus_mode"]))
    corpus_per_sqft = _to_float(s2_in.get("corpus_per_sqft"), defs["corpus_per_sqft"])
    corpus_per_member_lakhs = _to_float(s2_in.get("corpus_per_member_lakhs"), defs["corpus_per_member_lakhs"])
    corpus_upfront_pct = _to_float(s2_in.get("corpus_upfront_pct"), defs["corpus_upfront_pct"])
    monthly_rent_per_sqft = _to_float(s2_in.get("monthly_rent_per_sqft"), defs["monthly_rent_per_sqft"])
    rent_escalation_pa_pct = _to_float(s2_in.get("rent_escalation_pa_pct"), defs["rent_escalation_pa_pct"])
    rent_duration_months = int(round(_to_float(s2_in.get("rent_duration_months"), defs["rent_duration_months"])))
    upfront_rent_months = int(round(_to_float(s2_in.get("upfront_rent_months"), defs["upfront_rent_months"])))
    shifting_brokerage_per_member = _to_float(
        s2_in.get("shifting_brokerage_per_member"), defs["shifting_brokerage_per_member"]
    )
    rehab_paaa_stamp_duty_pct = _to_float(
        s2_in.get("rehab_paaa_stamp_duty_pct"), defs["rehab_paaa_stamp_duty_pct"]
    )
    rehab_efficiency = _to_float(s2_in.get("rehab_efficiency"), defs["rehab_efficiency"])

    member_outflows: dict[str, Any] = {}
    tradeoff_table: list[dict[str, Any]] = []

    if scenario == "redevelopment":
        members = int(bm1["existing_members_count"])
        existing_carpet = float(bm1["existing_carpet_sqft"])

        if extra_area_pct < 0 or extra_area_pct > 100:
            errors.append({"field": "extra_area_pct", "message": "Extra free area % must be between 0% and 100%."})
        if not (0.50 <= rehab_efficiency <= 0.90):
            errors.append({"field": "rehab_efficiency", "message": "Rehab efficiency ratio must be between 0.50 and 0.90."})
        if rent_duration_months < 6:
            errors.append({"field": "rent_duration_months", "message": "Rent duration must be at least 6 months."})
        if upfront_rent_months < 0 or upfront_rent_months > rent_duration_months:
            errors.append({"field": "upfront_rent_months", "message": "Upfront advance rent months cannot exceed rent duration."})
        if not (0 <= corpus_upfront_pct <= 100):
            errors.append({"field": "corpus_upfront_pct", "message": "Corpus upfront % must be between 0% and 100%."})

        rehab_carpet_sqft = round(existing_carpet * (1.0 + extra_area_pct / 100.0), 2)
        extra_free_carpet_sqft = round(rehab_carpet_sqft - existing_carpet, 2)
        rehab_bua_sqft = round(rehab_carpet_sqft / max(rehab_efficiency, 0.5), 2)
        new_carpet_per_member_sqft = round(rehab_carpet_sqft / max(members, 1), 1)

        # Member financial commitments
        if corpus_mode == "per_member":
            corpus_total_inr = members * corpus_per_member_lakhs * 100_000.0
        else:
            corpus_total_inr = existing_carpet * corpus_per_sqft

        corpus_q0_inr = corpus_total_inr * (corpus_upfront_pct / 100.0)
        corpus_oc_inr = corpus_total_inr - corpus_q0_inr

        rent_total_inr, rent_advance_q0_inr, rent_ongoing_inr = _compute_transit_rent(
            existing_carpet,
            monthly_rent_per_sqft,
            rent_escalation_pa_pct,
            max(1, rent_duration_months),
            max(0, min(upfront_rent_months, rent_duration_months)),
        )

        shifting_brokerage_inr = members * shifting_brokerage_per_member
        rehab_paaa_sd_inr = (
            extra_free_carpet_sqft * float(igr["latest_rr_res_sqft"]) * (rehab_paaa_stamp_duty_pct / 100.0)
            + members * 1000.0
        )

        total_member_inr = corpus_total_inr + rent_total_inr + shifting_brokerage_inr + rehab_paaa_sd_inr
        q0_member_inr = corpus_q0_inr + rent_advance_q0_inr + shifting_brokerage_inr + rehab_paaa_sd_inr

        member_outflows = {
            "corpus_total_cr": round(corpus_total_inr / CRORE, 2),
            "corpus_q0_cr": round(corpus_q0_inr / CRORE, 2),
            "corpus_oc_cr": round(corpus_oc_inr / CRORE, 2),
            "rent_total_cr": round(rent_total_inr / CRORE, 2),
            "rent_advance_q0_cr": round(rent_advance_q0_inr / CRORE, 2),
            "rent_ongoing_cr": round(rent_ongoing_inr / CRORE, 2),
            "shifting_brokerage_cr": round(shifting_brokerage_inr / CRORE, 2),
            "rehab_paaa_stamp_duty_cr": round(rehab_paaa_sd_inr / CRORE, 2),
            "total_member_outflows_cr": round(total_member_inr / CRORE, 2),
            "q0_upfront_member_outflows_cr": round(q0_member_inr / CRORE, 2),
            "upfront_rent_months": upfront_rent_months,
        }

        # Extra-area trade-off table (-5%, Current, +5%)
        for delta in (-5.0, 0.0, 5.0):
            test_extra = max(0.0, extra_area_pct + delta)
            t_rehab_carpet = existing_carpet * (1.0 + test_extra / 100.0)
            t_extra_free = t_rehab_carpet - existing_carpet
            t_rehab_bua = t_rehab_carpet / max(rehab_efficiency, 0.5)
            t_sale_bua = total_permissible_bua_sqft - t_rehab_bua
            t_sale_carpet = max(0.0, t_sale_bua) * float(rera["mean_efficiency_ratio"])
            t_paaa_sd = t_extra_free * float(igr["latest_rr_res_sqft"]) * (rehab_paaa_stamp_duty_pct / 100.0) + members * 1000.0
            t_member_cr = (corpus_total_inr + rent_total_inr + shifting_brokerage_inr + t_paaa_sd) / CRORE
            tradeoff_table.append(
                {
                    "extra_area_pct": round(test_extra, 1),
                    "is_current": delta == 0.0,
                    "rehab_bua_sqft": round(t_rehab_bua, 0),
                    "net_sale_bua_sqft": round(t_sale_bua, 0),
                    "est_sale_carpet_sqft": round(t_sale_carpet, 0),
                    "member_outflows_cr": round(t_member_cr, 2),
                }
            )

    net_sale_bua_sqft = round(total_permissible_bua_sqft - rehab_bua_sqft, 2)
    sale_share_pct = (
        round((net_sale_bua_sqft / total_permissible_bua_sqft) * 100.0, 1)
        if total_permissible_bua_sqft > 0
        else 0.0
    )
    rehab_share_pct = round(100.0 - sale_share_pct, 1)
    est_sale_rera_carpet_sqft = round(max(0.0, net_sale_bua_sqft) * float(rera["mean_efficiency_ratio"]), 2)

    if net_sale_bua_sqft <= 0:
        errors.append(
            {
                "field": "net_sale_bua",
                "message": "Member Rehab BUA exceeds Total Permissible BUA. Zero saleable area left for developer.",
            }
        )
    elif scenario == "redevelopment" and sale_share_pct < 35.0:
        warnings.append(
            f"Net Developer Sale BUA is only {sale_share_pct}% of Total BUA; reduce extra area % or load more TDR/Incentive FSI."
        )

    # 3. Statutory FSI & TDR Premiums
    blended_rr = rates["blended_rr_sqft"]
    paid_premium_inr = paid_bua_sqft * blended_rr * float(prem["paid_fsi_pct_rr"])
    tdr_cost_inr = tdr_bua_sqft * float(igr["latest_rr_res_sqft"]) * float(prem["tdr_cost_pct_rr"])

    if scenario == "redevelopment" and rehab_fungible_concessional and total_permissible_bua_sqft > 0:
        sale_fungible_ratio = max(0.0, net_sale_bua_sqft) / total_permissible_bua_sqft
        taxable_fungible_bua = max(0.0, fungible_bua_sqft) * sale_fungible_ratio
        rehab_fungible_saved_bua = max(0.0, fungible_bua_sqft) - taxable_fungible_bua
    else:
        taxable_fungible_bua = max(0.0, fungible_bua_sqft)
        rehab_fungible_saved_bua = 0.0

    fung_rr_pct = rates["sale_fungible_pct_rr"] / 100.0
    fungible_premium_inr = taxable_fungible_bua * blended_rr * fung_rr_pct
    fungible_concession_saved_inr = rehab_fungible_saved_bua * blended_rr * fung_rr_pct
    total_fsi_tdr_premium_inr = paid_premium_inr + tdr_cost_inr + fungible_premium_inr

    statutory_outflows = {
        "paid_fsi_premium_cr": round(paid_premium_inr / CRORE, 2),
        "tdr_purchase_cr": round(tdr_cost_inr / CRORE, 2),
        "sale_fungible_premium_cr": round(fungible_premium_inr / CRORE, 2),
        "rehab_fungible_saved_cr": round(fungible_concession_saved_inr / CRORE, 2),
        "total_fsi_tdr_premium_cr": round(total_fsi_tdr_premium_inr / CRORE, 2),
    }

    total_member_cr = member_outflows.get("total_member_outflows_cr", 0.0)
    combined_commitment_cr = round(statutory_outflows["total_fsi_tdr_premium_cr"] + total_member_cr, 2)
    commitment_per_sale_bua_sqft = (
        round((combined_commitment_cr * CRORE) / net_sale_bua_sqft, 0)
        if net_sale_bua_sqft > 0
        else 0.0
    )

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "caps": caps,
        "statutory_unit_rates": rates,
        "checkpoint": {
            "scenario": scenario,
            "location_id": location_id,
            "micro_market": cp1["micro_market"],
            "regime": cp1["regime"],
            "plot_area_sqft": plot_area_sqft,
            "fsi_stack": {
                "base_fsi": round(base_fsi, 2),
                "incentive_fsi": round(incentive_fsi, 2),
                "paid_fsi": round(paid_fsi, 2),
                "tdr_fsi": round(tdr_fsi, 2),
                "fungible_pct": round(fungible_pct, 1),
                "fungible_fsi": round(fungible_fsi, 2),
                "total_sanctioned_fsi": round(total_sanctioned_fsi, 2),
            },
            "area_waterfall": {
                "plot_area_sqft": plot_area_sqft,
                "base_bua_sqft": base_bua_sqft,
                "incentive_bua_sqft": incentive_bua_sqft,
                "paid_bua_sqft": paid_bua_sqft,
                "tdr_bua_sqft": tdr_bua_sqft,
                "fungible_bua_sqft": fungible_bua_sqft,
                "total_permissible_bua_sqft": total_permissible_bua_sqft,
                "rehab_carpet_sqft": rehab_carpet_sqft,
                "extra_free_carpet_sqft": extra_free_carpet_sqft,
                "rehab_bua_sqft": rehab_bua_sqft,
                "net_sale_bua_sqft": net_sale_bua_sqft,
                "rehab_share_pct": rehab_share_pct,
                "sale_share_pct": sale_share_pct,
                "mean_rera_efficiency": rera["mean_efficiency_ratio"],
                "est_sale_rera_carpet_sqft": est_sale_rera_carpet_sqft,
                "new_carpet_per_member_sqft": new_carpet_per_member_sqft,
            },
            "statutory_outflows": statutory_outflows,
            "member_outflows": member_outflows,
            "combined_commitment_cr": combined_commitment_cr,
            "commitment_per_sale_bua_sqft": commitment_per_sale_bua_sqft,
            "tradeoff_table": tradeoff_table,
        },
        "section1_eval": s1_eval,
    }
