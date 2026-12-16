"""
Synthetic Data Generator for IGR Transaction & MahaRERA Project Substitutes.

Generates internally consistent, referentially linked synthetic datasets across
three Maharashtra micro-markets:
  1. MUM_BANDRA_W  (Bandra West, Mumbai - DCPR 2034)
  2. MMR_THANE_W   (Thane West, Pokhran Rd 2 - UDCPR MMR)
  3. PUN_KOTHRUD   (Kothrud, Pune - UDCPR Pune)

Outputs:
  - data/rera_projects.json
  - data/rera_projects.csv
  - data/rera_unit_mix.csv
  - data/igr_transactions.json
  - data/igr_transactions.csv
"""

from __future__ import annotations

import csv
import datetime as dt
import json
import math
import random
import statistics
from pathlib import Path
from typing import Any

SEED = 42
REF_QUARTER = "2026-Q4"
SQM_TO_SQFT = 10.7639

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"


# ---------------------------------------------------------------------------
# Quarter & Date Helpers
# ---------------------------------------------------------------------------

def quarter_to_index(q: str) -> int:
    year_str, q_str = q.split("-Q")
    return int(year_str) * 4 + (int(q_str) - 1)


def index_to_quarter(idx: int) -> str:
    year = idx // 4
    q = (idx % 4) + 1
    return f"{year}-Q{q}"


def add_quarters(q: str, delta: int) -> str:
    return index_to_quarter(quarter_to_index(q) + delta)


def random_date_in_quarter(q: str, rng: random.Random) -> str:
    year_str, q_str = q.split("-Q")
    year = int(year_str)
    q_num = int(q_str)
    start_month = (q_num - 1) * 3 + 1
    start_date = dt.date(year, start_month, 1)
    if q_num == 4:
        end_date = dt.date(year, 12, 28)
    else:
        end_date = dt.date(year, start_month + 3, 1) - dt.timedelta(days=1)
    span_days = (end_date - start_date).days
    picked = start_date + dt.timedelta(days=rng.randint(0, span_days))
    return picked.isoformat()


# ---------------------------------------------------------------------------
# Micro-Market Configurations
# ---------------------------------------------------------------------------

LOCATIONS: dict[str, dict[str, Any]] = {
    "MUM_BANDRA_W": {
        "micro_market": "Bandra West",
        "city": "Mumbai",
        "regulatory_regime": "DCPR 2034",
        "sro_office": "Andheri-Bandra SRO-2",
        "doc_prefix": "BDR",
        "rr_res_2025_q1": 29800,   # FY24-25 baseline, steps up in Q2 (Apr)
        "rr_comm_mult": 1.42,
        "base_primary_res_2025_q1": 58500,
        "annual_escalation": 0.055,
        "resale_discount": 0.90,
        "stamp_duty_base": 0.06,
        "efficiency_range": (0.69, 0.73),
        "qtr_absorption_range": (0.055, 0.075),
        "resale_buildings": [
            "Sea Breeze Co-op Hsg Soc",
            "Pali Terrace Apartments",
            "St. Andrews Classic",
            "Hill Crest Manor",
            "Chapel Court CHSL",
            "Shirley Rajan Residency",
        ],
    },
    "MMR_THANE_W": {
        "micro_market": "Thane West (Pokhran Rd 2)",
        "city": "Thane",
        "regulatory_regime": "UDCPR (MMR)",
        "sro_office": "Thane Joint SRO-2",
        "doc_prefix": "THN",
        "rr_res_2025_q1": 11350,
        "rr_comm_mult": 1.40,
        "base_primary_res_2025_q1": 19600,
        "annual_escalation": 0.072,
        "resale_discount": 0.88,
        "stamp_duty_base": 0.07,
        "efficiency_range": (0.71, 0.75),
        "qtr_absorption_range": (0.090, 0.120),
        "resale_buildings": [
            "Vasant Vihar Complex Phase 2",
            "Lokpuram Regency CHSL",
            "Cosmos Horizon Old Wing",
            "Hyde Park CHSL",
            "Eden Woods Towers",
            "Raunak Park Residency",
        ],
    },
    "PUN_KOTHRUD": {
        "micro_market": "Kothrud",
        "city": "Pune",
        "regulatory_regime": "UDCPR (Pune)",
        "sro_office": "Haveli SRO-14 (Kothrud)",
        "doc_prefix": "KTH",
        "rr_res_2025_q1": 10050,
        "rr_comm_mult": 1.40,
        "base_primary_res_2025_q1": 16800,
        "annual_escalation": 0.060,
        "resale_discount": 0.89,
        "stamp_duty_base": 0.07,
        "efficiency_range": (0.70, 0.74),
        "qtr_absorption_range": (0.075, 0.100),
        "resale_buildings": [
            "Rambaug Colony CHSL",
            "Dahanukar Classic",
            "Mayur Colony Heights",
            "Paud Road Heritage",
            "Kothrud Park Society",
            "Karve Statue Enclave",
        ],
    },
}


# ---------------------------------------------------------------------------
# RERA Project Seed Blueprints (5 per location = 15 projects)
# ---------------------------------------------------------------------------

