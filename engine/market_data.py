"""
Market Intelligence & Section 1 Site Evaluation Engine.

Reads the synthetic IGR transaction substitute, RERA project substitute,
and regulatory benchmark rules to provide live micro-market aggregates and
deterministic Section 1 site feasibility checkpoints.
"""

from __future__ import annotations

import json
import statistics
from functools import lru_cache
from pathlib import Path
from typing import Any

SQM_TO_SQFT = 10.7639
SQM_TO_ACRES = 1.0 / 4046.8564224
CRORE = 10_000_000.0

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"


@lru_cache(maxsize=1)
def load_igr_transactions() -> list[dict[str, Any]]:
    path = DATA_DIR / "igr_transactions.json"
    return json.loads(path.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def load_rera_projects() -> list[dict[str, Any]]:
    path = DATA_DIR / "rera_projects.json"
    return json.loads(path.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def load_regulatory_benchmarks() -> dict[str, Any]:
    path = DATA_DIR / "regulatory_benchmarks.json"
    return json.loads(path.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def load_market_demand_curves() -> dict[str, Any]:
    path = DATA_DIR / "market_demand_curves.json"
    if not path.is_file():
        return {"demand_curves": {}, "collection_templates": []}
    return json.loads(path.read_text(encoding="utf-8"))


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return float(sorted_vals[0])
    k = (len(sorted_vals) - 1) * pct
    f = int(k)
    c = min(f + 1, len(sorted_vals) - 1)
    return float(sorted_vals[f] + (sorted_vals[c] - sorted_vals[f]) * (k - f))


def resolve_fsi_slab(location_id: str, road_width_m: float) -> dict[str, Any]:
    reg = load_regulatory_benchmarks()[location_id]
    for slab in reg["road_width_slabs"]:
        if slab["min_m"] <= road_width_m < slab["max_m"]:
            return slab
    return reg["road_width_slabs"][-1]


@lru_cache(maxsize=8)
def get_market_context(location_id: str) -> dict[str, Any]:
    regs = load_regulatory_benchmarks()
    if location_id not in regs:
        raise ValueError(f"Unknown location_id: {location_id}")

    reg = regs[location_id]
    txns = [t for t in load_igr_transactions() if t["location_id"] == location_id]
    projs = [p for p in load_rera_projects() if p["location_id"] == location_id]

    res_txns = [t for t in txns if t["asset_class"] == "Residential"]
    comm_txns = [t for t in txns if t["asset_class"] == "Commercial/Retail"]

    prim_res = sorted(t["rate_per_sqft_carpet"] for t in res_txns if t["transaction_type"] == "Primary Sale")
    resale_res = sorted(t["rate_per_sqft_carpet"] for t in res_txns if t["transaction_type"] == "Resale")
    prim_comm = sorted(t["rate_per_sqft_carpet"] for t in comm_txns if t["transaction_type"] == "Primary Sale")

    # Latest quarter RR rates
    q4_res = [t["ready_reckoner_rate_sqft"] for t in res_txns if t["quarter"] == "2026-Q4"]
    q4_comm = [t["ready_reckoner_rate_sqft"] for t in comm_txns if t["quarter"] == "2026-Q4"]
    latest_rr_res = round(statistics.median(q4_res), 0) if q4_res else round(
        max(t["ready_reckoner_rate_sqft"] for t in res_txns), 0
    )
    latest_rr_comm = round(statistics.median(q4_comm), 0) if q4_comm else round(latest_rr_res * 1.4, 0)

    prim_res_med = round(statistics.median(prim_res), 0) if prim_res else 0.0
    resale_res_med = round(statistics.median(resale_res), 0) if resale_res else 0.0
    prim_comm_med = round(statistics.median(prim_comm), 0) if prim_comm else round(prim_res_med * 1.35, 0)

    # YoY Price Escalation (2025 vs 2026 Primary Residential median)
    y25 = [t["rate_per_sqft_carpet"] for t in res_txns if t["quarter"].startswith("2025") and t["transaction_type"] == "Primary Sale"]
    y26 = [t["rate_per_sqft_carpet"] for t in res_txns if t["quarter"].startswith("2026") and t["transaction_type"] == "Primary Sale"]
    yoy_esc_pct = round(((statistics.median(y26) / statistics.median(y25)) - 1.0) * 100.0, 2) if (y25 and y26) else 6.0

    # Quarterly Trend
    quarters = ["2025-Q1", "2025-Q2", "2025-Q3", "2025-Q4", "2026-Q1", "2026-Q2", "2026-Q3", "2026-Q4"]
    quarterly_trend: list[dict[str, Any]] = []
    for q in quarters:
        q_prim = [t["rate_per_sqft_carpet"] for t in res_txns if t["quarter"] == q and t["transaction_type"] == "Primary Sale"]
        q_resale = [t["rate_per_sqft_carpet"] for t in res_txns if t["quarter"] == q and t["transaction_type"] == "Resale"]
        q_rr = [t["ready_reckoner_rate_sqft"] for t in res_txns if t["quarter"] == q]
        quarterly_trend.append(
            {
                "quarter": q,
                "primary_median": round(statistics.median(q_prim), 0) if q_prim else None,
                "resale_median": round(statistics.median(q_resale), 0) if q_resale else None,
                "rr_rate": round(statistics.median(q_rr), 0) if q_rr else None,
                "txn_count": len([t for t in txns if t["quarter"] == q]),
            }
        )

    # RERA aggregates
    gf_projs = [p for p in projs if p["development_type"] == "Greenfield"]
    redev_projs = [p for p in projs if p["development_type"] == "Redevelopment"]
    mean_eff = round(statistics.mean(p["efficiency_carpet_to_bua"] for p in projs), 4)
    mean_abs = round(statistics.mean(p["avg_quarterly_absorption_pct"] for p in projs), 2)
    mean_dur = round(statistics.mean(p["project_duration_quarters"] for p in projs), 1)

    return {
        "location_id": location_id,
        "micro_market": reg["micro_market"],
        "city": reg["city"],
        "regime": reg["regime"],
        "regime_short": reg["regime_short"],
        "igr_summary": {
            "total_transactions": len(txns),
            "primary_count": len([t for t in txns if t["transaction_type"] == "Primary Sale"]),
            "resale_count": len([t for t in txns if t["transaction_type"] == "Resale"]),
            "latest_rr_res_sqft": latest_rr_res,
            "latest_rr_comm_sqft": latest_rr_comm,
            "primary_res_median_sqft": prim_res_med,
            "primary_res_p25_sqft": round(_percentile(prim_res, 0.25), 0),
            "primary_res_p75_sqft": round(_percentile(prim_res, 0.75), 0),
            "resale_res_median_sqft": resale_res_med,
            "primary_comm_median_sqft": prim_comm_med,
            "market_to_rr_multiple": round(prim_res_med / latest_rr_res, 2) if latest_rr_res else 0.0,
            "yoy_escalation_pct": yoy_esc_pct,
            "quarterly_trend": quarterly_trend,
        },
        "rera_summary": {
            "total_projects": len(projs),
            "greenfield_count": len(gf_projs),
            "redevelopment_count": len(redev_projs),
            "mean_efficiency_ratio": mean_eff,
            "mean_quarterly_absorption_pct": mean_abs,
            "mean_duration_quarters": mean_dur,
            "plot_area_min_sqm": min(p["plot_area_sqm"] for p in projs),
            "plot_area_max_sqm": max(p["plot_area_sqm"] for p in projs),
        },
        "regulatory": reg,
        "demand_curves": load_market_demand_curves().get("demand_curves", {}).get(location_id, {}),
        "collection_templates": load_market_demand_curves().get("collection_templates", []),
    }


def compute_regulatory_envelope(
    location_id: str,
    plot_area_sqm: float,
    road_width_m: float,
    total_permissible_bua_sqft: float,
    total_res_carpet_sqft: float = 0.0,
    total_comm_carpet_sqft: float = 0.0,
) -> dict[str, Any]:
    """
    Advisory physical envelope, open-space, height, and parking check
    derived strictly from synthetic regulatory_benchmarks.json norms.
    Accepts full-building residential & commercial carpet (including JV landowner
    and Track 2 rehab units) so mandatory ECS bays reflect full project occupancy.
    """
    reg = load_regulatory_benchmarks()[location_id]
    env = reg.get("envelope_and_parking") or {}
    plot_sqft = max(1.0, plot_area_sqm * SQM_TO_SQFT)
    cov = float(env.get("ground_coverage_pct", 0.40))
    footprint_sqft = plot_sqft * cov
    est_floors = max(1, int(round(total_permissible_bua_sqft / max(footprint_sqft, 1.0))))
    floor_h = float(env.get("est_floor_height_m", 3.05))
    est_height_m = round(est_floors * floor_h, 1)
    aviation_thresh = float(env.get("aviation_noc_height_m", 45.0))

    rg_thresh = float(env.get("rg_open_space_min_sqm_threshold", 1000.0))
    rg_req = plot_area_sqm >= rg_thresh
    rg_pct = float(env.get("rg_open_space_pct", 10.0)) if rg_req else 0.0
    rg_sqm = round(plot_area_sqm * (rg_pct / 100.0), 1)

    res_bays = (total_res_carpet_sqft / 1000.0) * float(env.get("parking_bays_per_1000sqft_res", 1.2))
    comm_bays = (total_comm_carpet_sqft / 1000.0) * float(env.get("parking_bays_per_1000sqft_comm", 1.8))
    total_bays = int(round(res_bays + comm_bays))

    flags: list[str] = []
    if road_width_m < 9.0:
        flags.append(f"Road width ({road_width_m}m < 9m) restricts TDR/paid FSI and high-rise fire tender access.")
    if est_height_m >= aviation_thresh:
        flags.append(f"Estimated tower height (~{est_height_m}m / {est_floors} floors) triggers AAI aviation height NOC.")
    if rg_req:
        flags.append(f"Plot >= {rg_thresh:,.0f} sq. m.: reserve {rg_pct:.0f}% ({rg_sqm:,.0f} sq. m.) Recreational Ground (RG).")
    if total_bays > 0:
        flags.append(
            f"Estimated mandatory full-building parking: ~{total_bays} ECS bays (incl. rehab/JV units; plan podium/basement levels)."
        )

    return {
        "front_setback_m": float(env.get("front_setback_m", 4.5)),
        "side_rear_setback_m": float(env.get("side_rear_setback_m", 3.0)),
        "rg_open_space_required": rg_req,
        "rg_open_space_sqm": rg_sqm,
        "estimated_floors": est_floors,
        "estimated_height_m": est_height_m,
        "aviation_noc_required": est_height_m >= aviation_thresh,
        "required_parking_bays": total_bays,
        "advisory_flags": flags,
    }


def list_all_locations() -> list[dict[str, Any]]:
    regs = load_regulatory_benchmarks()
    return [
        {
            "location_id": loc_id,
            "micro_market": cfg["micro_market"],
            "city": cfg["city"],
            "regime_short": cfg["regime_short"],
        }
        for loc_id, cfg in regs.items()
    ]


def filter_igr_transactions(
    location_id: str | None = None,
    transaction_type: str | None = None,
    asset_class: str | None = None,
) -> list[dict[str, Any]]:
    rows = load_igr_transactions()
    if location_id:
        rows = [r for r in rows if r["location_id"] == location_id]
    if transaction_type:
        rows = [r for r in rows if r["transaction_type"] == transaction_type]
    if asset_class:
        rows = [r for r in rows if r["asset_class"] == asset_class]
    return rows


def filter_rera_projects(
    location_id: str | None = None,
    development_type: str | None = None,
) -> list[dict[str, Any]]:
    rows = load_rera_projects()
    if location_id:
        rows = [r for r in rows if r["location_id"] == location_id]
    if development_type:
        rows = [r for r in rows if r["development_type"] == development_type]
    return rows


def evaluate_section1(payload: dict[str, Any]) -> dict[str, Any]:
    """
    Deterministic validation and live checkpoint calculations for Section 1.
    """
    errors: list[dict[str, str]] = []
    warnings: list[str] = []

    scenario = str(payload.get("scenario", "")).strip().lower()
    if scenario not in ("greenfield", "redevelopment"):
        errors.append({"field": "scenario", "message": "Select Greenfield or Redevelopment."})

    location_id = str(payload.get("location_id", "")).strip()
    regs = load_regulatory_benchmarks()
    if location_id not in regs:
        errors.append({"field": "location_id", "message": "Select a valid micro-market."})

    def _to_float(val: Any) -> float | None:
        if val is None or val == "":
            return None
        try:
            return float(val)
        except (TypeError, ValueError):
            return None

    def _to_int(val: Any) -> int | None:
        if val is None or val == "":
            return None
        try:
            return int(round(float(val)))
        except (TypeError, ValueError):
            return None

    plot_area_sqm = _to_float(payload.get("plot_area_sqm"))
    if plot_area_sqm is None or plot_area_sqm <= 0:
        errors.append({"field": "plot_area_sqm", "message": "Plot area must be greater than 0."})

    road_width_m = _to_float(payload.get("road_width_m"))
    if road_width_m is None or road_width_m <= 0:
        errors.append({"field": "road_width_m", "message": "Abutting road width must be greater than 0."})

    zoning = str(payload.get("zoning", "Residential")).strip()
    if zoning not in ("Residential", "Commercial", "Mixed"):
        errors.append({"field": "zoning", "message": "Zoning must be Residential, Commercial, or Mixed."})

    acq_structure = str(payload.get("acquisition_structure", "outright")).strip().lower()
    existing_members = _to_int(payload.get("existing_members_count"))
    existing_carpet = _to_float(payload.get("existing_carpet_sqft"))

    if scenario == "greenfield":
        if acq_structure not in ("outright", "jv_revenue_share", "jv_area_share"):
            errors.append({"field": "acquisition_structure", "message": "Choose Outright or JV structure."})
        if acq_structure in ("jv_revenue_share", "jv_area_share"):
            share_pct = _to_float(payload.get("landowner_share_pct"))
            if share_pct is not None and not (5.0 <= share_pct <= 70.0):
                errors.append({"field": "landowner_share_pct", "message": "Landowner share % should be between 5% and 70%."})
    elif scenario == "redevelopment":
        if existing_members is None or existing_members <= 0:
            errors.append({"field": "existing_members_count", "message": "Existing members count must be > 0."})
        if existing_carpet is None or existing_carpet <= 0:
            errors.append({"field": "existing_carpet_sqft", "message": "Existing carpet area must be > 0."})

    if location_id not in regs:
        return {"valid": False, "errors": errors, "warnings": warnings, "checkpoint": None}

    ctx = get_market_context(location_id)
    reg = ctx["regulatory"]
    igr = ctx["igr_summary"]
    rera = ctx["rera_summary"]

    # Safe fallback numbers for live preview even while user is typing
    safe_plot_sqm = plot_area_sqm if (plot_area_sqm and plot_area_sqm > 0) else 2000.0
    safe_road_m = road_width_m if (road_width_m and road_width_m > 0) else 18.3

    plot_area_sqft = round(safe_plot_sqm * SQM_TO_SQFT, 2)
    plot_area_acres = round(safe_plot_sqm * SQM_TO_ACRES, 3)

    if plot_area_sqm and plot_area_sqm < 300:
        warnings.append("Plot area is under 300 sq. m.; tower setback & parking efficiency may constrain FSI utilization.")
    elif plot_area_sqm and plot_area_sqm > rera["plot_area_max_sqm"] * 2.5:
        warnings.append(
            f"Plot area ({safe_plot_sqm:,.0f} sq. m.) exceeds typical RERA comps in {ctx['micro_market']} "
            f"(max {rera['plot_area_max_sqm']:,.0f} sq. m.); consider multi-phase absorption."
        )

    slab = resolve_fsi_slab(location_id, safe_road_m)
    if safe_road_m < 9.0:
        warnings.append("Road width < 9m restricts paid FSI and TDR loading under local DCR/UDCPR.")

    if zoning == "Residential":
        eff_fungible_pct = slab["fungible_res_pct"]
    elif zoning == "Commercial":
        eff_fungible_pct = slab["fungible_comm_pct"]
    else:
        eff_fungible_pct = round(0.85 * slab["fungible_res_pct"] + 0.15 * slab["fungible_comm_pct"], 4)

    base_fsi = slab["base_fsi"]
    paid_or_incentive = slab["redev_incentive_fsi"] if scenario == "redevelopment" else slab["paid_fsi"]
    max_tdr = slab["max_tdr_fsi"]
    gross_fsi_before_fungible = round(base_fsi + paid_or_incentive + max_tdr, 2)
    fungible_fsi = round(gross_fsi_before_fungible * eff_fungible_pct, 2)
    max_potential_fsi = round(gross_fsi_before_fungible + fungible_fsi, 2)
    est_max_bua_sqft = round(plot_area_sqft * max_potential_fsi, 2)

    rr_res = igr["latest_rr_res_sqft"]
    land_mult = reg["premium_rates_pct_of_rr"]["land_benchmark_rr_multiple"]
    benchmark_land_value_cr = round((plot_area_sqft * rr_res * land_mult) / CRORE, 2)

    gf_defaults = reg["greenfield_defaults"]
    redev_norms = reg["redevelopment_norms"]

    resolved_defaults = {
        "benchmark_land_cost_cr": benchmark_land_value_cr,
        "land_stamp_duty_pct": round(gf_defaults["land_stamp_duty_pct"] * 100, 2),
        "jda_stamp_duty_pct": round(gf_defaults["jda_stamp_duty_pct"] * 100, 2),
        "jv_revenue_share_pct": round(gf_defaults["jv_revenue_share_pct"] * 100, 1),
        "jv_area_share_pct": round(gf_defaults["jv_area_share_pct"] * 100, 1),
        "jv_deposit_cr": round(benchmark_land_value_cr * gf_defaults["jv_deposit_pct_of_land"], 2),
        "default_extra_area_pct": round(redev_norms["default_extra_area_pct"] * 100, 1),
    }

    branch_metrics: dict[str, Any] = {}

    if scenario == "greenfield":
        if acq_structure == "outright":
            user_land_cr = _to_float(payload.get("land_cost_cr"))
            land_cost_cr = user_land_cr if (user_land_cr is not None and user_land_cr >= 0) else benchmark_land_value_cr
            user_sd_pct = _to_float(payload.get("land_stamp_duty_pct"))
            sd_pct = user_sd_pct if (user_sd_pct is not None and user_sd_pct >= 0) else resolved_defaults["land_stamp_duty_pct"]
            stamp_duty_cr = round(land_cost_cr * (sd_pct / 100.0), 2)
            total_acq_cr = round(land_cost_cr + stamp_duty_cr, 2)
            land_per_bua_sqft = round((total_acq_cr * CRORE) / est_max_bua_sqft, 0) if est_max_bua_sqft > 0 else 0.0
            land_to_sales_ratio_pct = round(
                (land_per_bua_sqft / (igr["primary_res_median_sqft"] * rera["mean_efficiency_ratio"])) * 100.0, 1
            ) if igr["primary_res_median_sqft"] > 0 else 0.0
            if land_to_sales_ratio_pct > 48.0:
                warnings.append(
                    f"Land cost is {land_to_sales_ratio_pct}% of gross realizable value (>48% benchmark); margins may compress."
                )
            branch_metrics = {
                "acquisition_structure": "outright",
                "land_cost_cr": round(land_cost_cr, 2),
                "land_cost_source": "user" if user_land_cr is not None else "igr_benchmark",
                "stamp_duty_pct": sd_pct,
                "stamp_duty_cr": stamp_duty_cr,
                "total_acquisition_cr": total_acq_cr,
                "land_cost_per_max_bua_sqft": land_per_bua_sqft,
                "land_to_gdv_pct": land_to_sales_ratio_pct,
            }
        else:
            default_share = (
                resolved_defaults["jv_revenue_share_pct"]
                if acq_structure == "jv_revenue_share"
                else resolved_defaults["jv_area_share_pct"]
            )
            user_share = _to_float(payload.get("landowner_share_pct"))
            share_pct = user_share if user_share is not None else default_share
            user_dep = _to_float(payload.get("refundable_deposit_cr"))
            dep_cr = user_dep if user_dep is not None else resolved_defaults["jv_deposit_cr"]
            branch_metrics = {
                "acquisition_structure": acq_structure,
                "landowner_share_pct": round(share_pct, 1),
                "developer_share_pct": round(100.0 - share_pct, 1),
                "refundable_deposit_cr": round(dep_cr, 2),
                "upfront_savings_vs_outright_cr": round(max(0.0, benchmark_land_value_cr - dep_cr), 2),
            }
    elif scenario == "redevelopment":
        safe_members = existing_members if (existing_members and existing_members > 0) else 25
        safe_carpet = existing_carpet if (existing_carpet and existing_carpet > 0) else 18000.0
        rehab_eff = redev_norms["rehab_efficiency"]
        extra_pct = redev_norms["default_extra_area_pct"]

        avg_carpet_per_member = round(safe_carpet / safe_members, 1)
        existing_bua_sqft = round(safe_carpet / rehab_eff, 2)
        existing_consumed_fsi = round(existing_bua_sqft / plot_area_sqft, 2)

        est_rehab_carpet_with_extra = round(safe_carpet * (1.0 + extra_pct), 2)
        est_rehab_bua_with_extra = round(est_rehab_carpet_with_extra / rehab_eff, 2)
        est_rehab_fsi_with_extra = round(est_rehab_bua_with_extra / plot_area_sqft, 2)

        est_free_sale_bua_sqft = round(est_max_bua_sqft - est_rehab_bua_with_extra, 2)
        free_sale_headroom_pct = round((est_free_sale_bua_sqft / est_max_bua_sqft) * 100.0, 1) if est_max_bua_sqft > 0 else 0.0

        if free_sale_headroom_pct >= 42.0:
            viability_status = "healthy"
        elif free_sale_headroom_pct >= 25.0:
            viability_status = "tight"
            warnings.append(
                f"Estimated free-sale BUA headroom is {free_sale_headroom_pct}% after {int(extra_pct*100)}% member extra area; verify extra area % and TDR loading in Section 2."
            )
        else:
            viability_status = "critical"
            warnings.append(
                f"Low redevelopment viability headroom ({free_sale_headroom_pct}% free-sale BUA). Existing density ({existing_consumed_fsi} FSI) leaves limited sale area against {max_potential_fsi} max FSI."
            )

        branch_metrics = {
            "existing_members_count": safe_members,
            "existing_carpet_sqft": round(safe_carpet, 2),
            "avg_carpet_per_member_sqft": avg_carpet_per_member,
            "existing_consumed_fsi": existing_consumed_fsi,
            "assumed_extra_area_pct": round(extra_pct * 100, 1),
            "est_rehab_bua_with_extra_sqft": est_rehab_bua_with_extra,
            "est_rehab_fsi_with_extra": est_rehab_fsi_with_extra,
            "est_free_sale_bua_sqft": est_free_sale_bua_sqft,
            "free_sale_headroom_pct": free_sale_headroom_pct,
            "viability_status": viability_status,
        }

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "resolved_defaults": resolved_defaults,
        "checkpoint": {
            "scenario": scenario,
            "location_id": location_id,
            "micro_market": ctx["micro_market"],
            "regime": ctx["regime"],
            "plot_area_sqm": round(safe_plot_sqm, 2),
            "plot_area_sqft": plot_area_sqft,
            "plot_area_acres": plot_area_acres,
            "road_width_m": safe_road_m,
            "road_slab_label": slab["label"],
            "zoning": zoning,
            "fsi_preview": {
                "base_fsi": base_fsi,
                "paid_or_incentive_fsi": paid_or_incentive,
                "max_tdr_fsi": max_tdr,
                "fungible_pct": round(eff_fungible_pct * 100, 1),
                "fungible_fsi": fungible_fsi,
                "max_potential_fsi": max_potential_fsi,
                "est_max_bua_sqft": est_max_bua_sqft,
            },
            "branch_metrics": branch_metrics,
        },
        "market_context": {
            "igr_summary": ctx["igr_summary"],
            "rera_summary": ctx["rera_summary"],
        },
    }
