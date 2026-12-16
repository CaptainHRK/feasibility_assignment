"""
Groq LLM Copilot for Section 1:
  1. parse_site_brief(): Extracts structured Section 1 fields from natural-language site notes.
  2. generate_site_precheck(): Synthesizes deterministic site & IGR/RERA numbers into a 3-bullet IC sanity check.

Uses GROQ_API_KEY and GROQ_MODEL from .env, with safe deterministic fallbacks if offline.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

import requests
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b").strip()
GROQ_BASE_URL = os.getenv("GROQ_BASE_URL", "https://api.groq.com/openai/v1").strip().rstrip("/")


def _call_groq_json(system_prompt: str, user_prompt: str, temperature: float = 0.1) -> dict[str, Any]:
    if not GROQ_API_KEY:
        raise RuntimeError("GROQ_API_KEY missing in environment.")

    url = f"{GROQ_BASE_URL}/chat/completions"
    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": GROQ_MODEL,
        "temperature": temperature,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    resp = requests.post(url, headers=headers, json=payload, timeout=20)
    resp.raise_for_status()
    data = resp.json()
    content = data["choices"][0]["message"]["content"]
    return json.loads(content)


def _fallback_parse_brief(text: str) -> dict[str, Any]:
    lower = text.lower()
    scenario = "redevelopment" if any(k in lower for k in ("redevelop", "society", "member", "tenant", "chsl", "rehab")) else "greenfield"

    if "bandra" in lower or "pali" in lower or "carter" in lower:
        location_id = "MUM_BANDRA_W"
    elif "thane" in lower or "pokhran" in lower or "upvan" in lower:
        location_id = "MMR_THANE_W"
    elif "kothrud" in lower or "pune" in lower or "karve" in lower or "paud" in lower:
        location_id = "PUN_KOTHRUD"
    else:
        location_id = "MUM_BANDRA_W"

    zoning = "Mixed" if "mixed" in lower or "retail" in lower else ("Commercial" if "commercial" in lower else "Residential")

    plot_sqm = None
    sqm_match = re.search(r"([\d,]+(?:\.\d+)?)\s*(?:sq\.?\s*m|sqm|square meter)", lower)
    sqft_match = re.search(r"([\d,]+(?:\.\d+)?)\s*(?:sq\.?\s*ft|sqft|square feet)\s*(?:plot|land)", lower)
    acre_match = re.search(r"([\d,]+(?:\.\d+)?)\s*acre", lower)
    if sqm_match:
        plot_sqm = float(sqm_match.group(1).replace(",", ""))
    elif sqft_match:
        plot_sqm = round(float(sqft_match.group(1).replace(",", "")) / 10.7639, 1)
    elif acre_match:
        plot_sqm = round(float(acre_match.group(1).replace(",", "")) * 4046.86, 1)

    road_m = None
    road_match = re.search(r"([\d.]+)\s*(?:m|meter|metre)s?\s*(?:wide\s*)?road|road\s*(?:width\s*(?:of\s*)?)?([\d.]+)\s*m", lower)
    if road_match:
        road_m = float(road_match.group(1) or road_match.group(2))

    members = None
    mem_match = re.search(r"(\d+)\s*(?:existing\s*)?(?:members|tenants|flats|families)", lower)
    if mem_match:
        members = int(mem_match.group(1))

    carpet = None
    carp_match = re.search(r"([\d,]+(?:\.\d+)?)\s*(?:sq\.?\s*ft|sqft)\s*(?:existing\s*)?(?:carpet|rehab)", lower)
    if carp_match:
        carpet = float(carp_match.group(1).replace(",", ""))

    acq = "outright"
    share_pct = None
    if "revenue share" in lower or ("jv" in lower and "area" not in lower) or "jda" in lower:
        acq = "jv_revenue_share"
    elif "area share" in lower:
        acq = "jv_area_share"
    share_m = re.search(r"(\d+(?:\.\d+)?)\s*%\s*(?:revenue|area)?\s*share", lower)
    if share_m:
        share_pct = float(share_m.group(1))

    return {
        "scenario": scenario,
        "location_id": location_id,
        "project_name": None,
        "plot_area_sqm": plot_sqm,
        "road_width_m": road_m,
        "zoning": zoning,
        "acquisition_structure": acq if scenario == "greenfield" else None,
        "landowner_share_pct": share_pct,
        "land_cost_cr": None,
        "existing_members_count": members,
        "existing_carpet_sqft": carpet,
        "society_category": "Standard CHSL" if scenario == "redevelopment" else None,
        "extraction_notes": "Parsed using deterministic fallback extractor (Groq unavailable).",
        "ai_provider": "fallback_parser",
    }


def parse_site_brief(brief_text: str) -> dict[str, Any]:
    text = (brief_text or "").strip()
    if not text:
        raise ValueError("Please enter a site description or deal brief.")

    system_prompt = """You are a real estate deal intake extractor for an Indian (Maharashtra) feasibility model.
Extract structured Section 1 parameters from the user's brief and return ONLY valid JSON with these exact keys:
{
  "scenario": "greenfield" | "redevelopment",
  "location_id": "MUM_BANDRA_W" | "MMR_THANE_W" | "PUN_KOTHRUD",
  "project_name": string or null,
  "plot_area_sqm": number or null (convert sqft to sqm using /10.7639, acres using *4046.86),
  "road_width_m": number or null (convert feet to meters using *0.3048 if given in ft),
  "zoning": "Residential" | "Commercial" | "Mixed",
  "acquisition_structure": "outright" | "jv_revenue_share" | "jv_area_share" | null (only for greenfield),
  "land_cost_cr": number or null (in INR Crores, only for greenfield outright),
  "landowner_share_pct": number or null (0-100, only for JV),
  "existing_members_count": integer or null (only for redevelopment),
  "existing_carpet_sqft": number or null (total existing carpet area in sqft, only for redevelopment),
  "society_category": "Standard CHSL" | "Old / Dilapidated (>30 yrs)" | "Tenanted / Cessed" | null,
  "extraction_notes": short 1-sentence note on any unit conversions or assumptions made
}
Map Mumbai/Bandra/Pali/Carter to MUM_BANDRA_W, Thane/Pokhran/Majiwada to MMR_THANE_W, Pune/Kothrud/Karve/Paud to PUN_KOTHRUD.
If a value is not mentioned, return null rather than guessing."""

    try:
        parsed = _call_groq_json(system_prompt, text, temperature=0.05)
        # Validate / sanitize enums
        if parsed.get("scenario") not in ("greenfield", "redevelopment"):
            parsed["scenario"] = "redevelopment" if parsed.get("existing_members_count") else "greenfield"
        if parsed.get("location_id") not in ("MUM_BANDRA_W", "MMR_THANE_W", "PUN_KOTHRUD"):
            parsed["location_id"] = "MUM_BANDRA_W"
        if parsed.get("zoning") not in ("Residential", "Commercial", "Mixed"):
            parsed["zoning"] = "Residential"
        if parsed["scenario"] == "greenfield" and parsed.get("acquisition_structure") not in (
            "outright",
            "jv_revenue_share",
            "jv_area_share",
        ):
            parsed["acquisition_structure"] = "outright"
        parsed["ai_provider"] = f"groq ({GROQ_MODEL})"
        return parsed
    except Exception as exc:
        fb = _fallback_parse_brief(text)
        fb["extraction_notes"] = f"{fb['extraction_notes']} ({type(exc).__name__})"
        return fb


def generate_site_precheck(eval_result: dict[str, Any]) -> dict[str, Any]:
    cp = eval_result.get("checkpoint") or {}
    mc = eval_result.get("market_context") or {}
    igr = mc.get("igr_summary") or {}
    rera = mc.get("rera_summary") or {}
    fsi = cp.get("fsi_preview") or {}
    bm = cp.get("branch_metrics") or {}

    system_prompt = """You are an Investment Committee Real Estate Analyst in Maharashtra, India.