PROJECT_SPECS: list[dict[str, Any]] = [
    # --- Bandra West (Mumbai) ---
    {
        "rera_id": "P51800048102",
        "location_id": "MUM_BANDRA_W",
        "project_name": "Pali Hill Crest",
        "developer_name": "Apex Urban Developers",
        "development_type": "Redevelopment",
        "zoning": "Residential",
        "road_width_m": 18.3,
        "plot_area_sqm": 2400.0,
        "base_fsi": 1.00,
        "incentive_or_paid_fsi": 1.15,
        "tdr_fsi": 0.90,
        "fungible_ancillary_fsi": 1.07,
        "existing_members_count": 28,
        "existing_carpet_sqft": 21500.0,
        "member_extra_area_pct": 0.35,
        "launch_quarter": "2024-Q3",
        "duration_quarters": 14,
        "unit_specs": [
            ("2BHK", "Residential", 0.32, 860),
            ("3BHK", "Residential", 0.52, 1280),
            ("4BHK", "Residential", 0.16, 1850),
        ],
    },
    {
        "rera_id": "P51800051219",
        "location_id": "MUM_BANDRA_W",
        "project_name": "Carter Breeze Residences",
        "developer_name": "Westside Realty LLP",
        "development_type": "Redevelopment",
        "zoning": "Mixed",
        "road_width_m": 18.3,
        "plot_area_sqm": 3100.0,
        "base_fsi": 1.00,
        "incentive_or_paid_fsi": 1.10,
        "tdr_fsi": 0.90,
        "fungible_ancillary_fsi": 0.96,
        "existing_members_count": 36,
        "existing_carpet_sqft": 27000.0,
        "member_extra_area_pct": 0.38,
        "launch_quarter": "2024-Q4",
        "duration_quarters": 15,
        "unit_specs": [
            ("2BHK", "Residential", 0.28, 840),
            ("3BHK", "Residential", 0.56, 1260),
            ("Retail", "Commercial/Retail", 0.16, 520),
        ],
    },
    {
        "rera_id": "P51800053480",
        "location_id": "MUM_BANDRA_W",
        "project_name": "Chapel Road Enclave",
        "developer_name": "Marigold Spaces Pvt Ltd",
        "development_type": "Redevelopment",
        "zoning": "Residential",
        "road_width_m": 12.0,
        "plot_area_sqm": 1450.0,
        "base_fsi": 1.00,
        "incentive_or_paid_fsi": 0.95,
        "tdr_fsi": 0.70,
        "fungible_ancillary_fsi": 0.93,
        "existing_members_count": 18,
        "existing_carpet_sqft": 12600.0,
        "member_extra_area_pct": 0.32,
        "launch_quarter": "2025-Q1",
        "duration_quarters": 13,
        "unit_specs": [
            ("2BHK", "Residential", 0.45, 790),
            ("3BHK", "Residential", 0.55, 1150),
        ],
    },
    {
        "rera_id": "P51800049877",
        "location_id": "MUM_BANDRA_W",
        "project_name": "Turner Boulevard Towers",
        "developer_name": "Crestline Infra Corp",
        "development_type": "Greenfield",
        "zoning": "Mixed",
        "road_width_m": 24.0,
        "plot_area_sqm": 3800.0,
        "base_fsi": 1.00,
        "incentive_or_paid_fsi": 0.50,
        "tdr_fsi": 1.20,
        "fungible_ancillary_fsi": 0.89,
        "existing_members_count": 0,
        "existing_carpet_sqft": 0.0,
        "member_extra_area_pct": 0.0,
        "launch_quarter": "2024-Q2",
        "duration_quarters": 16,
        "unit_specs": [
            ("3BHK", "Residential", 0.50, 1340),
            ("4BHK", "Residential", 0.34, 1980),
            ("Retail", "Commercial/Retail", 0.16, 620),
        ],
    },
    {
        "rera_id": "P51800055104",
        "location_id": "MUM_BANDRA_W",
        "project_name": "Hill Road Galleria",
        "developer_name": "Horizon Landmark Ventures",
        "development_type": "Greenfield",
        "zoning": "Mixed",
        "road_width_m": 18.3,
        "plot_area_sqm": 1850.0,
        "base_fsi": 1.00,
        "incentive_or_paid_fsi": 0.50,
        "tdr_fsi": 0.90,
        "fungible_ancillary_fsi": 0.72,
        "existing_members_count": 0,
        "existing_carpet_sqft": 0.0,
        "member_extra_area_pct": 0.0,
        "launch_quarter": "2025-Q2",
        "duration_quarters": 14,
        "unit_specs": [
            ("2BHK", "Residential", 0.35, 810),
            ("3BHK", "Residential", 0.40, 1180),
            ("Retail", "Commercial/Retail", 0.25, 480),
        ],
    },

    # --- Thane West (MMR UDCPR) ---
    {
        "rera_id": "P51700046211",
        "location_id": "MMR_THANE_W",
        "project_name": "Pokhran Greens Phase I",
        "developer_name": "Sahyadri Lifespaces",
        "development_type": "Greenfield",
        "zoning": "Mixed",
        "road_width_m": 24.0,
        "plot_area_sqm": 8200.0,
        "base_fsi": 1.10,
        "incentive_or_paid_fsi": 0.50,
        "tdr_fsi": 1.40,
        "fungible_ancillary_fsi": 1.20,
        "existing_members_count": 0,
        "existing_carpet_sqft": 0.0,
        "member_extra_area_pct": 0.0,
        "launch_quarter": "2024-Q2",
        "duration_quarters": 16,
        "unit_specs": [
            ("1BHK", "Residential", 0.18, 495),
            ("2BHK", "Residential", 0.48, 725),
            ("3BHK", "Residential", 0.24, 1020),
            ("Retail", "Commercial/Retail", 0.10, 410),
        ],
    },
    {
        "rera_id": "P51700049530",
        "location_id": "MMR_THANE_W",
        "project_name": "Vasant Vihar Towers",
        "developer_name": "Neelkanth Buildcon",
        "development_type": "Greenfield",
        "zoning": "Residential",
        "road_width_m": 18.3,
        "plot_area_sqm": 5400.0,
        "base_fsi": 1.10,
        "incentive_or_paid_fsi": 0.50,
        "tdr_fsi": 1.10,
        "fungible_ancillary_fsi": 1.08,
        "existing_members_count": 0,
        "existing_carpet_sqft": 0.0,
        "member_extra_area_pct": 0.0,
        "launch_quarter": "2024-Q4",
        "duration_quarters": 14,
        "unit_specs": [
            ("2BHK", "Residential", 0.58, 740),
            ("3BHK", "Residential", 0.42, 1050),
        ],
    },
    {
        "rera_id": "P51700050918",
        "location_id": "MMR_THANE_W",
        "project_name": "Upvan Society Residency",
        "developer_name": "Kalpataru Urban Infra",
        "development_type": "Redevelopment",
        "zoning": "Residential",
        "road_width_m": 15.0,
        "plot_area_sqm": 3600.0,
        "base_fsi": 1.10,
        "incentive_or_paid_fsi": 0.90,
        "tdr_fsi": 0.90,
        "fungible_ancillary_fsi": 1.16,
        "existing_members_count": 48,
        "existing_carpet_sqft": 26400.0,
        "member_extra_area_pct": 0.30,
        "launch_quarter": "2024-Q3",
        "duration_quarters": 14,
        "unit_specs": [
            ("1BHK", "Residential", 0.22, 480),
            ("2BHK", "Residential", 0.53, 710),
            ("3BHK", "Residential", 0.25, 990),
        ],
    },
    {
        "rera_id": "P51700052744",
        "location_id": "MMR_THANE_W",
        "project_name": "Yeoor View Heights",
        "developer_name": "Aurelia Realty Group",
        "development_type": "Redevelopment",
        "zoning": "Mixed",
        "road_width_m": 18.3,
        "plot_area_sqm": 4100.0,
        "base_fsi": 1.10,
        "incentive_or_paid_fsi": 1.00,
        "tdr_fsi": 1.10,
        "fungible_ancillary_fsi": 1.18,
        "existing_members_count": 52,
        "existing_carpet_sqft": 31200.0,
        "member_extra_area_pct": 0.32,
        "launch_quarter": "2025-Q1",
        "duration_quarters": 15,
        "unit_specs": [
            ("2BHK", "Residential", 0.50, 730),
            ("3BHK", "Residential", 0.36, 1040),
            ("Retail", "Commercial/Retail", 0.14, 390),
        ],
    },
    {
        "rera_id": "P51700054801",
        "location_id": "MMR_THANE_W",
        "project_name": "Majiwada Central Arcade",
        "developer_name": "Thane Metro Developers",
        "development_type": "Redevelopment",
        "zoning": "Residential",
        "road_width_m": 12.0,
        "plot_area_sqm": 2800.0,
        "base_fsi": 1.10,
        "incentive_or_paid_fsi": 0.75,
        "tdr_fsi": 0.70,
        "fungible_ancillary_fsi": 1.02,
        "existing_members_count": 34,
        "existing_carpet_sqft": 18700.0,
        "member_extra_area_pct": 0.28,
        "launch_quarter": "2025-Q2",
        "duration_quarters": 13,
        "unit_specs": [
            ("1BHK", "Residential", 0.30, 470),
            ("2BHK", "Residential", 0.52, 695),
            ("3BHK", "Residential", 0.18, 960),
        ],
    },

    # --- Kothrud (Pune UDCPR) ---
    {
        "rera_id": "P52100047315",
        "location_id": "PUN_KOTHRUD",
        "project_name": "Karve Nagar Heritage",
        "developer_name": "Deccan Keystone Realty",
        "development_type": "Redevelopment",
        "zoning": "Residential",
        "road_width_m": 15.0,
        "plot_area_sqm": 2200.0,
        "base_fsi": 1.10,
        "incentive_or_paid_fsi": 0.85,
        "tdr_fsi": 0.85,
        "fungible_ancillary_fsi": 1.12,
        "existing_members_count": 26,
        "existing_carpet_sqft": 16900.0,
        "member_extra_area_pct": 0.28,
        "launch_quarter": "2024-Q3",
        "duration_quarters": 13,
        "unit_specs": [
            ("2BHK", "Residential", 0.54, 760),
            ("3BHK", "Residential", 0.46, 1080),
        ],
    },
    {
        "rera_id": "P52100049108",
        "location_id": "PUN_KOTHRUD",
        "project_name": "Paud Road Enclave",
        "developer_name": "Peshwa Landmarks Pvt Ltd",
        "development_type": "Redevelopment",
        "zoning": "Mixed",
        "road_width_m": 18.3,
        "plot_area_sqm": 3400.0,
        "base_fsi": 1.10,
        "incentive_or_paid_fsi": 0.95,
        "tdr_fsi": 1.00,
        "fungible_ancillary_fsi": 1.14,
        "existing_members_count": 40,
        "existing_carpet_sqft": 26000.0,
        "member_extra_area_pct": 0.30,
        "launch_quarter": "2024-Q4",
        "duration_quarters": 14,
        "unit_specs": [
            ("2BHK", "Residential", 0.46, 780),
            ("3BHK", "Residential", 0.40, 1120),
            ("Retail", "Commercial/Retail", 0.14, 420),
        ],
    },
    {
        "rera_id": "P52100051890",
        "location_id": "PUN_KOTHRUD",
        "project_name": "Dahanukar Colony Greens",
        "developer_name": "Vastu Shilp Associates",
        "development_type": "Redevelopment",
        "zoning": "Residential",
        "road_width_m": 12.0,
        "plot_area_sqm": 1950.0,
        "base_fsi": 1.10,
        "incentive_or_paid_fsi": 0.70,
        "tdr_fsi": 0.65,
        "fungible_ancillary_fsi": 0.98,
        "existing_members_count": 22,
        "existing_carpet_sqft": 14300.0,
        "member_extra_area_pct": 0.26,
        "launch_quarter": "2025-Q1",
        "duration_quarters": 12,
        "unit_specs": [
            ("2BHK", "Residential", 0.62, 745),
            ("3BHK", "Residential", 0.38, 1040),
        ],
    },
    {
        "rera_id": "P52100053022",
        "location_id": "PUN_KOTHRUD",
        "project_name": "Bavdhan Link Courtyard",
        "developer_name": "Paranjape Urban Homes",
        "development_type": "Greenfield",
        "zoning": "Residential",
        "road_width_m": 24.0,
        "plot_area_sqm": 6200.0,
        "base_fsi": 1.10,
        "incentive_or_paid_fsi": 0.50,
        "tdr_fsi": 1.30,
        "fungible_ancillary_fsi": 1.16,
        "existing_members_count": 0,
        "existing_carpet_sqft": 0.0,
        "member_extra_area_pct": 0.0,
        "launch_quarter": "2024-Q2",
        "duration_quarters": 15,
        "unit_specs": [
            ("1BHK", "Residential", 0.15, 510),
            ("2BHK", "Residential", 0.50, 770),
            ("3BHK", "Residential", 0.35, 1100),
        ],
    },
    {
        "rera_id": "P52100054619",
        "location_id": "PUN_KOTHRUD",
        "project_name": "Kothrud Metro Square",
        "developer_name": "Mitra Infra Spaces",
        "development_type": "Greenfield",
        "zoning": "Mixed",
        "road_width_m": 18.3,
        "plot_area_sqm": 4400.0,
        "base_fsi": 1.10,
        "incentive_or_paid_fsi": 0.50,
        "tdr_fsi": 1.00,
        "fungible_ancillary_fsi": 0.98,
        "existing_members_count": 0,
        "existing_carpet_sqft": 0.0,
        "member_extra_area_pct": 0.0,
        "launch_quarter": "2025-Q2",
        "duration_quarters": 14,
        "unit_specs": [
            ("2BHK", "Residential", 0.45, 765),
            ("3BHK", "Residential", 0.37, 1090),
            ("Retail", "Commercial/Retail", 0.18, 460),
        ],
    },
]


