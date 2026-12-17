"""
Section 3 Deterministic Engine: Development & Product Mix (BUA -> RERA Carpet).

Maintains strict continuity from Section 1 (Zoning, JV Area Share) and Section 2
(Net Developer Sale BUA), deriving default efficiency ratios, Res/Comm split,
and unit configurations from local RERA projects and pricing from IGR transactions.
"""

from __future__ import annotations

import statistics
from typing import Any

from engine.fsi_engine import evaluate_section2
from engine.market_data import (
    CRORE,
    get_market_context,
    load_igr_transactions,
    load_rera_projects,
)

ALL_CONFIGS = [
    ("1BHK", "Residential", 510.0),
    ("2BHK", "Residential", 760.0),
    ("3BHK", "Residential", 1120.0),
    ("4BHK", "Residential", 1720.0),
    ("Retail", "Commercial/Retail", 460.0),
]


def _to_float(val: Any, fallback: float) -> float:
    if val is None or val == "":
        return fallback
    try:
        return float(val)
    except (TypeError, ValueError):
        return fallback


def _derive_config_igr_prices(location_id: str) -> dict[str, dict[str, Any]]:
    ctx = get_market_context(location_id)
    igr = ctx["igr_summary"]
    res_med = float(igr["primary_res_median_sqft"])
    comm_med = float(igr["primary_comm_median_sqft"])

    txns = [
        t
        for t in load_igr_transactions()
        if t["location_id"] == location_id and t["transaction_type"] == "Primary Sale"
    ]
    fallback_mult = {
        "1BHK": 0.96,
        "2BHK": 1.00,
        "3BHK": 1.03,
        "4BHK": 1.08,
    }

    prices: dict[str, dict[str, Any]] = {}
    for cfg, asset_cls, _ in ALL_CONFIGS:
        rates = [t["rate_per_sqft_carpet"] for t in txns if t["configuration"] == cfg]
        if rates:
            prices[cfg] = {
                "rate_sqft": round(statistics.median(rates), 0),
                "source": "igr_config_median",
                "sample_count": len(rates),
            }
        else:
            base = comm_med if asset_cls == "Commercial/Retail" else res_med * fallback_mult.get(cfg, 1.0)
            prices[cfg] = {
                "rate_sqft": round(base, 0),
                "source": "igr_location_fallback",
                "sample_count": 0,
            }
    return prices