Given strictly verified deterministic site metrics and IGR/RERA market benchmarks, return ONLY valid JSON:
{
  "verdict_badge": "Strong Fit" | "Proceed with Caution" | "High Risk",
  "site_fit": "1 concise sentence comparing plot scale and IGR price (in INR/sq.ft) + RERA quarterly absorption (%) in that micro-market",
  "regulatory_headroom": "1 concise sentence evaluating max FSI ceiling, road width, and redevelopment free-sale BUA headroom (%) or land cost per BUA (INR/sq.ft)",
  "commercial_risk": "1 concise sentence flagging the biggest Section 1 commercial/execution risk or recommended lever for Section 2"
}
Rules:
- Use ONLY the numbers provided in the JSON input. Do not invent external figures.
- Treat primary_res_median_sqft, resale_res_median_sqft, and latest_rr_res_sqft strictly as PRICES in INR per sq. ft. (e.g. ₹64,128/sq.ft), NEVER as floor area.
- Do NOT compute carpet-to-BUA efficiency from existing_carpet_sqft / est_max_bua_sqft; efficiency is set in Section 3 from rera_benchmarks.mean_efficiency_ratio."""

    user_prompt = json.dumps(
        {
            "scenario": cp.get("scenario"),
            "micro_market": cp.get("micro_market"),
            "regime": cp.get("regime"),
            "plot_area_sqm": cp.get("plot_area_sqm"),
            "plot_area_sqft": cp.get("plot_area_sqft"),
            "road_width_m": cp.get("road_width_m"),
            "zoning": cp.get("zoning"),
            "fsi_preview": fsi,
            "branch_metrics": bm,
            "igr_price_benchmarks_inr_per_sqft": {
                "primary_res_median_inr_per_sqft": igr.get("primary_res_median_sqft"),
                "resale_res_median_inr_per_sqft": igr.get("resale_res_median_sqft"),
                "latest_rr_res_inr_per_sqft": igr.get("latest_rr_res_sqft"),
                "yoy_price_escalation_pct": igr.get("yoy_escalation_pct"),
            },
            "rera_benchmarks": {
                "mean_efficiency_ratio": rera.get("mean_efficiency_ratio"),
                "mean_quarterly_absorption_pct": rera.get("mean_quarterly_absorption_pct"),
            },
            "warnings": eval_result.get("warnings", []),
        },
        indent=2,
    )

    try:
        out = _call_groq_json(system_prompt, user_prompt, temperature=0.2)
        if out.get("verdict_badge") not in ("Strong Fit", "Proceed with Caution", "High Risk"):
            out["verdict_badge"] = "Proceed with Caution"
        out["ai_provider"] = f"groq ({GROQ_MODEL})"
        return out
    except Exception:
        # Clean deterministic fallback
        if cp.get("scenario") == "redevelopment":
            status = bm.get("viability_status", "tight")
            badge = "Strong Fit" if status == "healthy" else ("Proceed with Caution" if status == "tight" else "High Risk")
            headroom = (
                f"Under {cp.get('regime')}, {cp.get('road_width_m')}m road unlocks up to {fsi.get('max_potential_fsi')} FSI, "
                f"leaving {bm.get('free_sale_headroom_pct')}% estimated free-sale BUA after member entitlements."
            )
            risk = "Watch transit rent bleed and extra area % escalation in Section 2—every +5% extra area compresses saleable inventory."
        else:
            gdv_pct = bm.get("land_to_gdv_pct")
            badge = "High Risk" if (gdv_pct and gdv_pct > 48) else "Strong Fit"
            headroom = (
                f"{cp.get('road_width_m')}m road supports up to {fsi.get('max_potential_fsi')} FSI "
                f"({fsi.get('est_max_bua_sqft'):,.0f} sq. ft. max BUA)."
            )
            risk = (
                f"Outright land accounts for {gdv_pct}% of gross value; compare against JV structure for Peak Funding efficiency."
                if bm.get("acquisition_structure") == "outright"
                else f"JV structure ({bm.get('landowner_share_pct')}% landowner share) preserves ₹{bm.get('upfront_savings_vs_outright_cr')} Cr upfront capital."
            )

        return {
            "verdict_badge": badge,
            "site_fit": (
                f"{cp.get('plot_area_sqm'):,.0f} sq. m. {cp.get('zoning')} plot in {cp.get('micro_market')} aligns with local "
                f"IGR primary pricing (₹{igr.get('primary_res_median_sqft'):,.0f}/sq. ft.) and {rera.get('mean_quarterly_absorption_pct')}% quarterly RERA absorption."
            ),
            "regulatory_headroom": headroom,
            "commercial_risk": risk,
            "ai_provider": "deterministic_fallback",
        }


def generate_section2_analysis(eval_s2: dict[str, Any]) -> dict[str, Any]:
    cp = eval_s2.get("checkpoint") or {}
    s1_eval = eval_s2.get("section1_eval") or {}
    igr = (s1_eval.get("market_context") or {}).get("igr_summary") or {}
    aw = cp.get("area_waterfall") or {}
    stat = cp.get("statutory_outflows") or {}
    mem = cp.get("member_outflows") or {}

    system_prompt = """You are a Senior Real Estate Financial Modeler in Maharashtra, India.