# ---------------------------------------------------------------------------
# Generators
# ---------------------------------------------------------------------------

def build_rera_projects(rng: random.Random) -> list[dict[str, Any]]:
    projects: list[dict[str, Any]] = []
    ref_idx = quarter_to_index(REF_QUARTER)

    for spec in PROJECT_SPECS:
        loc = LOCATIONS[spec["location_id"]]
        total_fsi = round(
            spec["base_fsi"]
            + spec["incentive_or_paid_fsi"]
            + spec["tdr_fsi"]
            + spec["fungible_ancillary_fsi"],
            2,
        )
        total_sanctioned_bua_sqft = round(spec["plot_area_sqm"] * SQM_TO_SQFT * total_fsi, 2)

        if spec["development_type"] == "Redevelopment":
            rehab_carpet_sqft = round(
                spec["existing_carpet_sqft"] * (1.0 + spec["member_extra_area_pct"]), 2
            )
            rehab_efficiency = 0.72
            rehab_bua_sqft = round(rehab_carpet_sqft / rehab_efficiency, 2)
        else:
            rehab_carpet_sqft = 0.0
            rehab_bua_sqft = 0.0

        sale_bua_sqft = round(total_sanctioned_bua_sqft - rehab_bua_sqft, 2)
        assert sale_bua_sqft > 0, f"Negative sale BUA in {spec['rera_id']}"

        eff = round(rng.uniform(*loc["efficiency_range"]), 4)
        raw_sale_carpet = round(sale_bua_sqft * eff, 2)

        # Build unit_mix so sum(units * avg_carpet_sqft) reconciles with total_sale_rera_carpet_sqft
        unit_mix: list[dict[str, Any]] = []
        allocated_carpet = 0.0
        for config, asset_class, share, nominal_carpet in spec["unit_specs"]:
            target_area = raw_sale_carpet * share
            units = max(2, int(round(target_area / nominal_carpet)))
            avg_carpet = round(target_area / units, 1)
            unit_mix.append(
                {
                    "config": config,
                    "asset_class": asset_class,
                    "units": units,
                    "avg_carpet_sqft": avg_carpet,
                    "booked_units": 0,  # filled below
                }
            )
            allocated_carpet += units * avg_carpet

        total_sale_rera_carpet_sqft = round(allocated_carpet, 2)
        efficiency_carpet_to_bua = round(total_sale_rera_carpet_sqft / sale_bua_sqft, 4)

        launch_idx = quarter_to_index(spec["launch_quarter"])
        quarters_elapsed = max(1, min(spec["duration_quarters"], ref_idx - launch_idx + 1))
        proposed_completion_quarter = add_quarters(spec["launch_quarter"], spec["duration_quarters"])

        target_qtr_abs = rng.uniform(*loc["qtr_absorption_range"])
        target_sold_ratio = min(0.92, max(0.18, target_qtr_abs * quarters_elapsed))

        total_sale_units = sum(u["units"] for u in unit_mix)
        for u in unit_mix:
            # Smaller units & residential typically sell slightly faster than retail/4BHK
            bias = 1.06 if u["config"] in ("1BHK", "2BHK") else (0.85 if u["asset_class"] == "Commercial/Retail" else 0.98)
            booked = int(round(u["units"] * min(0.95, target_sold_ratio * bias)))
            booked = max(1, min(u["units"], booked))
            u["booked_units"] = booked

        booked_units = sum(u["booked_units"] for u in unit_mix)
        unsold_units = total_sale_units - booked_units
        inventory_sold_pct = round(booked_units / total_sale_units * 100.0, 2)
        avg_quarterly_absorption_pct = round(
            (booked_units / total_sale_units) / quarters_elapsed * 100.0, 2
        )
        construction_progress_pct = round(
            min(96.0, max(12.0, (quarters_elapsed / spec["duration_quarters"]) * 100.0 + rng.uniform(-4.0, 4.0))),
            1,
        )

        res_carpet = round(
            sum(u["units"] * u["avg_carpet_sqft"] for u in unit_mix if u["asset_class"] == "Residential"),
            2,
        )
        comm_carpet = round(
            sum(u["units"] * u["avg_carpet_sqft"] for u in unit_mix if u["asset_class"] == "Commercial/Retail"),
            2,
        )

        projects.append(
            {
                "rera_id": spec["rera_id"],
                "location_id": spec["location_id"],
                "micro_market": loc["micro_market"],
                "city": loc["city"],
                "regulatory_regime": loc["regulatory_regime"],
                "project_name": spec["project_name"],
                "developer_name": spec["developer_name"],
                "development_type": spec["development_type"],
                "zoning": spec["zoning"],
                "road_width_m": spec["road_width_m"],
                "plot_area_sqm": spec["plot_area_sqm"],
                "base_fsi": spec["base_fsi"],
                "incentive_or_paid_fsi": spec["incentive_or_paid_fsi"],
                "tdr_fsi": spec["tdr_fsi"],
                "fungible_ancillary_fsi": spec["fungible_ancillary_fsi"],
                "total_sanctioned_fsi": total_fsi,
                "total_sanctioned_bua_sqft": total_sanctioned_bua_sqft,
                "existing_members_count": spec["existing_members_count"],
                "existing_carpet_sqft": spec["existing_carpet_sqft"],
                "member_extra_area_pct": spec["member_extra_area_pct"],
                "rehab_carpet_sqft": rehab_carpet_sqft,
                "rehab_bua_sqft": rehab_bua_sqft,
                "sale_bua_sqft": sale_bua_sqft,
                "efficiency_carpet_to_bua": efficiency_carpet_to_bua,
                "total_sale_rera_carpet_sqft": total_sale_rera_carpet_sqft,
                "residential_sale_carpet_sqft": res_carpet,
                "commercial_sale_carpet_sqft": comm_carpet,
                "launch_quarter": spec["launch_quarter"],
                "proposed_completion_quarter": proposed_completion_quarter,
                "project_duration_quarters": spec["duration_quarters"],
                "quarters_elapsed": quarters_elapsed,
                "construction_progress_pct": construction_progress_pct,
                "total_sale_units": total_sale_units,
                "booked_units": booked_units,
                "unsold_units": unsold_units,
                "inventory_sold_pct": inventory_sold_pct,
                "avg_quarterly_absorption_pct": avg_quarterly_absorption_pct,
                "unit_mix": unit_mix,
            }
        )

    return projects