def get_section3_defaults(
    section1_payload: dict[str, Any], section2_payload: dict[str, Any] | None = None
) -> dict[str, Any]:
    s2_eval = evaluate_section2({"section1": section1_payload, "section2": section2_payload or {}})
    if not s2_eval.get("checkpoint"):
        raise ValueError("Complete valid Section 1 & Section 2 inputs first.")

    cp2 = s2_eval["checkpoint"]
    location_id = cp2["location_id"]
    zoning = s2_eval["section1_eval"]["checkpoint"]["zoning"]

    ctx = get_market_context(location_id)
    rera_sum = ctx["rera_summary"]
    projs = [p for p in load_rera_projects() if p["location_id"] == location_id]
    igr_prices = _derive_config_igr_prices(location_id)

    res_eff = round(float(rera_sum["mean_efficiency_ratio"]), 4)
    comm_eff = round(min(0.84, res_eff + 0.04), 4)

    # Empirical Res/Comm split from Mixed RERA projects
    mixed_projs = [p for p in projs if p["zoning"] == "Mixed"]
    if zoning == "Residential":
        res_pct, comm_pct = 100.0, 0.0
    elif zoning == "Commercial":
        res_pct, comm_pct = 0.0, 100.0
    else:
        if mixed_projs:
            tot_res = sum(p["residential_sale_carpet_sqft"] for p in mixed_projs)
            tot_comm = sum(p["commercial_sale_carpet_sqft"] for p in mixed_projs)
            tot = tot_res + tot_comm
            res_pct = round((tot_res / tot) * 100.0, 1) if tot > 0 else 85.0
            comm_pct = round(100.0 - res_pct, 1)
        else:
            res_pct, comm_pct = 85.0, 15.0

    # Aggregate empirical unit mix across local RERA projects
    cfg_carpet_sum: dict[str, float] = {cfg: 0.0 for cfg, _, _ in ALL_CONFIGS}
    cfg_unit_sum: dict[str, int] = {cfg: 0 for cfg, _, _ in ALL_CONFIGS}

    for p in projs:
        for u in p["unit_mix"]:
            c = u["config"]
            if c in cfg_carpet_sum:
                cfg_carpet_sum[c] += u["units"] * u["avg_carpet_sqft"]
                cfg_unit_sum[c] += u["units"]

    tot_res_carpet = sum(cfg_carpet_sum[cfg] for cfg, ac, _ in ALL_CONFIGS if ac == "Residential")
    unit_mix_defaults: list[dict[str, Any]] = []

    for cfg, ac, fallback_size in ALL_CONFIGS:
        avg_sz = (
            round(cfg_carpet_sum[cfg] / cfg_unit_sum[cfg], 0)
            if cfg_unit_sum[cfg] > 0
            else fallback_size
        )
        if ac == "Residential":
            raw_share = (cfg_carpet_sum[cfg] / tot_res_carpet * 100.0) if tot_res_carpet > 0 else 0.0
            active = raw_share > 0.5 and res_pct > 0
            share_pct = round(raw_share, 1) if active else 0.0
        else:
            active = comm_pct > 0
            share_pct = 100.0 if active else 0.0

        unit_mix_defaults.append(
            {
                "config": cfg,
                "asset_class": ac,
                "active": active,
                "share_pct": share_pct,
                "avg_carpet_sqft": avg_sz,
                "igr_rate_sqft": igr_prices[cfg]["rate_sqft"],
                "igr_rate_source": igr_prices[cfg]["source"],
            }
        )

    # Ensure active Residential shares sum to exactly 100.0 when res_pct > 0
    if res_pct > 0:
        res_rows = [r for r in unit_mix_defaults if r["asset_class"] == "Residential" and r["active"]]
        if not res_rows:
            # Fallback if none active
            for r in unit_mix_defaults:
                if r["config"] == "2BHK":
                    r["active"] = True
                    r["share_pct"] = 60.0
                elif r["config"] == "3BHK":
                    r["active"] = True
                    r["share_pct"] = 40.0
            res_rows = [r for r in unit_mix_defaults if r["asset_class"] == "Residential" and r["active"]]
        diff = round(100.0 - sum(r["share_pct"] for r in res_rows), 1)
        if diff != 0:
            biggest = max(res_rows, key=lambda r: r["share_pct"])
            biggest["share_pct"] = round(biggest["share_pct"] + diff, 1)

    return {
        "zoning": zoning,
        "defaults": {
            "residential_bua_pct": res_pct,
            "commercial_bua_pct": comm_pct,
            "res_efficiency": res_eff,
            "comm_efficiency": comm_eff,
            "unit_mix": unit_mix_defaults,
        },
        "igr_config_prices": igr_prices,
    }


