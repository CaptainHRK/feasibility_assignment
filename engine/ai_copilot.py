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
Given strictly verified deterministic feasibility outputs, 5x5 sensitivity corners, track stress tests, and IGR/RERA benchmarks, return ONLY valid JSON:
{
  "ic_verdict": "APPROVE" | "CONDITIONAL APPROVE" | "PASS / RESTRUCTURE",
  "executive_thesis": "2 concise sentences summarizing area waterfall, escalated revenue, net margin, Project/Equity IRR, NPV, and Peak Equity Funding.",
  "market_grounding": "1 concise sentence citing the IGR transaction price/escalation and RERA absorption benchmarks supporting the underwriting.",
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
            "downside_risk": (
                f"Under a severe -10% selling price and +10% construction cost shock, Equity IRR compresses to {down_irr}%."
            ),
            "conditions_or_next_step": "Lock pre-sales milestones and monitor construction timeline / cost escalation quarterly.",
            "ai_provider": "deterministic_fallback",
        }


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