def rr_rate_for_quarter(loc: dict[str, Any], quarter: str, asset_class: str) -> float:
    """Maharashtra Ready Reckoner (ASR) steps up every April 1 (Q2)."""
    q_idx = quarter_to_index(quarter)
    q_2025_q2 = quarter_to_index("2025-Q2")
    q_2026_q2 = quarter_to_index("2026-Q2")
    base = float(loc["rr_res_2025_q1"])
    if q_idx >= q_2026_q2:
        res_rr = base * 1.045 * 1.045
    elif q_idx >= q_2025_q2:
        res_rr = base * 1.045
    else:
        res_rr = base
    if asset_class == "Commercial/Retail":
        return round(res_rr * loc["rr_comm_mult"], -1)
    return round(res_rr, -1)


def build_igr_transactions(
    projects: list[dict[str, Any]], rng: random.Random
) -> list[dict[str, Any]]:
    quarters = [
        "2025-Q1", "2025-Q2", "2025-Q3", "2025-Q4",
        "2026-Q1", "2026-Q2", "2026-Q3", "2026-Q4",
    ]
    # Slight Q4 festive bump in transaction weights
    q_weights = [8, 8, 8, 11, 8, 8, 8, 11]  # sums to 70 per location!

    config_mult = {
        "1BHK": 0.97,
        "2BHK": 1.00,
        "3BHK": 1.035,
        "4BHK": 1.075,
        "Retail": 1.38,
    }
    resale_carpet_defaults = {
        "MUM_BANDRA_W": [("2BHK", "Residential", 780), ("3BHK", "Residential", 1120), ("4BHK", "Residential", 1620), ("Retail", "Commercial/Retail", 420)],
        "MMR_THANE_W": [("1BHK", "Residential", 450), ("2BHK", "Residential", 670), ("3BHK", "Residential", 940), ("Retail", "Commercial/Retail", 360)],
        "PUN_KOTHRUD": [("1BHK", "Residential", 470), ("2BHK", "Residential", 710), ("3BHK", "Residential", 1010), ("Retail", "Commercial/Retail", 380)],
    }

    transactions: list[dict[str, Any]] = []
    q_2025_q1_idx = quarter_to_index("2025-Q1")

    for loc_id, loc in LOCATIONS.items():
        loc_projects = [p for p in projects if p["location_id"] == loc_id]
        # Build exact list of 70 quarters per location
        loc_quarters: list[str] = []
        for q, count in zip(quarters, q_weights):
            loc_quarters.extend([q] * count)

        # Assign ~45 Primary Sales, ~25 Resales across those 70 records
        txn_types = ["Primary Sale"] * 45 + ["Resale"] * 25
        rng.shuffle(txn_types)
        paired = list(zip(loc_quarters, txn_types))
        paired.sort(key=lambda x: x[0])

        seq = 1
        for quarter, txn_type in paired:
            q_idx = quarter_to_index(quarter)
            years_since_start = (q_idx - q_2025_q1_idx) / 4.0
            esc_factor = (1.0 + loc["annual_escalation"]) ** years_since_start

            if txn_type == "Primary Sale":
                eligible = [
                    p for p in loc_projects
                    if quarter_to_index(p["launch_quarter"]) <= q_idx
                ]
                if not eligible:
                    eligible = loc_projects
                proj = rng.choice(eligible)
                unit_weights = [u["booked_units"] for u in proj["unit_mix"]]
                picked_unit = rng.choices(proj["unit_mix"], weights=unit_weights, k=1)[0]
                rera_id = proj["rera_id"]
                project_name = proj["project_name"]
                config = picked_unit["config"]
                asset_class = picked_unit["asset_class"]
                carpet_sqft = round(picked_unit["avg_carpet_sqft"] * rng.uniform(0.96, 1.04))
                primary_factor = 1.0
            else:
                rera_id = None
                project_name = rng.choice(loc["resale_buildings"])
                config, asset_class, base_c = rng.choices(
                    resale_carpet_defaults[loc_id],
                    weights=[0.35, 0.40, 0.15, 0.10],
                    k=1,
                )[0]
                carpet_sqft = round(base_c * rng.uniform(0.93, 1.07))
                primary_factor = loc["resale_discount"]

            if asset_class == "Commercial/Retail":
                floor_number = rng.choice([0, 1])
                floor_band = "Ground/Podium (0-1)"
                floor_mult = 1.04 if floor_number == 0 else 0.96
            else:
                floor_number = rng.randint(1, 22 if loc_id != "PUN_KOTHRUD" else 16)
                if floor_number <= 5:
                    floor_band = "Low (1-5)"
                    floor_mult = 0.97
                elif floor_number <= 12:
                    floor_band = "Mid (6-12)"
                    floor_mult = 1.00
                else:
                    floor_band = "High (13+)"
                    floor_mult = 1.045

            rr_rate = rr_rate_for_quarter(loc, quarter, asset_class)
            noise = max(0.91, min(1.09, rng.gauss(1.0, 0.032)))

            raw_rate = (
                loc["base_primary_res_2025_q1"]
                * esc_factor
                * config_mult[config]
                * floor_mult
                * primary_factor
                * noise
            )
            # Enforce realistic floor above RR (at least 1.18x RR)
            raw_rate = max(raw_rate, rr_rate * 1.18)

            agreement_value_inr = int(round((carpet_sqft * raw_rate) / 1000.0) * 1000)
            rate_per_sqft_carpet = round(agreement_value_inr / carpet_sqft, 2)
            market_to_rr_multiple = round(rate_per_sqft_carpet / rr_rate, 2)

            # Stamp duty (Maharashtra: 1% rebate for women buyers on residential)
            if asset_class == "Residential" and rng.random() < 0.25:
                stamp_duty_pct = round(loc["stamp_duty_base"] - 0.01, 2)
            else:
                stamp_duty_pct = loc["stamp_duty_base"]

            rr_valuation = round(carpet_sqft * rr_rate)
            dutiable_value = max(agreement_value_inr, rr_valuation)
            stamp_duty_paid_inr = int(round(dutiable_value * stamp_duty_pct))
            registration_fee_inr = 30000

            reg_date = random_date_in_quarter(quarter, rng)
            year_part = quarter.split("-")[0]
            txn_id = f"IGR-{loc['doc_prefix']}-{year_part}-{seq:04d}"
            doc_no = f"{loc['doc_prefix']}/{year_part}/{1000 + seq * 17}"

            transactions.append(
                {
                    "txn_id": txn_id,
                    "document_number": doc_no,
                    "sro_office": loc["sro_office"],
                    "registration_date": reg_date,
                    "quarter": quarter,
                    "location_id": loc_id,
                    "micro_market": loc["micro_market"],
                    "transaction_type": txn_type,
                    "rera_id": rera_id,
                    "project_name": project_name,
                    "asset_class": asset_class,
                    "configuration": config,
                    "floor_number": floor_number,
                    "floor_band": floor_band,
                    "rera_carpet_sqft": carpet_sqft,
                    "ready_reckoner_rate_sqft": rr_rate,
                    "agreement_value_inr": agreement_value_inr,
                    "rate_per_sqft_carpet": rate_per_sqft_carpet,
                    "market_to_rr_multiple": market_to_rr_multiple,
                    "stamp_duty_pct": stamp_duty_pct,
                    "stamp_duty_paid_inr": stamp_duty_paid_inr,
                    "registration_fee_inr": registration_fee_inr,
                }
            )
            seq += 1

    # Sort chronologically then by location
    transactions.sort(key=lambda t: (t["location_id"], t["registration_date"], t["txn_id"]))
    return transactions