def evaluate_section3(payload: dict[str, Any]) -> dict[str, Any]:
    s1_in = payload.get("section1") or {}
    s2_in = payload.get("section2") or {}
    s3_in = payload.get("section3") or {}

    s2_eval = evaluate_section2({"section1": s1_in, "section2": s2_in})
    if not s2_eval.get("checkpoint"):
        return {
            "valid": False,
            "errors": [{"field": "section2", "message": "Complete valid Section 1 & 2 inputs first."}],
            "warnings": [],
            "section2_eval": s2_eval,
            "checkpoint": None,
        }

    defs_bundle = get_section3_defaults(s1_in, s2_in)
    defs = defs_bundle["defaults"]
    igr_prices = defs_bundle["igr_config_prices"]

    cp1 = s2_eval["section1_eval"]["checkpoint"]
    cp2 = s2_eval["checkpoint"]
    aw2 = cp2["area_waterfall"]
    net_sale_bua_sqft = float(aw2["net_sale_bua_sqft"])

    errors: list[dict[str, str]] = list(s2_eval.get("errors", []))
    warnings: list[str] = []

    res_bua_pct = _to_float(s3_in.get("residential_bua_pct"), defs["residential_bua_pct"])
    comm_bua_pct = _to_float(s3_in.get("commercial_bua_pct"), defs["commercial_bua_pct"])
    res_eff = _to_float(s3_in.get("res_efficiency"), defs["res_efficiency"])
    comm_eff = _to_float(s3_in.get("comm_efficiency"), defs["comm_efficiency"])

    if abs((res_bua_pct + comm_bua_pct) - 100.0) > 0.2:
        errors.append({"field": "split", "message": "Residential % and Commercial % must sum to 100%."})
    if not (0.50 <= res_eff <= 0.90):
        errors.append({"field": "res_efficiency", "message": "Residential efficiency ratio must be between 0.50 and 0.90."})
    if comm_bua_pct > 0 and not (0.50 <= comm_eff <= 0.92):
        errors.append({"field": "comm_efficiency", "message": "Commercial efficiency ratio must be between 0.50 and 0.92."})

    if res_eff > 0.80:
        warnings.append(
            f"Residential efficiency ({res_eff*100:.1f}%) is higher than typical RERA benchmarks (~70–74%); verify floor-plate circulation."
        )

    safe_sale_bua = max(0.0, net_sale_bua_sqft)
    res_sale_bua_sqft = round(safe_sale_bua * (res_bua_pct / 100.0), 2)
    comm_sale_bua_sqft = round(safe_sale_bua - res_sale_bua_sqft, 2)

    res_gross_carpet_sqft = round(res_sale_bua_sqft * res_eff, 2)
    comm_gross_carpet_sqft = round(comm_sale_bua_sqft * comm_eff, 2)
    total_gross_sale_carpet_sqft = round(res_gross_carpet_sqft + comm_gross_carpet_sqft, 2)
    non_carpet_common_bua_sqft = round(safe_sale_bua - total_gross_sale_carpet_sqft, 2)

    # JV Area Share deduction (if Track 1 JV Area Share)
    acq_struct = cp1["branch_metrics"].get("acquisition_structure")
    landowner_area_share_pct = (
        float(cp1["branch_metrics"].get("landowner_share_pct", 0.0))
        if (cp1["scenario"] == "greenfield" and acq_struct == "jv_area_share")
        else 0.0
    )

    landowner_res_carpet_sqft = round(res_gross_carpet_sqft * (landowner_area_share_pct / 100.0), 2)
    landowner_comm_carpet_sqft = round(comm_gross_carpet_sqft * (landowner_area_share_pct / 100.0), 2)
    landowner_total_carpet_sqft = round(landowner_res_carpet_sqft + landowner_comm_carpet_sqft, 2)

    dev_res_carpet_sqft = round(res_gross_carpet_sqft - landowner_res_carpet_sqft, 2)
    dev_comm_carpet_sqft = round(comm_gross_carpet_sqft - landowner_comm_carpet_sqft, 2)
    net_dev_saleable_carpet_sqft = round(dev_res_carpet_sqft + dev_comm_carpet_sqft, 2)

    # Unit Mix Reconciliation
    raw_mix = s3_in.get("unit_mix") or defs["unit_mix"]
    res_active_sum = sum(
        _to_float(r.get("share_pct"), 0.0)
        for r in raw_mix
        if r.get("active") and r.get("asset_class") == "Residential"
    )
    comm_active_sum = sum(
        _to_float(r.get("share_pct"), 0.0)
        for r in raw_mix
        if r.get("active") and r.get("asset_class") == "Commercial/Retail"
    )

    if res_bua_pct > 0 and abs(res_active_sum - 100.0) > 0.5:
        errors.append(
            {
                "field": "unit_mix_res",
                "message": f"Active Residential unit mix shares currently sum to {res_active_sum:.1f}% (must equal 100%).",
            }
        )
    if comm_bua_pct > 0 and abs(comm_active_sum - 100.0) > 0.5:
        errors.append(
            {
                "field": "unit_mix_comm",
                "message": f"Active Commercial unit mix shares currently sum to {comm_active_sum:.1f}% (must equal 100%).",
            }
        )

    reconciled_mix: list[dict[str, Any]] = []
    # Pre-allocate integer units per asset class using floor + largest-remainder within pool_carpet
    # so reconciled integer units never exceed sanctioned FSI saleable carpet.
    parsed_rows: list[dict[str, Any]] = []
    for idx, row in enumerate(raw_mix):
        cfg = str(row.get("config"))
        ac = str(row.get("asset_class"))
        is_res = ac == "Residential"
        active = bool(row.get("active")) and ((res_bua_pct > 0) if is_res else (comm_bua_pct > 0))
        share_pct = round(_to_float(row.get("share_pct"), 0.0), 1)
        avg_carpet = max(100.0, _to_float(row.get("avg_carpet_sqft"), 750.0))
        rate_info = igr_prices.get(cfg, {"rate_sqft": 20000.0, "source": "igr_location_fallback"})
        default_rate = float(rate_info["rate_sqft"])
        raw_rate = row.get("igr_rate_sqft")
        if raw_rate is not None and raw_rate != "":
            parsed_rate = _to_float(raw_rate, default_rate)
            if parsed_rate < 0:
                errors.append({"field": "unit_mix_rate", "message": f"Rate for {cfg} cannot be negative."})
                unit_rate = 0.0
            else:
                unit_rate = round(parsed_rate, 0)
            rate_source = "user_override" if abs(unit_rate - default_rate) > 0.5 else rate_info["source"]
        else:
            unit_rate = default_rate
            rate_source = rate_info["source"]
        parsed_rows.append(
            {
                "idx": idx,
                "cfg": cfg,
                "ac": ac,
                "is_res": is_res,
                "active": active,
                "share_pct": share_pct,
                "avg_carpet": avg_carpet,
                "rate_info": {"rate_sqft": unit_rate, "source": rate_source},
                "igr_rate": unit_rate,
                "units": 0,
            }
        )

    for ac_flag, pool_carpet in ((True, dev_res_carpet_sqft), (False, dev_comm_carpet_sqft)):
        elig = [r for r in parsed_rows if r["is_res"] == ac_flag and r["active"] and r["share_pct"] > 0]
        if not elig or pool_carpet <= 0:
            continue
        remainders: list[tuple[float, float, dict[str, Any]]] = []
        used = 0.0
        for r in elig:
            target = pool_carpet * (r["share_pct"] / 100.0)
            exact = target / r["avg_carpet"]
            floored = int(exact // 1)
            r["units"] = floored
            used += floored * r["avg_carpet"]
            remainders.append((exact - floored, r["share_pct"], r))
        rem_carpet = max(0.0, pool_carpet - used)
        remainders.sort(key=lambda t: (t[0], t[1]), reverse=True)
        for _, _, r in remainders:
            if r["avg_carpet"] <= rem_carpet + 1e-6:
                r["units"] += 1
                rem_carpet -= r["avg_carpet"]

    total_units = 0
    total_res_units = 0
    total_comm_units = 0
    reconciled_res_carpet = 0.0
    reconciled_comm_carpet = 0.0
    res_gdv_inr = 0.0
    comm_gdv_inr = 0.0

    for pr in parsed_rows:
        units = pr["units"]
        avg_carpet = pr["avg_carpet"]
        igr_rate = pr["igr_rate"]
        rec_carpet = round(units * avg_carpet, 1)
        ticket_cr = round((avg_carpet * igr_rate) / CRORE, 2)
        gdv_inr = rec_carpet * igr_rate if (pr["active"] and pr["share_pct"] > 0) else 0.0

        total_units += units
        if pr["is_res"]:
            total_res_units += units
            reconciled_res_carpet += rec_carpet
            res_gdv_inr += gdv_inr
        else:
            total_comm_units += units
            reconciled_comm_carpet += rec_carpet
            comm_gdv_inr += gdv_inr

        reconciled_mix.append(
            {
                "config": pr["cfg"],
                "asset_class": pr["ac"],
                "active": pr["active"],
                "share_pct": pr["share_pct"],
                "avg_carpet_sqft": round(avg_carpet, 1),
                "units": units,
                "reconciled_carpet_sqft": rec_carpet,
                "igr_rate_sqft": igr_rate,
                "igr_rate_source": pr["rate_info"]["source"],
                "avg_ticket_cr": ticket_cr,
                "indicative_gdv_cr": round(gdv_inr / CRORE, 2),
            }
        )

    total_reconciled_carpet = round(reconciled_res_carpet + reconciled_comm_carpet, 1)
    unallocated_residual = round(max(0.0, net_dev_saleable_carpet_sqft - total_reconciled_carpet), 1)
    tot_gdv_cr = round((res_gdv_inr + comm_gdv_inr) / CRORE, 2)
    weighted_res_price = round(res_gdv_inr / reconciled_res_carpet, 0) if reconciled_res_carpet > 0 else 0.0
    weighted_comm_price = round(comm_gdv_inr / reconciled_comm_carpet, 0) if reconciled_comm_carpet > 0 else 0.0
    blended_price = round((res_gdv_inr + comm_gdv_inr) / total_reconciled_carpet, 0) if total_reconciled_carpet > 0 else 0.0
    avg_ticket_all_cr = round(tot_gdv_cr / total_units, 2) if total_units > 0 else 0.0

    if total_units == 0 and net_dev_saleable_carpet_sqft > 0:
        errors.append({"field": "unit_mix", "message": "At least one active unit configuration must produce >= 1 unit."})

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "section2_eval": s2_eval,
        "checkpoint": {
            "scenario": cp1["scenario"],
            "location_id": cp1["location_id"],
            "micro_market": cp1["micro_market"],
            "zoning": cp1["zoning"],
            "acquisition_structure": acq_struct,
            "area_statement": {
                "plot_area_sqft": aw2["plot_area_sqft"],
                "total_sanctioned_fsi": cp2["fsi_stack"]["total_sanctioned_fsi"],
                "total_permissible_bua_sqft": aw2["total_permissible_bua_sqft"],
                "rehab_bua_sqft": aw2["rehab_bua_sqft"],
                "rehab_carpet_sqft": aw2["rehab_carpet_sqft"],
                "developer_sale_bua_sqft": net_sale_bua_sqft,
                "residential_bua_pct": round(res_bua_pct, 1),
                "commercial_bua_pct": round(comm_bua_pct, 1),
                "res_sale_bua_sqft": res_sale_bua_sqft,
                "comm_sale_bua_sqft": comm_sale_bua_sqft,
                "res_efficiency": round(res_eff, 4),
                "comm_efficiency": round(comm_eff, 4),
                "res_gross_carpet_sqft": res_gross_carpet_sqft,
                "comm_gross_carpet_sqft": comm_gross_carpet_sqft,
                "total_gross_sale_carpet_sqft": total_gross_sale_carpet_sqft,
                "non_carpet_common_bua_sqft": non_carpet_common_bua_sqft,
                "landowner_area_share_pct": landowner_area_share_pct,
                "landowner_total_carpet_sqft": landowner_total_carpet_sqft,
                "dev_res_carpet_sqft": dev_res_carpet_sqft,
                "dev_comm_carpet_sqft": dev_comm_carpet_sqft,
                "net_dev_saleable_carpet_sqft": net_dev_saleable_carpet_sqft,
                "reconciled_dev_carpet_sqft": total_reconciled_carpet,
                "reconciled_res_carpet_sqft": round(reconciled_res_carpet, 1),
                "reconciled_comm_carpet_sqft": round(reconciled_comm_carpet, 1),
                "unallocated_residual_carpet_sqft": unallocated_residual,
            },
            "unit_mix": reconciled_mix,
            "mix_summary": {
                "res_active_share_sum": round(res_active_sum, 1),
                "comm_active_share_sum": round(comm_active_sum, 1),
                "total_units": total_units,
                "total_res_units": total_res_units,
                "total_comm_units": total_comm_units,
                "weighted_res_price_sqft": weighted_res_price,
                "weighted_comm_price_sqft": weighted_comm_price,
                "blended_price_sqft": blended_price,
                "avg_ticket_cr": avg_ticket_all_cr,
                "indicative_gdv_cr": tot_gdv_cr,
                "unallocated_residual_carpet_sqft": unallocated_residual,
            },
        },
    }