Given strictly verified deterministic Section 2 FSI & Entitlement numbers, return ONLY valid JSON:
{
  "verdict_badge": "Optimal FSI Stack" | "Tight Headroom" | "Over-Committed",
  "fsi_efficiency": "1 concise sentence evaluating FSI utilization and statutory FSI/TDR premium cost per saleable sq.ft against local IGR selling price (INR/sq.ft)",
  "entitlement_impact": "1 concise sentence analyzing free-sale BUA share and member rehab/upfront cash burden (or statutory burden for greenfield)",
  "recommended_lever": "1 actionable recommendation before moving to Section 3 Product Mix"
}
Rules:
- Use ONLY the numbers provided in the prompt.
- Note that all *_cr fields are in INR Crores, and primary_res_median_inr_per_sqft is a selling PRICE in INR/sq.ft carpet."""

    user_prompt = json.dumps(
        {
            "scenario": cp.get("scenario"),
            "micro_market": cp.get("micro_market"),
            "regime": cp.get("regime"),
            "fsi_stack": cp.get("fsi_stack"),
            "area_waterfall": {
                "total_permissible_bua_sqft": aw.get("total_permissible_bua_sqft"),
                "rehab_bua_sqft": aw.get("rehab_bua_sqft"),
                "net_sale_bua_sqft": aw.get("net_sale_bua_sqft"),
                "sale_share_pct": aw.get("sale_share_pct"),
                "est_sale_rera_carpet_sqft": aw.get("est_sale_rera_carpet_sqft"),
            },
            "statutory_outflows_cr": stat,
            "member_outflows_cr": mem,
            "combined_commitment_cr": cp.get("combined_commitment_cr"),
            "commitment_per_sale_bua_inr_sqft": cp.get("commitment_per_sale_bua_sqft"),
            "igr_primary_res_median_inr_per_sqft": igr.get("primary_res_median_sqft"),
            "tradeoff_table": cp.get("tradeoff_table"),
            "warnings": eval_s2.get("warnings", []),
        },
        indent=2,
    )

    try:
        out = _call_groq_json(system_prompt, user_prompt, temperature=0.2)
        if out.get("verdict_badge") not in ("Optimal FSI Stack", "Tight Headroom", "Over-Committed"):
            out["verdict_badge"] = "Tight Headroom"
        out["ai_provider"] = f"groq ({GROQ_MODEL})"
        return out
    except Exception:
        sale_share = aw.get("sale_share_pct", 100.0)
        if cp.get("scenario") == "redevelopment":
            badge = "Optimal FSI Stack" if sale_share >= 48 else ("Tight Headroom" if sale_share >= 35 else "Over-Committed")
            ent_msg = (
                f"Developer retains {sale_share}% free-sale BUA ({aw.get('net_sale_bua_sqft'):,.0f} sq. ft.), while member commitments "
                f"total ₹{mem.get('total_member_outflows_cr')} Cr (₹{mem.get('q0_upfront_member_outflows_cr')} Cr upfront at Q0)."
            )
            lever = "Test -5% extra area or ensure full TDR loading before locking unit sizes in Section 3."
        else:
            badge = "Optimal FSI Stack"
            ent_msg = (
                f"Full {aw.get('net_sale_bua_sqft'):,.0f} sq. ft. BUA (~{aw.get('est_sale_rera_carpet_sqft'):,.0f} sq. ft. est. carpet) "
                f"is available for sale with ₹{stat.get('total_fsi_tdr_premium_cr')} Cr in statutory FSI/TDR premiums."
            )
            lever = "Validate whether higher commercial/retail mix in Section 3 offsets the blended fungible premium."

        return {
            "verdict_badge": badge,
            "fsi_efficiency": (
                f"Total FSI of {cp.get('fsi_stack', {}).get('total_sanctioned_fsi')}x carries combined statutory & entitlement "
                f"commitments of ₹{cp.get('commitment_per_sale_bua_sqft'):,.0f}/sq. ft. BUA vs. ₹{igr.get('primary_res_median_sqft'):,.0f}/sq. ft. IGR carpet pricing."
            ),
            "entitlement_impact": ent_msg,
            "recommended_lever": lever,
            "ai_provider": "deterministic_fallback",
        }


def generate_section3_analysis(eval_s3: dict[str, Any]) -> dict[str, Any]:
    cp = eval_s3.get("checkpoint") or {}
    area = cp.get("area_statement") or {}
    mix = cp.get("unit_mix") or []
    ms = cp.get("mix_summary") or {}
    s2_eval = eval_s3.get("section2_eval") or {}
    rera = ((s2_eval.get("section1_eval") or {}).get("market_context") or {}).get("rera_summary") or {}

    active_rows = [
        {
            "config": r["config"],
            "share_pct": r["share_pct"],
            "units": r["units"],
            "avg_carpet_sqft": r["avg_carpet_sqft"],
            "avg_ticket_cr": r["avg_ticket_cr"],
        }
        for r in mix
        if r.get("active")
    ]

    system_prompt = """You are a Real Estate Product Strategy & Absorption Analyst in Maharashtra, India.
Given strictly verified deterministic Section 3 Product Mix & Area Statement numbers, return ONLY valid JSON:
{
  "verdict_badge": "Market Aligned" | "Ticket Size Stretch" | "Adjust Mix",
  "mix_alignment": "1 concise sentence evaluating how the unit configuration mix and ticket sizes align with local RERA absorption velocity",
  "efficiency_note": "1 concise sentence evaluating Carpet-to-BUA efficiency and non-carpet BUA vs. net developer saleable RERA carpet",
  "pricing_outlook": "1 concise sentence noting the IGR-implied base GDV and suggested velocity/pricing lever for Sections 4 & 5"
}
Rules: Use ONLY numbers provided in the JSON input. All *_cr values are INR Crores."""

    user_prompt = json.dumps(
        {
            "micro_market": cp.get("micro_market"),
            "scenario": cp.get("scenario"),
            "zoning": cp.get("zoning"),
            "acquisition_structure": cp.get("acquisition_structure"),
            "area_statement": {
                "developer_sale_bua_sqft": area.get("developer_sale_bua_sqft"),
                "res_efficiency": area.get("res_efficiency"),
                "net_dev_saleable_carpet_sqft": area.get("net_dev_saleable_carpet_sqft"),
                "non_carpet_common_bua_sqft": area.get("non_carpet_common_bua_sqft"),
                "landowner_area_share_pct": area.get("landowner_area_share_pct"),
            },
            "active_unit_mix": active_rows,
            "mix_summary": ms,
            "rera_mean_quarterly_absorption_pct": rera.get("mean_quarterly_absorption_pct"),
            "rera_mean_efficiency": rera.get("mean_efficiency_ratio"),
        },
        indent=2,
    )

    try:
        out = _call_groq_json(system_prompt, user_prompt, temperature=0.2)
        if out.get("verdict_badge") not in ("Market Aligned", "Ticket Size Stretch", "Adjust Mix"):
            out["verdict_badge"] = "Market Aligned"
        out["ai_provider"] = f"groq ({GROQ_MODEL})"
        return out
    except Exception:
        eff = area.get("res_efficiency", 0.72)
        return {
            "verdict_badge": "Market Aligned",
            "mix_alignment": (
                f"Configured {ms.get('total_units')} saleable units at ₹{ms.get('avg_ticket_cr')} Cr avg ticket "
                f"align with {cp.get('micro_market')} RERA absorption ({rera.get('mean_quarterly_absorption_pct')}%/qtr)."
            ),
            "efficiency_note": (
                f"Residential efficiency of {eff*100:.1f}% converts {area.get('developer_sale_bua_sqft'):,.0f} sf Sale BUA into "
                f"{area.get('net_dev_saleable_carpet_sqft'):,.0f} sf developer RERA carpet ({area.get('non_carpet_common_bua_sqft'):,.0f} sf circulation/common BUA)."
            ),
            "pricing_outlook": (
                f"Blended IGR realization of ₹{ms.get('blended_price_sqft'):,.0f}/sf implies base GDV of ₹{ms.get('indicative_gdv_cr')} Cr "
                f"before Section 4 construction costs and Section 5 price escalation."
            ),
            "ai_provider": "deterministic_fallback",
        }


def generate_section4_analysis(eval_s4: dict[str, Any]) -> dict[str, Any]:
    cp = eval_s4.get("checkpoint") or {}
    cb = cp.get("cost_breakdown") or {}
    q0 = cp.get("q0_cash_breakdown") or {}
    ue = cp.get("unit_economics") or {}

    system_prompt = """You are a Real Estate Development Cost & Underwriting Auditor in Maharashtra, India.