# ---------------------------------------------------------------------------
# Export & Validation
# ---------------------------------------------------------------------------

def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def validate_and_summarize(
    projects: list[dict[str, Any]], transactions: list[dict[str, Any]]
) -> None:
    rera_map = {p["rera_id"]: p for p in projects}

    # 1. RERA mathematical invariants
    for p in projects:
        assert math.isclose(
            p["total_sanctioned_bua_sqft"],
            p["rehab_bua_sqft"] + p["sale_bua_sqft"],
            abs_tol=0.05,
        ), f"BUA mismatch in {p['rera_id']}"
        assert p["sale_bua_sqft"] > 0
        assert sum(u["units"] for u in p["unit_mix"]) == p["total_sale_units"]
        assert sum(u["booked_units"] for u in p["unit_mix"]) == p["booked_units"]
        assert p["booked_units"] + p["unsold_units"] == p["total_sale_units"]
        mix_carpet = sum(u["units"] * u["avg_carpet_sqft"] for u in p["unit_mix"])
        assert math.isclose(mix_carpet, p["total_sale_rera_carpet_sqft"], abs_tol=1.0)

    # 2. IGR referential & valuation invariants
    for t in transactions:
        if t["transaction_type"] == "Primary Sale":
            assert t["rera_id"] in rera_map, f"Orphan rera_id {t['rera_id']}"
            proj = rera_map[t["rera_id"]]
            assert t["location_id"] == proj["location_id"]
            assert quarter_to_index(t["quarter"]) >= quarter_to_index(proj["launch_quarter"]), (
                f"Txn {t['txn_id']} in {t['quarter']} predates launch {proj['launch_quarter']}"
            )
            proj_configs = {u["config"] for u in proj["unit_mix"]}
            assert t["configuration"] in proj_configs
        else:
            assert t["rera_id"] is None
        assert t["agreement_value_inr"] >= t["rera_carpet_sqft"] * t["ready_reckoner_rate_sqft"]

    print(f"Validation PASSED: {len(projects)} RERA projects, {len(transactions)} IGR transactions.\n")
    print("Location Summary Signals (Derived from Synthetic IGR + RERA):")
    print("-" * 105)
    print(
        f"{'Location':<28} | {'Prim Med':>10} | {'Resale Med':>10} | {'YoY Esc':>8} | "
        f"{'Q4-26 RR':>9} | {'Eff Ratio':>9} | {'Qtr Absorp':>10}"
    )
    print("-" * 105)

    for loc_id, loc in LOCATIONS.items():
        loc_txns = [t for t in transactions if t["location_id"] == loc_id and t["asset_class"] == "Residential"]
        prim_rates = [t["rate_per_sqft_carpet"] for t in loc_txns if t["transaction_type"] == "Primary Sale"]
        resale_rates = [t["rate_per_sqft_carpet"] for t in loc_txns if t["transaction_type"] == "Resale"]
        y2025 = [t["rate_per_sqft_carpet"] for t in loc_txns if t["quarter"].startswith("2025") and t["transaction_type"] == "Primary Sale"]
        y2026 = [t["rate_per_sqft_carpet"] for t in loc_txns if t["quarter"].startswith("2026") and t["transaction_type"] == "Primary Sale"]
        yoy_esc = ((statistics.median(y2026) / statistics.median(y2025)) - 1.0) * 100.0
        q4_rr = rr_rate_for_quarter(loc, "2026-Q4", "Residential")

        loc_projs = [p for p in projects if p["location_id"] == loc_id]
        mean_eff = statistics.mean(p["efficiency_carpet_to_bua"] for p in loc_projs)
        mean_abs = statistics.mean(p["avg_quarterly_absorption_pct"] for p in loc_projs)

        print(
            f"{loc['micro_market']:<28} | "
            f"₹{statistics.median(prim_rates):>8,.0f} | "
            f"₹{statistics.median(resale_rates):>8,.0f} | "
            f"{yoy_esc:>6.2f}% | "
            f"₹{q4_rr:>7,.0f} | "
            f"{mean_eff:>8.3f} | "
            f"{mean_abs:>8.2f}%"
        )
    print("-" * 105)