Given strictly verified deterministic Section 4 Cost Structure & Unit Economics numbers, return ONLY valid JSON:
{
  "verdict_badge": "Healthy Cushion" | "Tight Margin" | "Cost Heavy",
  "cost_cushion": "1 concise sentence comparing all_in_cost_per_dev_carpet_sqft against igr_blended_price_sqft and pre_finance_margin_pct",
  "cash_intensity": "1 concise sentence evaluating Q0 upfront cash outflow (q0_upfront_cash_cr) and major cost drivers (land vs rehab/member vs construction)",
  "financing_prep": "1 concise sentence advising how to calibrate debt/velocity in Section 5 based on this cost profile"
}
Rules: Use ONLY numbers provided in the JSON input. All *_cr fields are INR Crores; *_sqft fields are INR/sq.ft."""

    user_prompt = json.dumps(
        {
            "scenario": cp.get("scenario"),
            "micro_market": cp.get("micro_market"),
            "acquisition_structure": cp.get("acquisition_structure"),
            "cost_breakdown_cr": {
                "land_or_jda_cr": cb.get("land_or_jda_cr"),
                "total_statutory_cr": cb.get("total_statutory_cr"),
                "member_outflows_cr": cb.get("member_outflows_cr"),
                "rehab_total_const_cr": cb.get("rehab_total_const_cr"),
                "sale_total_const_cr": cb.get("sale_total_const_cr"),
                "est_marketing_cr": cb.get("est_marketing_cr"),
                "total_unlevered_cost_cr": cb.get("total_unlevered_cost_cr"),
            },
            "q0_upfront_cash_cr": q0.get("q0_upfront_cash_cr"),
            "unit_economics": ue,
            "warnings": eval_s4.get("warnings", []),
        },
        indent=2,
    )

    try:
        out = _call_groq_json(system_prompt, user_prompt, temperature=0.2)
        if out.get("verdict_badge") not in ("Healthy Cushion", "Tight Margin", "Cost Heavy"):
            out["verdict_badge"] = "Healthy Cushion"
        out["ai_provider"] = f"groq ({GROQ_MODEL})"
        return out
    except Exception:
        m_pct = ue.get("pre_finance_margin_pct", 0.0)
        badge = "Healthy Cushion" if m_pct >= 24 else ("Tight Margin" if m_pct >= 15 else "Cost Heavy")
        return {
            "verdict_badge": badge,
            "cost_cushion": (
                f"All-in pre-finance cost of ₹{ue.get('all_in_cost_per_dev_carpet_sqft'):,.0f}/sf leaves a "
                f"{m_pct}% unlevered margin cushion against ₹{ue.get('igr_blended_price_sqft'):,.0f}/sf IGR realization."
            ),
            "cash_intensity": (
                f"Total unlevered cost is ₹{cb.get('total_unlevered_cost_cr')} Cr, requiring ₹{q0.get('q0_upfront_cash_cr')} Cr "
                f"in Q0 upfront cash before sales collections start."
            ),
            "financing_prep": "Calibrate launch pre-sales % and debt-to-cost ratio in Section 5 to absorb Q0 cash and interest during construction.",
            "ai_provider": "deterministic_fallback",
        }


def generate_section5_analysis(eval_s5: dict[str, Any]) -> dict[str, Any]:
    cp = eval_s5.get("checkpoint") or {}
    rev = cp.get("revenue_summary") or {}
    cm = cp.get("cost_and_margin") or {}
    rf = cp.get("returns_and_funding") or {}
    hor = cp.get("horizon") or {}

    system_prompt = """You are a Real Estate Capital Markets & Cash Flow Strategist in Maharashtra, India.
Given strictly verified deterministic Section 5 Cash Flow, Financing, and IRR/NPV outputs, return ONLY valid JSON:
{
  "verdict_badge": "Investable" | "Borderline Hurdle" | "Sub-Hurdle",
  "return_profile": "1 concise sentence evaluating Project IRR, Equity IRR, NPV vs WACC, and Net Margin (%)",
  "velocity_and_debt": "1 concise sentence evaluating sellout quarters vs construction duration, Peak Equity Funding, and IDC drag",
  "optimization_tip": "1 actionable suggestion on pricing escalation, pre-sales, or debt sizing before moving to Section 6 Sensitivity"
}
Rules: Use ONLY numbers provided in the JSON input. All *_cr fields are INR Crores."""

    user_prompt = json.dumps(
        {
            "scenario": cp.get("scenario"),
            "micro_market": cp.get("micro_market"),
            "acquisition_structure": cp.get("acquisition_structure"),
            "horizon": hor,
            "revenue_summary": rev,
            "cost_and_margin": cm,
            "returns_and_funding": rf,
            "warnings": eval_s5.get("warnings", []),
        },
        indent=2,
    )

    try:
        out = _call_groq_json(system_prompt, user_prompt, temperature=0.2)
        if out.get("verdict_badge") not in ("Investable", "Borderline Hurdle", "Sub-Hurdle"):
            out["verdict_badge"] = "Investable"
        out["ai_provider"] = f"groq ({GROQ_MODEL})"
        return out
    except Exception:
        p_irr = rf.get("project_irr_pct")
        wacc = rf.get("wacc_hurdle_pa_pct", 15.0)
        badge = (
            "Investable"
            if (p_irr is not None and p_irr >= wacc + 2)
            else ("Borderline Hurdle" if (p_irr is not None and p_irr >= wacc) else "Sub-Hurdle")
        )
        return {
            "verdict_badge": badge,
            "return_profile": (
                f"Project IRR of {p_irr}% and Equity IRR of {rf.get('equity_irr_pct')}% yield ₹{rf.get('project_npv_cr')} Cr NPV "
                f"at {wacc}% WACC with a {cm.get('net_margin_pct')}% net profit margin."
            ),
            "velocity_and_debt": (
                f"Full sellout takes {hor.get('sellout_quarters')} quarters against {hor.get('construction_quarters')} construction quarters, "
                f"with ₹{rf.get('peak_equity_funding_cr')} Cr peak equity at {rf.get('equity_peak_quarter')} and ₹{cm.get('total_idc_cr')} Cr IDC."
            ),
            "optimization_tip": "Inspect the ±10% price/cost sensitivity matrix in Section 6 to verify downside IRR resilience.",
            "ai_provider": "deterministic_fallback",
        }


def generate_ic_memo(eval_s6: dict[str, Any]) -> dict[str, Any]:
    es = eval_s6.get("executive_summary") or {}
    area = es.get("area_statement") or {}
    rc = es.get("revenue_and_cost") or {}
    rf = es.get("returns_and_funding") or {}
    sm = es.get("sensitivity_matrix") or {}
    ts = es.get("track_stress") or {}
    mb = es.get("market_benchmarks") or {}
    igr = mb.get("igr_summary") or {}
    rera = mb.get("rera_summary") or {}

    # Extract key sensitivity corners (-10% price / +10% cost downside vs base)
    downside_cell = None
    upside_cell = None
    for row in sm.get("rows", []):
        for c in row.get("cells", []):
            if c.get("price_delta_pct") == -10 and c.get("cost_delta_pct") == 10:
                downside_cell = c
            elif c.get("price_delta_pct") == 10 and c.get("cost_delta_pct") == -10:
                upside_cell = c

    system_prompt = """You are the Chair of a Real Estate Investment Committee (IC) in Maharashtra, India.
Given strictly verified deterministic feasibility outputs, regulatory envelope norms, 5x5 sensitivity corners, track stress tests, and IGR/RERA benchmarks, return ONLY valid JSON:
{
  "ic_verdict": "APPROVE" | "CONDITIONAL APPROVE" | "PASS / RESTRUCTURE",
  "executive_thesis": "2 concise sentences summarizing area waterfall, escalated revenue, net margin, Project/Equity IRR, NPV, and Peak Equity Funding.",
  "market_grounding": "1 concise sentence citing the IGR transaction price/escalation and RERA absorption benchmarks supporting the underwriting.",
  "regulatory_note": "1 concise sentence summarizing FSI stack, parking bays, RG/setback or aviation NOC compliance from regulatory_envelope.",
  "downside_risk": "1 concise sentence analyzing the -10% price / +10% cost stress scenario and track-specific risk (rehab delay/extra area or land structure).",
  "conditions_or_next_step": "1 actionable IC condition or structural lever before capital commitment."
}
Rules: Use ONLY numbers present in the JSON input. All *_cr values are in INR Crores."""

    user_prompt = json.dumps(
        {
            "project_name": es.get("project_name"),
            "scenario": es.get("scenario"),
            "micro_market": es.get("micro_market"),
            "regime": es.get("regime"),
            "acquisition_structure": es.get("acquisition_structure"),
            "area_highlights": {
                "total_permissible_bua_sqft": area.get("total_permissible_bua_sqft"),
                "rehab_bua_sqft": area.get("rehab_bua_sqft"),
                "net_dev_saleable_carpet_sqft": area.get("net_dev_saleable_carpet_sqft"),
            },
            "regulatory_envelope": es.get("regulatory_envelope"),
            "revenue_and_cost": rc,
            "returns_and_funding": rf,
            "sensitivity_corners": {
                "severe_downside_minus10p_plus10c": downside_cell,
                "upside_plus10p_minus10c": upside_cell,
            },
            "track_stress": ts,
            "igr_summary": {
                "primary_res_median_sqft": igr.get("primary_res_median_sqft"),
                "yoy_escalation_pct": igr.get("yoy_escalation_pct"),
                "latest_rr_res_sqft": igr.get("latest_rr_res_sqft"),
            },
            "rera_summary": {
                "mean_efficiency_ratio": rera.get("mean_efficiency_ratio"),
                "mean_quarterly_absorption_pct": rera.get("mean_quarterly_absorption_pct"),
            },
        },
        indent=2,
    )

    try:
        out = _call_groq_json(system_prompt, user_prompt, temperature=0.2)
        if out.get("ic_verdict") not in ("APPROVE", "CONDITIONAL APPROVE", "PASS / RESTRUCTURE"):
            out["ic_verdict"] = "CONDITIONAL APPROVE"
        out["ai_provider"] = f"groq ({GROQ_MODEL})"
        return out
    except Exception:
        p_irr = rf.get("project_irr_pct") or 0.0
        wacc = rf.get("wacc_hurdle_pa_pct") or 15.0
        verdict = "APPROVE" if p_irr >= wacc + 4 else ("CONDITIONAL APPROVE" if p_irr >= wacc else "PASS / RESTRUCTURE")
        down_irr = downside_cell.get("equity_irr_pct") if downside_cell else "N/A"
        env = es.get("regulatory_envelope") or {}
        return {
            "ic_verdict": verdict,
            "executive_thesis": (
                f"{es.get('project_name')} delivers {area.get('net_dev_saleable_carpet_sqft'):,.0f} sf net developer RERA carpet, "
                f"₹{rc.get('dev_escalated_rev_cr')} Cr developer revenue, and {rc.get('net_margin_pct')}% net margin. "
                f"Project IRR of {p_irr}% and Equity IRR of {rf.get('equity_irr_pct')}% generate ₹{rf.get('project_npv_cr')} Cr NPV on ₹{rf.get('peak_equity_funding_cr')} Cr peak equity."
            ),
            "market_grounding": (
                f"Underwriting aligns with {es.get('micro_market')} IGR primary pricing (₹{igr.get('primary_res_median_sqft'):,.0f}/sf, +{igr.get('yoy_escalation_pct')}% YoY) "
                f"and {rera.get('mean_quarterly_absorption_pct')}% quarterly RERA absorption."
            ),
            "regulatory_note": (
                f"Estimated {env.get('estimated_floors', '—')} floors (~{env.get('estimated_height_m', '—')}m) require ~{env.get('required_parking_bays', '—')} full-building parking bays"
                + (" plus AAI aviation NOC." if env.get("aviation_noc_required") else ".")
            ),
            "downside_risk": (
                f"Under a severe -10% selling price and +10% construction cost shock, Equity IRR compresses to {down_irr}%."
            ),
            "conditions_or_next_step": "Lock pre-sales milestones and monitor construction timeline / cost escalation quarterly.",
            "ai_provider": "deterministic_fallback",
        }


def explain_optimizer_result(opt_result: dict[str, Any]) -> dict[str, Any]:
    """Generates a concise Groq rationale for the Ticket-Size & Product Mix Optimizer."""
    base = opt_result.get("baseline") or {}
    recs = opt_result.get("recommendations") or []
    compact = {
        "micro_market": opt_result.get("micro_market"),
        "candidates_tested": opt_result.get("candidates_tested"),
        "baseline": base,
        "top_recommendations": [
            {
                "badge": r.get("badge"),
                "strategy_label": r.get("strategy_label"),
                "price_delta_pct": r.get("price_delta_pct"),
                "base_res_price_sqft": r.get("base_res_price_sqft"),
                "quarterly_absorption_pct": r.get("quarterly_absorption_pct"),
                "avg_ticket_cr": r.get("avg_ticket_cr"),
                "equity_irr_pct": r.get("equity_irr_pct"),
                "project_npv_cr": r.get("project_npv_cr"),
                "peak_equity_funding_cr": r.get("peak_equity_funding_cr"),
            }
            for r in recs
        ],
    }

    system_prompt = """You are a Real Estate Product Mix & Pricing Strategist.