def main() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    rng = random.Random(SEED)

    projects = build_rera_projects(rng)
    transactions = build_igr_transactions(projects, rng)
    validate_and_summarize(projects, transactions)

    # Write JSON files
    (DATA_DIR / "rera_projects.json").write_text(
        json.dumps(projects, indent=2), encoding="utf-8"
    )
    (DATA_DIR / "igr_transactions.json").write_text(
        json.dumps(transactions, indent=2), encoding="utf-8"
    )

    # Write flattened RERA projects CSV
    project_fields = [k for k in projects[0].keys() if k != "unit_mix"]
    flat_projects = [{k: p[k] for k in project_fields} for p in projects]
    write_csv(DATA_DIR / "rera_projects.csv", flat_projects, project_fields)

    # Write RERA unit_mix CSV
    unit_rows: list[dict[str, Any]] = []
    for p in projects:
        for u in p["unit_mix"]:
            unit_rows.append(
                {
                    "rera_id": p["rera_id"],
                    "location_id": p["location_id"],
                    "project_name": p["project_name"],
                    **u,
                }
            )
    write_csv(
        DATA_DIR / "rera_unit_mix.csv",
        unit_rows,
        ["rera_id", "location_id", "project_name", "config", "asset_class", "units", "avg_carpet_sqft", "booked_units"],
    )

    # Write IGR transactions CSV
    igr_fields = list(transactions[0].keys())
    write_csv(DATA_DIR / "igr_transactions.csv", transactions, igr_fields)

    # Write Market Demand Curves & Collection Templates (derived from synthetic IGR + RERA)
    elasticity_map = {
        "1BHK": -2.20,
        "2BHK": -1.95,
        "3BHK": -1.60,
        "4BHK": -1.15,
        "Retail": -1.50,
    }
    demand_curves: dict[str, Any] = {}
    for loc_id, loc in LOCATIONS.items():
        loc_projs = [p for p in projects if p["location_id"] == loc_id]
        loc_txns = [
            t for t in transactions if t["location_id"] == loc_id and t["transaction_type"] == "Primary Sale"
        ]
        mean_abs = statistics.mean(p["avg_quarterly_absorption_pct"] for p in loc_projs)
        cfg_curves: dict[str, Any] = {}
        for cfg in ("1BHK", "2BHK", "3BHK", "4BHK", "Retail"):
            cfg_txns = [t for t in loc_txns if t["configuration"] == cfg]
            cfg_units = [u for p in loc_projs for u in p["unit_mix"] if u["config"] == cfg]
            if cfg_units:
                tot_u = sum(u["units"] for u in cfg_units)
                tot_b = sum(u["booked_units"] for u in cfg_units)
                booked_ratio = (tot_b / tot_u) if tot_u > 0 else 0.7
                avg_carpet = sum(u["units"] * u["avg_carpet_sqft"] for u in cfg_units) / max(tot_u, 1)
            else:
                booked_ratio = 0.65
                avg_carpet = {"1BHK": 510.0, "2BHK": 760.0, "3BHK": 1120.0, "4BHK": 1720.0, "Retail": 460.0}[cfg]

            if cfg_txns:
                med_rate = statistics.median(t["rate_per_sqft_carpet"] for t in cfg_txns)
            else:
                res_rates = [t["rate_per_sqft_carpet"] for t in loc_txns if t["asset_class"] == "Residential"]
                comm_rates = [t["rate_per_sqft_carpet"] for t in loc_txns if t["asset_class"] == "Commercial/Retail"]
                base_r = statistics.median(comm_rates) if (cfg == "Retail" and comm_rates) else statistics.median(res_rates)
                mult = {"1BHK": 0.96, "2BHK": 1.00, "3BHK": 1.03, "4BHK": 1.08, "Retail": 1.35}[cfg]
                med_rate = base_r * mult

            # Scale configuration absorption around RERA project mean using booked_ratio
            rel_speed = min(1.30, max(0.75, 0.70 + 0.45 * booked_ratio))
            cfg_qtr_abs = round(mean_abs * rel_speed, 2)
            sweet_ticket_cr = round((avg_carpet * med_rate) / 10_000_000.0, 2)

            cfg_curves[cfg] = {
                "sweet_spot_carpet_sqft": round(avg_carpet, 0),
                "igr_median_rate_sqft": round(med_rate, 0),
                "sweet_spot_ticket_cr": sweet_ticket_cr,
                "base_qtr_absorption_pct": cfg_qtr_abs,
                "price_elasticity": elasticity_map[cfg],
                "historical_booked_pct": round(booked_ratio * 100.0, 1),
            }
        demand_curves[loc_id] = {
            "micro_market": loc["micro_market"],
            "mean_project_qtr_absorption_pct": round(mean_abs, 2),
            "configurations": cfg_curves,
        }

    collection_templates = [
        {
            "id": "rera_clp",
            "label": "Standard RERA CLP",
            "subtitle": "10% Booking · 85% Construction S-Curve · 5% OC",
            "booking_pct": 0.10,
            "construction_pct": 0.85,
            "oc_pct": 0.05,
        },
        {
            "id": "possession_20_80",
            "label": "20:80 Possession-Linked",
            "subtitle": "20% Booking · 0% Construction · 80% OC",
            "booking_pct": 0.20,
            "construction_pct": 0.00,
            "oc_pct": 0.80,
        },
        {
            "id": "front_loaded",
            "label": "Fast-Track Front-Loaded",
            "subtitle": "25% Booking · 70% Construction S-Curve · 5% OC",
            "booking_pct": 0.25,
            "construction_pct": 0.70,
            "oc_pct": 0.05,
        },
        {
            "id": "uniform",
            "label": "Uniform on Booking",
            "subtitle": "100% Collected in Booking Quarter",
            "booking_pct": 1.00,
            "construction_pct": 0.00,
            "oc_pct": 0.00,
        },
    ]

    (DATA_DIR / "market_demand_curves.json").write_text(
        json.dumps(
            {
                "demand_curves": demand_curves,
                "collection_templates": collection_templates,
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    print(f"\nFiles written to: {DATA_DIR}")


if __name__ == "__main__":
    main()