Given verified optimizer outputs grounded in synthetic IGR/RERA demand elasticity curves, return ONLY valid JSON:
{
  "headline": "1 concise sentence recommending the best mix/pricing balance vs current baseline.",
  "rationale": "1-2 concise sentences citing Equity IRR, NPV, Peak Equity, and elasticity-adjusted absorption speed."
}
Rules: Use ONLY numbers present in the JSON input."""

    try:
        out = _call_groq_json(system_prompt, json.dumps(compact, indent=2), temperature=0.2)
        out["ai_provider"] = f"groq ({GROQ_MODEL})"
        return out
    except Exception:
        top = recs[0] if recs else {}
        return {
            "headline": (
                f"{top.get('strategy_label', 'Recommended mix')} at {top.get('price_delta_pct', 0):+d}% pricing "
                f"lifts Equity IRR to {top.get('equity_irr_pct')}% vs {base.get('equity_irr_pct')}% baseline."
            ),
            "rationale": (
                f"Across {opt_result.get('candidates_tested')} elasticity-adjusted simulations in {opt_result.get('micro_market')}, "
                f"this mix targets ₹{top.get('avg_ticket_cr')} Cr average ticket size at {top.get('quarterly_absorption_pct')}%/qtr absorption, "
                f"delivering ₹{top.get('project_npv_cr')} Cr NPV on ₹{top.get('peak_equity_funding_cr')} Cr peak equity."
            ),
            "ai_provider": "deterministic_fallback",
        }


_ALLOWED_WHAT_IF_FIELDS: dict[str, set[str]] = {
    "section1": {
        "plot_area_sqm",
        "road_width_m",
        "acquisition_structure",
        "land_cost_cr",
        "landowner_share_pct",
        "existing_members_count",
        "existing_carpet_sqft",
    },
    "section2": {
        "extra_area_pct",
        "corpus_per_sqft",
        "monthly_rent_per_sqft",
        "rent_duration_months",
        "paid_fsi",
        "tdr_fsi",
        "incentive_fsi",
        "fungible_pct",
    },
    "section3": {"residential_bua_pct", "commercial_bua_pct", "res_efficiency"},
    "section4": {
        "rehab_hard_cost_sqft",
        "sale_res_hard_cost_sqft",
        "sale_comm_hard_cost_sqft",
        "soft_cost_pct",
        "marketing_pct",
    },
    "section5": {
        "base_res_price_sqft",
        "base_comm_price_sqft",
        "price_escalation_pa_pct",
        "construction_quarters",
        "launch_presales_pct",
        "quarterly_absorption_pct",
        "collection_mode",
        "debt_ratio_pct",
        "interest_rate_pa_pct",
        "wacc_hurdle_pa_pct",
    },
}


def _sanitize_overrides(raw: Any) -> dict[str, dict[str, Any]]:
    if not isinstance(raw, dict):
        return {}
    clean: dict[str, dict[str, Any]] = {}
    for sec, allowed in _ALLOWED_WHAT_IF_FIELDS.items():
        sec_in = raw.get(sec)
        if not isinstance(sec_in, dict):
            continue
        sec_clean: dict[str, Any] = {}
        for k, v in sec_in.items():
            if k not in allowed or v is None:
                continue
            if k in ("acquisition_structure", "collection_mode"):
                s = str(v).strip()
                if k == "acquisition_structure" and s in ("outright", "jv_revenue_share", "jv_area_share"):
                    sec_clean[k] = s
                elif k == "collection_mode" and s in ("rera_clp", "possession_20_80", "front_loaded", "uniform", "milestone"):
                    sec_clean[k] = s
            else:
                try:
                    sec_clean[k] = float(v)
                except (TypeError, ValueError):
                    continue
        if sec_clean:
            clean[sec] = sec_clean
    if "section3" in clean:
        s3c = clean["section3"]
        if "residential_bua_pct" in s3c and "commercial_bua_pct" not in s3c:
            s3c["commercial_bua_pct"] = round(max(0.0, 100.0 - float(s3c["residential_bua_pct"])), 1)
        elif "commercial_bua_pct" in s3c and "residential_bua_pct" not in s3c:
            s3c["residential_bua_pct"] = round(max(0.0, 100.0 - float(s3c["commercial_bua_pct"])), 1)
    return clean


def _fallback_what_if_overrides(question: str, resolved_inputs: dict[str, Any]) -> dict[str, Any]:
    q = question.lower()
    overrides: dict[str, dict[str, Any]] = {}
    s2 = resolved_inputs.get("section2") or {}
    s4 = resolved_inputs.get("section4") or {}
    s5 = resolved_inputs.get("section5") or {}

    m_extra = re.search(r"extra\s*(?:free)?\s*area\s*(?:is|to|at|=|of)?\s*(\d+(?:\.\d+)?)\s*%", q)
    if m_extra:
        overrides.setdefault("section2", {})["extra_area_pct"] = float(m_extra.group(1))

    m_debt = re.search(r"debt\s*(?:ratio|ltv)?\s*(?:is|to|at|=|of)?\s*(\d+(?:\.\d+)?)\s*%", q)
    if m_debt:
        overrides.setdefault("section5", {})["debt_ratio_pct"] = float(m_debt.group(1))

    m_abs = re.search(r"absorption\s*(?:rate|velocity)?\s*(?:is|to|at|=|of)?\s*(\d+(?:\.\d+)?)\s*%", q)
    if m_abs:
        overrides.setdefault("section5", {})["quarterly_absorption_pct"] = float(m_abs.group(1))

    m_price_pct = re.search(
        r"(?:selling\s*price|price|rate)\s*(?:goes\s*)?(?:is|up|by|to|\+|increases?|rises?|hikes?|drops?|cuts?|reduces?|decreases?|down|-)\s*([+-]?\d+(?:\.\d+)?)\s*%",
        q,
    )
    if m_price_pct:
        full_match = m_price_pct.group(0)
        delta = float(m_price_pct.group(1))
        if any(w in full_match for w in ("drop", "down", "cut", "reduce", "decrease", "-")):
            delta = -abs(delta)
        mult = 1.0 + delta / 100.0
        overrides.setdefault("section5", {})["base_res_price_sqft"] = round(float(s5.get("base_res_price_sqft", 20000)) * mult, 0)
        if float(s5.get("base_comm_price_sqft", 0)) > 0:
            overrides["section5"]["base_comm_price_sqft"] = round(float(s5["base_comm_price_sqft"]) * mult, 0)

    m_cost_pct = re.search(
        r"(?:construction|hard)\s*cost\s*(?:goes\s*)?(?:is|up|by|\+|increases?|rises?|hikes?|drops?|cuts?|reduces?|decreases?|down|-)\s*([+-]?\d+(?:\.\d+)?)\s*%",
        q,
    )
    if m_cost_pct:
        full_cost = m_cost_pct.group(0)
        delta = float(m_cost_pct.group(1))
        if any(w in full_cost for w in ("drop", "down", "cut", "reduce", "decrease", "-")):
            delta = -abs(delta)
        mult = 1.0 + delta / 100.0
        overrides.setdefault("section4", {})["sale_res_hard_cost_sqft"] = round(float(s4.get("sale_res_hard_cost_sqft", 3400)) * mult, 0)
        overrides["section4"]["sale_comm_hard_cost_sqft"] = round(float(s4.get("sale_comm_hard_cost_sqft", 3800)) * mult, 0)
        overrides["section4"]["rehab_hard_cost_sqft"] = round(float(s4.get("rehab_hard_cost_sqft", 2900)) * mult, 0)

    if "20:80" in q or "possession" in q:
        overrides.setdefault("section5", {})["collection_mode"] = "possession_20_80"
    elif "front" in q:
        overrides.setdefault("section5", {})["collection_mode"] = "front_loaded"
    elif "uniform" in q:
        overrides.setdefault("section5", {})["collection_mode"] = "uniform"
    elif "rera clp" in q or "standard clp" in q:
        overrides.setdefault("section5", {})["collection_mode"] = "rera_clp"

    if "jv" in q and "revenue" in q:
        overrides.setdefault("section1", {})["acquisition_structure"] = "jv_revenue_share"
    elif "jv" in q and "area" in q:
        overrides.setdefault("section1", {})["acquisition_structure"] = "jv_area_share"
    elif "outright" in q:
        overrides.setdefault("section1", {})["acquisition_structure"] = "outright"

    m_delay = re.search(r"(?:delay|delays|delayed|extend|extended|slip|slips)\s*(?:by|of)?\s*(\d+)\s*(?:q|qtr|qtrs|quarter|quarters)", q)
    if m_delay:
        dq = int(m_delay.group(1))
        overrides.setdefault("section5", {})["construction_quarters"] = int(s5.get("construction_quarters", 14)) + dq
        if "rent_duration_months" in s2:
            overrides.setdefault("section2", {})["rent_duration_months"] = int(s2.get("rent_duration_months", 42)) + dq * 3

    return overrides


def run_what_if_analyst(model_payload: dict[str, Any], question: str) -> dict[str, Any]:
    """
    Interactive Groq What-If Analyst:
      1. Extracts structured parameter overrides from natural language (if any).
      2. Runs deterministic Python evaluate_section6 on Base vs Modified.
      3. Synthesizes exact Base vs What-If delta using Groq without hallucinating math.
    """
    from copy import deepcopy
    from engine.sensitivity_engine import evaluate_section6

    q = (question or "").strip()
    if not q:
        raise ValueError("Please enter a question.")

    base_s6 = evaluate_section6(model_payload)
    if not base_s6.get("valid"):
        raise ValueError("Complete valid model inputs before asking the Deal Analyst.")

    resolved = deepcopy(base_s6["resolved_inputs"])
    es = base_s6["executive_summary"]

    extract_prompt = """You classify a real estate financial analyst question.
If the user is asking a "what-if" scenario that changes model inputs (e.g. price +/-%, construction cost +/-%, extra area %, rent, debt %, construction quarters, absorption %, 20:80 possession plan, JV vs outright), extract the exact target parameter values using the CURRENT INPUTS below.
Return ONLY valid JSON:
{
  "is_what_if": boolean,
  "change_summary": "short 1-sentence summary of parameter change or empty string",
  "overrides": {
    "section1": {},
    "section2": {},
    "section3": {},
    "section4": {},
    "section5": {}
  }
}
Allowed keys:
- section1: plot_area_sqm, road_width_m, acquisition_structure ("outright"|"jv_revenue_share"|"jv_area_share"), land_cost_cr, landowner_share_pct, existing_members_count, existing_carpet_sqft
- section2: extra_area_pct, corpus_per_sqft, monthly_rent_per_sqft, rent_duration_months, paid_fsi, tdr_fsi, incentive_fsi, fungible_pct
- section3: residential_bua_pct, commercial_bua_pct, res_efficiency
- section4: rehab_hard_cost_sqft, sale_res_hard_cost_sqft, sale_comm_hard_cost_sqft, soft_cost_pct, marketing_pct
- section5: base_res_price_sqft, base_comm_price_sqft, price_escalation_pa_pct, construction_quarters, launch_presales_pct, quarterly_absorption_pct, collection_mode ("rera_clp"|"possession_20_80"|"front_loaded"|"uniform"), debt_ratio_pct, interest_rate_pa_pct, wacc_hurdle_pa_pct
Rules: For relative changes like "+10% selling price", compute the new absolute number from CURRENT INPUTS. Only include keys that actually change."""

    extract_user = json.dumps(
        {
            "question": q,
            "scenario": es.get("scenario"),
            "current_inputs": {
                "section1": resolved["section1"],
                "section2": resolved["section2"],
                "section4": resolved["section4"],
                "section5": resolved["section5"],
            },
        },
        indent=2,
    )

    overrides: dict[str, dict[str, Any]] = {}
    change_summary = ""
    provider_tag = f"groq ({GROQ_MODEL})"
    try:
        parsed_q = _call_groq_json(extract_prompt, extract_user, temperature=0.05)
        if parsed_q.get("is_what_if"):
            overrides = _sanitize_overrides(parsed_q.get("overrides"))
            change_summary = str(parsed_q.get("change_summary") or "").strip()
    except Exception:
        provider_tag = "deterministic_fallback"
        overrides = _fallback_what_if_overrides(q, resolved)
        if overrides:
            change_summary = "Applied detected parameter overrides."

    if overrides:
        mod_payload = deepcopy(resolved)
        for sec, kv in overrides.items():
            mod_payload.setdefault(sec, {}).update(kv)
        # Re-phase annual timing automatically if structure, delay, absorption, or CLP changed
        if any(k in (overrides.get("section5") or {}) for k in ("collection_mode", "construction_quarters", "launch_presales_pct", "quarterly_absorption_pct")) or "acquisition_structure" in (overrides.get("section1") or {}):
            mod_payload.setdefault("section5", {}).pop("annual_cashflow", None)
        mod_s6 = evaluate_section6(mod_payload)
        if mod_s6.get("valid") and mod_s6.get("executive_summary"):
            mod_es = mod_s6["executive_summary"]
            base_rf = es["returns_and_funding"]
            mod_rf = mod_es["returns_and_funding"]
            base_rc = es["revenue_and_cost"]
            mod_rc = mod_es["revenue_and_cost"]

            delta_ctx = {
                "question": q,
                "change_summary": change_summary,
                "overrides_applied": overrides,
                "base": {
                    "dev_rev_cr": base_rc["dev_escalated_rev_cr"],
                    "net_margin_pct": base_rc["net_margin_pct"],
                    "project_irr_pct": base_rf["project_irr_pct"],
                    "equity_irr_pct": base_rf["equity_irr_pct"],
                    "project_npv_cr": base_rf["project_npv_cr"],
                    "peak_equity_funding_cr": base_rf["peak_equity_funding_cr"],
                    "payback_years": base_rf["payback_years"],
                },
                "what_if": {
                    "dev_rev_cr": mod_rc["dev_escalated_rev_cr"],
                    "net_margin_pct": mod_rc["net_margin_pct"],
                    "project_irr_pct": mod_rf["project_irr_pct"],
                    "equity_irr_pct": mod_rf["equity_irr_pct"],
                    "project_npv_cr": mod_rf["project_npv_cr"],
                    "peak_equity_funding_cr": mod_rf["peak_equity_funding_cr"],
                    "payback_years": mod_rf["payback_years"],
                },
            }

            synth_prompt = """You are a Senior Real Estate Financial Analyst explaining a verified deterministic What-If simulation.
Return ONLY valid JSON:
{
  "answer": "2-4 concise sentences comparing Base vs What-If metrics (Equity IRR, Project IRR, NPV, Peak Equity, Net Margin) using ONLY numbers from the JSON input."
}"""
            try:
                out = _call_groq_json(synth_prompt, json.dumps(delta_ctx, indent=2), temperature=0.2)
                ans_text = out.get("answer", "")
            except Exception:
                provider_tag = "deterministic_fallback"
                b, w = delta_ctx["base"], delta_ctx["what_if"]
                ans_text = (
                    f"What-If ({change_summary or 'scenario override'}): Equity IRR moves from {b['equity_irr_pct']}% to {w['equity_irr_pct']}%, "
                    f"Project IRR from {b['project_irr_pct']}% to {w['project_irr_pct']}%, and Project NPV from ₹{b['project_npv_cr']} Cr to ₹{w['project_npv_cr']} Cr. "
                    f"Peak Equity shifts from ₹{b['peak_equity_funding_cr']} Cr to ₹{w['peak_equity_funding_cr']} Cr with a {w['net_margin_pct']}% net margin."
                )

            return {
                "answer": ans_text,
                "ai_provider": provider_tag,
                "what_if_delta": delta_ctx,
            }

    return answer_deal_question(base_s6, q)


def answer_deal_question(eval_s6: dict[str, Any], question: str) -> dict[str, Any]:
    q = (question or "").strip()
    if not q:
        raise ValueError("Please enter a question.")
    es = eval_s6.get("executive_summary") or {}

    system_prompt = """You are a Senior Real Estate Financial Analyst answering an Investment Committee follow-up question.
Return ONLY valid JSON:
{
  "answer": "Clear, concise 2-4 sentence answer grounded strictly in the provided feasibility metrics, sensitivity matrix, and stress tests."
}"""

    compact_context = {
        "project_name": es.get("project_name"),
        "scenario": es.get("scenario"),
        "micro_market": es.get("micro_market"),
        "acquisition_structure": es.get("acquisition_structure"),
        "area_statement": es.get("area_statement"),
        "revenue_and_cost": es.get("revenue_and_cost"),
        "returns_and_funding": es.get("returns_and_funding"),
        "track_stress": es.get("track_stress"),
        "sensitivity_rows": es.get("sensitivity_matrix", {}).get("rows", []),
    }
    user_prompt = f"QUESTION: {q}\n\nMODEL DATA:\n{json.dumps(compact_context, indent=2)}"

    try:
        out = _call_groq_json(system_prompt, user_prompt, temperature=0.2)
        return {"answer": out.get("answer", ""), "ai_provider": f"groq ({GROQ_MODEL})"}
    except Exception:
        rf = es.get("returns_and_funding") or {}
        rc = es.get("revenue_and_cost") or {}
        return {
            "answer": (
                f"Based on the deterministic model, {es.get('project_name')} generates a {rc.get('net_margin_pct')}% net margin, "
                f"{rf.get('project_irr_pct')}% Project IRR, {rf.get('equity_irr_pct')}% Equity IRR, ₹{rf.get('project_npv_cr')} Cr NPV, "
                f"and ₹{rf.get('peak_equity_funding_cr')} Cr peak equity funding ({rf.get('equity_peak_quarter')})."
            ),
            "ai_provider": "deterministic_fallback",
        }


def predict_sales_cash_inflow(model_payload: dict[str, Any], horizon_years: int | None = None) -> dict[str, Any]:
    """
    AI-grounded Year-on-Year Sales Revenue Cash Inflow Predictor.
    Analyzes synthetic IGR transaction quarterly trends (volume, rate growth, primary vs. resale),
    RERA quarterly absorption, active CLP collection plan, and track (Greenfield vs. Brownfield).
    Always returns percentages summing strictly to 100.0% over Y0..YN.
    """
    from copy import deepcopy
    from engine.cashflow_engine import _normalize_pct_list, evaluate_section5
    from engine.market_data import get_market_context
    from engine.sensitivity_engine import _resolve_full_inputs

    resolved = _resolve_full_inputs(model_payload)
    # Use market-driven velocity (ignore custom annual_cashflow override when predicting baseline inflow)
    clean_payload = deepcopy(resolved)
    clean_payload.get("section5", {}).pop("annual_cashflow", None)
    ev5 = evaluate_section5(clean_payload)
    if not ev5.get("checkpoint"):
        raise ValueError("Complete valid site, mix & pricing inputs before predicting sales inflows.")

    cp5 = ev5["checkpoint"]
    cf_state = cp5["cashflow_table_state"]
    target_h = max(2, min(8, int(horizon_years or cf_state["horizon_years"])))
    n_cols = target_h + 1

    baseline_pct = list(cf_state["inflow_pct"])
    if len(baseline_pct) != n_cols:
        baseline_pct = _normalize_pct_list((baseline_pct + [0.0] * n_cols)[:n_cols])

    loc_id = cp5["location_id"]
    ctx = get_market_context(loc_id)
    igr = ctx["igr_summary"]
    rera = ctx["rera_summary"]
    rev_sum = cp5["revenue_summary"]
    hor = cp5["horizon"]
    scenario = cp5["scenario"]

    q_trend = igr.get("quarterly_trend", [])
    vol_2025 = sum(t.get("txn_count", 0) for t in q_trend if str(t.get("quarter", "")).startswith("2025"))
    vol_2026 = sum(t.get("txn_count", 0) for t in q_trend if str(t.get("quarter", "")).startswith("2026"))
    vol_growth_pct = round(((vol_2026 / vol_2025) - 1.0) * 100.0, 1) if vol_2025 > 0 else 0.0

    prompt_ctx = {
        "scenario": scenario,
        "acquisition_structure": cp5.get("acquisition_structure"),
        "micro_market": cp5["micro_market"],
        "horizon_years": target_h,
        "year_labels": [f"Y{i}" for i in range(n_cols)],
        "construction_years": hor["const_years"],
        "collection_plan": rev_sum["collection_label"],
        "total_dev_revenue_cr": rev_sum["dev_escalated_rev_cr"],
        "igr_market_signals": {
            "primary_res_median_sqft": igr["primary_res_median_sqft"],
            "resale_res_median_sqft": igr["resale_res_median_sqft"],
            "yoy_price_escalation_pct": igr["yoy_escalation_pct"],
            "txn_volume_2025": vol_2025,
            "txn_volume_2026": vol_2026,
            "txn_volume_momentum_pct": vol_growth_pct,
            "quarterly_trend": [
                {"q": t["quarter"], "prim": t["primary_median"], "txns": t["txn_count"]} for t in q_trend
            ],
        },
        "rera_signals": {
            "mean_quarterly_absorption_pct": rera["mean_quarterly_absorption_pct"],
            "mean_duration_quarters": rera["mean_duration_quarters"],
        },
        "clp_baseline_year_pct": baseline_pct,
    }

    system_prompt = """You are a Real Estate Sales Velocity & Cash-Flow Strategist in Maharashtra, India.
Analyze the historical IGR transaction trend, RERA absorption velocity, Collection Plan (CLP), and track (Greenfield vs. Brownfield Redevelopment) to forecast the realistic Year-on-Year Sales Collection % split across year_labels (Y0..YN).
Rules:
- For both Greenfield and Brownfield, Year 0 (Y0) is pre-IOD/approvals/society-vacating so Y0 collection is typically 0% (or <=5% only on fast-track pre-launch).
- For Brownfield Redevelopment, early launch picks up in Y1-Y2 once member rehab vacating & IOD/CC are secured, with OC tranche peaking in construction_years.
- Respect collection_plan: e.g., if '20:80 Possession-Linked', ~75-85% of collections cluster in the OC/completion year and post-OC years; if 'Standard RERA CLP', collections track construction S-curve + booking velocity.
- Return ONLY valid JSON:
{
  "inflow_pct": [list of exact length len(year_labels), non-negative numbers summing to 100],
  "logic_summary": "2-3 concise sentences explaining the predicted curve citing IGR transaction volume/escalation, RERA absorption, CLP plan, and track specifics.",
  "yearly_rationale": ["1 short phrase per year matching year_labels"]
}"""

    try:
        raw_ai = _call_groq_json(system_prompt, json.dumps(prompt_ctx, indent=2), temperature=0.15)
        raw_pcts = raw_ai.get("inflow_pct") or []
        if not isinstance(raw_pcts, list) or len(raw_pcts) != n_cols:
            raise ValueError("LLM returned mismatched year vector length")
        norm_pcts = _normalize_pct_list([max(0.0, float(x)) for x in raw_pcts])
        rationale = [str(r) for r in (raw_ai.get("yearly_rationale") or [])][:n_cols]
        while len(rationale) < n_cols:
            rationale.append("Sales collection milestone")
        return {
            "horizon_years": target_h,
            "inflow_pct": norm_pcts,
            "logic_summary": str(raw_ai.get("logic_summary") or "").strip()
            or f"Predicted using {cp5['micro_market']} IGR historical demand and {rev_sum['collection_label']} milestones.",
            "yearly_rationale": rationale,
            "ai_provider": f"groq ({GROQ_MODEL})",
        }
    except Exception:
        # Deterministic IGR-weighted prediction aligned to CLP & track
        oc_yr = min(target_h, max(1, int(hor["const_years"])))
        clp_mode = rev_sum.get("collection_mode", "rera_clp")
        # Slight velocity tilt from IGR yoy price & transaction momentum
        weights = list(baseline_pct)
        if scenario == "redevelopment" and target_h >= 3:
            # Society vacating / CC drag trims ~15% of Year 1 collections into Year 2
            shift = weights[1] * 0.15
            weights[1] = max(0.0, weights[1] - shift)
            weights[min(2, target_h)] += shift
        if vol_growth_pct > 5.0 and clp_mode != "possession_20_80" and target_h >= 2:
            # Positive IGR transaction momentum pulls forward 8% of final-year tail into Y1-Y2
            pull = weights[target_h] * 0.08
            weights[target_h] = max(0.0, weights[target_h] - pull)
            weights[1] += pull * 0.6
            weights[min(2, target_h)] += pull * 0.4
        norm_pcts = _normalize_pct_list(weights)
        rationale = []
        for y in range(n_cols):
            if y == 0:
                rationale.append("Y0: Approvals / Site prep (0% bookings)")
            elif y == oc_yr:
                rationale.append(f"Y{y}: OC handover milestone + final slabs")
            elif y < oc_yr:
                rationale.append(f"Y{y}: Launch/RERA velocity @ {rera['mean_quarterly_absorption_pct']}%/qtr")
            else:
                rationale.append(f"Y{y}: Post-OC ready-inventory liquidation")
        return {
            "horizon_years": target_h,
            "inflow_pct": norm_pcts,
            "logic_summary": (
                f"Analyzed {igr['total_transactions']} {cp5['micro_market']} IGR deals (+{igr['yoy_escalation_pct']}%/yr price growth, "
                f"{vol_growth_pct:+.1f}% 2026 vs 2025 volume change) and {rera['mean_quarterly_absorption_pct']}%/qtr RERA absorption under {rev_sum['collection_label']} "
                f"for {'Brownfield Redevelopment' if scenario == 'redevelopment' else 'Greenfield'} delivery by Y{oc_yr}."
            ),
            "yearly_rationale": rationale,
            "ai_provider": "deterministic_igr_fallback",
        }
