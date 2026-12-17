"""
Comprehensive Automated Test Suite for PropFeas AI (Greenfield & Brownfield).

Covers:
  - Market data loading, road slabs, Section 1 validation & full-building regulatory envelope
  - Section 2 FSI stack, concessional rehab fungible rule, rent/corpus timing splits
  - Section 3 product mix, JV area share deduction & FSI-capped integer unit fitting
  - Section 4 split costs (Land/JDA, Statutory, Member, Rehab vs Sale Construction) & Q0 cash
  - Section 5 CLP templates, annual Y0..YN ledger, debt/IDC/tax = 0 boundary checks, row validation
  - Section 6 5x5 matrix, monotonic Brownfield extra-area & delay stress, Greenfield JV comparison
  - Mix & Pricing Optimizer (3 distinct recommendations), AI/IGR Inflow & Smart Outflow Predictors
  - Groq AI Copilot fallbacks (Brief parser, What-If Analyst, IC Memo) & live HTTP API endpoints
"""

from __future__ import annotations

import http.client
import json
import os
import socket
import subprocess
import sys
import time
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from engine.ai_copilot import (
    explain_optimizer_result,
    generate_ic_memo,
    parse_site_brief,
    predict_sales_cash_inflow,
    run_what_if_analyst,
)
from engine.cashflow_engine import evaluate_section5, predict_cost_cash_outflow
from engine.cost_engine import evaluate_section4
from engine.fsi_engine import evaluate_section2
from engine.market_data import (
    compute_regulatory_envelope,
    evaluate_section1,
    load_igr_transactions,
    load_market_demand_curves,
    load_rera_projects,
)
from engine.product_mix_engine import evaluate_section3
from engine.sensitivity_engine import evaluate_section6, optimize_mix_and_pricing, run_quick_analysis

BANDRA_REDEV = {
    "section1": {
        "scenario": "redevelopment",
        "location_id": "MUM_BANDRA_W",
        "plot_area_sqm": 2400,
        "road_width_m": 18.3,
        "zoning": "Residential",
        "existing_members_count": 28,
        "existing_carpet_sqft": 21500,
    }
}

THANE_JV_REV = {
    "section1": {
        "scenario": "greenfield",
        "location_id": "MMR_THANE_W",
        "plot_area_sqm": 6500,
        "road_width_m": 24.0,
        "zoning": "Mixed",
        "acquisition_structure": "jv_revenue_share",
        "landowner_share_pct": 28.0,
    }
}

THANE_JV_AREA = {
    "section1": {
        "scenario": "greenfield",
        "location_id": "MMR_THANE_W",
        "plot_area_sqm": 6500,
        "road_width_m": 24.0,
        "zoning": "Mixed",
        "acquisition_structure": "jv_area_share",
        "landowner_share_pct": 28.0,
    }
}

KOTHRUD_OUTRIGHT = {
    "section1": {
        "scenario": "greenfield",
        "location_id": "PUN_KOTHRUD",
        "plot_area_sqm": 3200,
        "road_width_m": 15.0,
        "zoning": "Residential",
        "acquisition_structure": "outright",
    }
}


class TestMarketDataAndEnvelope(unittest.TestCase):
    def test_synthetic_datasets_loaded(self) -> None:
        self.assertEqual(len(load_igr_transactions()), 210)
        self.assertEqual(len(load_rera_projects()), 15)
        curves = load_market_demand_curves()
        self.assertEqual(set(curves["demand_curves"].keys()), {"MUM_BANDRA_W", "MMR_THANE_W", "PUN_KOTHRUD"})
        self.assertEqual(len(curves["collection_templates"]), 4)

    def test_section1_validation_rejects_bad_geometry(self) -> None:
        res = evaluate_section1({"scenario": "greenfield", "location_id": "MUM_BANDRA_W", "plot_area_sqm": 0, "road_width_m": 12})
        self.assertFalse(res["valid"])
        self.assertTrue(any(e["field"] == "plot_area_sqm" for e in res["errors"]))

        narrow = evaluate_section1({"scenario": "greenfield", "location_id": "MUM_BANDRA_W", "plot_area_sqm": 2000, "road_width_m": 6})
        self.assertTrue(narrow["valid"])
        env = compute_regulatory_envelope("MUM_BANDRA_W", 2000, 6.0, 40000, 28000, 0)
        self.assertTrue(any("< 9m" in f for f in env["advisory_flags"]))

    def test_full_building_parking_consistency(self) -> None:
        rev_env = evaluate_section6(THANE_JV_REV)["executive_summary"]["regulatory_envelope"]
        area_env = evaluate_section6(THANE_JV_AREA)["executive_summary"]["regulatory_envelope"]
        self.assertEqual(rev_env["required_parking_bays"], area_env["required_parking_bays"])
        self.assertGreater(rev_env["required_parking_bays"], 250)

        redev_env = evaluate_section6(BANDRA_REDEV)["executive_summary"]["regulatory_envelope"]
        # Includes both sale units (~34.2k sf) and member rehab units (~29k sf)
        self.assertGreater(redev_env["required_parking_bays"], 75)


class TestSection2FsiAndEntitlements(unittest.TestCase):
    def test_concessional_rehab_fungible_saves_premium(self) -> None:
        concessional = evaluate_section2({**BANDRA_REDEV, "section2": {"rehab_fungible_concessional": True}})
        non_conc = evaluate_section2({**BANDRA_REDEV, "section2": {"rehab_fungible_concessional": False}})
        s_on = concessional["checkpoint"]["statutory_outflows"]
        s_off = non_conc["checkpoint"]["statutory_outflows"]
        self.assertGreater(s_on["rehab_fungible_saved_cr"], 0.0)
        self.assertGreater(s_off["sale_fungible_premium_cr"], s_on["sale_fungible_premium_cr"])

    def test_corpus_and_rent_splits_reconcile(self) -> None:
        ev = evaluate_section2({**BANDRA_REDEV, "section2": {"corpus_upfront_pct": 40.0, "upfront_rent_months": 12}})
        mem = ev["checkpoint"]["member_outflows"]
        self.assertAlmostEqual(mem["corpus_q0_cr"] + mem["corpus_oc_cr"], mem["corpus_total_cr"], delta=0.02)
        self.assertAlmostEqual(mem["rent_advance_q0_cr"] + mem["rent_ongoing_cr"], mem["rent_total_cr"], delta=0.02)

    def test_excessive_extra_area_fails_cleanly(self) -> None:
        bad = evaluate_section2({**BANDRA_REDEV, "section2": {"extra_area_pct": 250.0}})
        self.assertFalse(bad["valid"])


class TestSection3ProductMix(unittest.TestCase):
    def test_integer_units_never_exceed_fsi_saleable_carpet(self) -> None:
        for ea in (20.0, 30.0, 35.0, 40.0, 45.0, 50.0):
            ev = evaluate_section3({**BANDRA_REDEV, "section2": {"extra_area_pct": ea}})
            self.assertTrue(ev["valid"])
            area = ev["checkpoint"]["area_statement"]
            self.assertLessEqual(area["reconciled_dev_carpet_sqft"], area["net_dev_saleable_carpet_sqft"] + 0.2)
            self.assertGreaterEqual(area["unallocated_residual_carpet_sqft"], 0.0)

    def test_jv_area_share_deducts_landowner_carpet(self) -> None:
        ev_area = evaluate_section3(THANE_JV_AREA)["checkpoint"]["area_statement"]
        ev_rev = evaluate_section3(THANE_JV_REV)["checkpoint"]["area_statement"]
        self.assertEqual(ev_rev["landowner_total_carpet_sqft"], 0.0)
        self.assertAlmostEqual(
            ev_area["landowner_total_carpet_sqft"],
            round(ev_area["total_gross_sale_carpet_sqft"] * 0.28, 1),
            delta=0.5,
        )
        self.assertAlmostEqual(
            ev_area["total_gross_sale_carpet_sqft"] - ev_area["landowner_total_carpet_sqft"],
            ev_area["net_dev_saleable_carpet_sqft"],
            delta=0.5,
        )

    def test_mix_sum_not_100_invalidates(self) -> None:
        ev_base = evaluate_section3(KOTHRUD_OUTRIGHT)
        bad_mix = list(ev_base["checkpoint"]["unit_mix"])
        for r in bad_mix:
            if r["asset_class"] == "Residential" and r["active"]:
                r["share_pct"] = 10.0
        bad = evaluate_section3({**KOTHRUD_OUTRIGHT, "section3": {"unit_mix": bad_mix}})
        self.assertFalse(bad["valid"])
        self.assertTrue(any(e["field"] == "unit_mix_res" for e in bad["errors"]))

    def test_custom_unit_mix_rate_updates_ticket_and_downstream(self) -> None:
        ev_base = evaluate_section3(BANDRA_REDEV)
        base_mix = [dict(r) for r in ev_base["checkpoint"]["unit_mix"]]
        custom_mix = [dict(r) for r in base_mix]
        for r in custom_mix:
            if r["config"] == "3BHK":
                r["igr_rate_sqft"] = 80000.0

        ev_mod = evaluate_section3({**BANDRA_REDEV, "section3": {"unit_mix": custom_mix}})
        self.assertTrue(ev_mod["valid"])
        mod_3bhk = [r for r in ev_mod["checkpoint"]["unit_mix"] if r["config"] == "3BHK"][0]
        self.assertEqual(mod_3bhk["igr_rate_sqft"], 80000.0)
        self.assertEqual(mod_3bhk["igr_rate_source"], "user_override")
        self.assertAlmostEqual(
            mod_3bhk["avg_ticket_cr"],
            round((mod_3bhk["avg_carpet_sqft"] * 80000.0) / 10_000_000.0, 2),
            delta=0.01,
        )
        self.assertGreater(
            ev_mod["checkpoint"]["mix_summary"]["weighted_res_price_sqft"],
            ev_base["checkpoint"]["mix_summary"]["weighted_res_price_sqft"],
        )

        # Propagates automatically to Section 5 revenue & returns and Optimizer overrides
        s5_base = evaluate_section5(BANDRA_REDEV)["checkpoint"]
        s5_mod = evaluate_section5({**BANDRA_REDEV, "section3": {"unit_mix": custom_mix}})["checkpoint"]
        self.assertGreater(
            s5_mod["revenue_summary"]["base_res_price_sqft"],
            s5_base["revenue_summary"]["base_res_price_sqft"],
        )
        self.assertGreater(
            s5_mod["revenue_summary"]["dev_escalated_rev_cr"],
            s5_base["revenue_summary"]["dev_escalated_rev_cr"],
        )

        opt = optimize_mix_and_pricing({**BANDRA_REDEV, "section3": {"unit_mix": ev_mod["checkpoint"]["unit_mix"]}})
        self.assertEqual(len(opt["recommendations"]), 3)
        for rec in opt["recommendations"]:
            ov_mix = rec["apply_overrides"]["section3"]["unit_mix"]
            self.assertTrue(all("igr_rate_sqft" in row for row in ov_mix))

    def test_negative_unit_mix_rate_invalidates(self) -> None:
        ev_base = evaluate_section3(KOTHRUD_OUTRIGHT)
        bad_mix = [dict(r) for r in ev_base["checkpoint"]["unit_mix"]]
        for r in bad_mix:
            if r["asset_class"] == "Residential" and r["active"]:
                r["igr_rate_sqft"] = -1000.0
                break
        bad = evaluate_section3({**KOTHRUD_OUTRIGHT, "section3": {"unit_mix": bad_mix}})
        self.assertFalse(bad["valid"])
        self.assertTrue(any(e["field"] == "unit_mix_rate" for e in bad["errors"]))


class TestSection4Costs(unittest.TestCase):
    def test_jv_deposit_is_q0_cash_not_pnl_cost(self) -> None:
        ev = evaluate_section4(THANE_JV_REV)
        cp = ev["checkpoint"]
        cb = cp["cost_breakdown"]
        q0 = cp["q0_cash_breakdown"]
        self.assertGreater(cb["refundable_deposit_cr"], 0.0)
        self.assertAlmostEqual(q0["q0_land_or_deposit_cr"], cb["jda_stamp_duty_cr"] + cb["refundable_deposit_cr"], delta=0.02)
        self.assertEqual(cb["land_or_jda_cr"], cb["jda_stamp_duty_cr"])

    def test_redev_cost_breakdown_sums_cleanly(self) -> None:
        cb = evaluate_section4(BANDRA_REDEV)["checkpoint"]["cost_breakdown"]
        part_sum = (
            cb["land_or_jda_cr"]
            + cb["total_statutory_cr"]
            + cb["member_outflows_cr"]
            + cb["total_const_cr"]
            + cb["est_marketing_cr"]
        )
        self.assertAlmostEqual(part_sum, cb["total_unlevered_cost_cr"], delta=0.03)


class TestSection5CashflowAndAnnualModel(unittest.TestCase):
    def test_clp_templates_impact_irr_and_peak_equity(self) -> None:
        front = evaluate_section5({**KOTHRUD_OUTRIGHT, "section5": {"collection_mode": "front_loaded"}})["checkpoint"]
        clp = evaluate_section5({**KOTHRUD_OUTRIGHT, "section5": {"collection_mode": "rera_clp"}})["checkpoint"]
        poss = evaluate_section5({**KOTHRUD_OUTRIGHT, "section5": {"collection_mode": "possession_20_80"}})["checkpoint"]

        self.assertGreater(front["returns_and_funding"]["equity_irr_pct"], clp["returns_and_funding"]["equity_irr_pct"])
        self.assertGreater(clp["returns_and_funding"]["equity_irr_pct"], poss["returns_and_funding"]["equity_irr_pct"])
        self.assertGreater(poss["cost_and_margin"]["total_idc_cr"], clp["cost_and_margin"]["total_idc_cr"])

        redev_clp = evaluate_section5({**BANDRA_REDEV, "section5": {"collection_mode": "rera_clp"}})["checkpoint"]
        redev_poss = evaluate_section5({**BANDRA_REDEV, "section5": {"collection_mode": "possession_20_80"}})["checkpoint"]
        self.assertGreater(redev_poss["returns_and_funding"]["peak_unlevered_funding_cr"], redev_clp["returns_and_funding"]["peak_unlevered_funding_cr"])
        self.assertGreater(redev_poss["returns_and_funding"]["peak_debt_cr"], redev_clp["returns_and_funding"]["peak_debt_cr"])

    def test_booking_schedule_matches_totals_and_clp(self) -> None:
        clp = evaluate_section5({**BANDRA_REDEV, "section5": {"collection_mode": "rera_clp"}})["checkpoint"]
        poss = evaluate_section5({**BANDRA_REDEV, "section5": {"collection_mode": "possession_20_80"}})["checkpoint"]
        bs_clp = clp["booking_schedule"]
        bs_poss = poss["booking_schedule"]
        self.assertEqual(len(bs_clp), clp["horizon"]["total_quarters"])
        self.assertAlmostEqual(sum(r["booked_pct"] for r in bs_clp), 100.0, delta=0.1)
        self.assertAlmostEqual(sum(r["clp_collection_pct"] for r in bs_clp), 100.0, delta=0.2)
        oc_clp = [r for r in bs_clp if r["phase"] == "OC"][0]
        oc_poss = [r for r in bs_poss if r["phase"] == "OC"][0]
        self.assertGreater(oc_poss["clp_collection_cr"], oc_clp["clp_collection_cr"])

    def test_zero_debt_and_zero_tax_identities(self) -> None:
        ev = evaluate_section5({**KOTHRUD_OUTRIGHT, "section5": {"debt_ratio_pct": 0.0, "tax_rate_pct": 0.0}})["checkpoint"]
        self.assertEqual(ev["cost_and_margin"]["total_idc_cr"], 0.0)
        self.assertEqual(ev["cost_and_margin"]["total_tax_cr"], 0.0)
        self.assertEqual(ev["returns_and_funding"]["peak_debt_cr"], 0.0)
        self.assertEqual(ev["returns_and_funding"]["equity_irr_pct"], ev["returns_and_funding"]["project_irr_pct"])
        self.assertAlmostEqual(ev["cost_and_margin"]["net_profit_cr"], ev["cost_and_margin"]["gross_profit_cr"], delta=0.02)

    def test_custom_annual_inflow_timing_and_validation(self) -> None:
        base = evaluate_section5(BANDRA_REDEV)["checkpoint"]
        cf = base["cashflow_table_state"]
        h = cf["horizon_years"]
        front_in = ([0.0, 65.0, 25.0, 10.0] + [0.0] * h)[: h + 1]
        ev_custom = evaluate_section5(
            {
                **BANDRA_REDEV,
                "section5": {
                    "annual_cashflow": {
                        "use_custom": True,
                        "horizon_years": h,
                        "inflow_pct": front_in,
                        "outflow_pcts": cf["outflow_pcts"],
                    }
                },
            }
        )
        self.assertTrue(ev_custom["valid"])
        self.assertGreater(
            ev_custom["checkpoint"]["returns_and_funding"]["equity_irr_pct"],
            base["returns_and_funding"]["equity_irr_pct"],
        )

        # Bad row sum (< 100%)
        bad = evaluate_section5(
            {
                **BANDRA_REDEV,
                "section5": {
                    "annual_cashflow": {
                        "use_custom": True,
                        "horizon_years": h,
                        "inflow_pct": ([0.0, 40.0] + [0.0] * h)[: h + 1],
                        "outflow_pcts": cf["outflow_pcts"],
                    }
                },
            }
        )
        self.assertFalse(bad["valid"])
        self.assertIsNotNone(bad["checkpoint"])
        self.assertTrue(any(e["field"] == "annual_inflow_pct" for e in bad["errors"]))


class TestSensitivityOptimizerPredictors(unittest.TestCase):
    def test_redev_extra_area_and_delay_stress_monotonic(self) -> None:
        ts = evaluate_section6(BANDRA_REDEV)["executive_summary"]["track_stress"]
        ea_rows = ts["extra_area_stress"]
        for a, b in zip(ea_rows, ea_rows[1:]):
            self.assertGreater(a["net_dev_carpet_sqft"], b["net_dev_carpet_sqft"])
            self.assertGreaterEqual(a["equity_irr_pct"], b["equity_irr_pct"])
            self.assertGreaterEqual(a["project_npv_cr"], b["project_npv_cr"])

        d_rows = ts["delay_stress"]
        for a, b in zip(d_rows, d_rows[1:]):
            self.assertLess(a["member_outflows_cr"], b["member_outflows_cr"])
            self.assertGreater(a["equity_irr_pct"], b["equity_irr_pct"])

    def test_sensitivity_5x5_respects_custom_cashflow(self) -> None:
        base_cf = evaluate_section6(BANDRA_REDEV)["executive_summary"]["cashflow_table_state"]
        h = base_cf["horizon_years"]
        front_in = ([0.0, 55.0, 30.0, 15.0] + [0.0] * h)[: h + 1]
        ev = evaluate_section6(
            {
                **BANDRA_REDEV,
                "section5": {
                    "annual_cashflow": {
                        "use_custom": True,
                        "horizon_years": h,
                        "inflow_pct": front_in,
                        "outflow_pcts": base_cf["outflow_pcts"],
                    }
                },
            }
        )
        es = ev["executive_summary"]
        cells = [c for r in es["sensitivity_matrix"]["rows"] for c in r["cells"]]
        base_cell = [c for c in cells if c.get("is_base")][0]
        upside = [c for c in cells if c["price_delta_pct"] == 10 and c["cost_delta_pct"] == -10][0]
        downside = [c for c in cells if c["price_delta_pct"] == -10 and c["cost_delta_pct"] == 10][0]
        self.assertEqual(base_cell["equity_irr_pct"], es["returns_and_funding"]["equity_irr_pct"])
        self.assertGreater(upside["equity_irr_pct"], base_cell["equity_irr_pct"])
        self.assertGreater(base_cell["equity_irr_pct"], downside["equity_irr_pct"])

    def test_optimizer_returns_3_distinct_picks(self) -> None:
        for payload in (BANDRA_REDEV, THANE_JV_REV, KOTHRUD_OUTRIGHT):
            opt = optimize_mix_and_pricing(payload)
            self.assertEqual(len(opt["recommendations"]), 3)
            keys = {(r["strategy_id"], r["price_delta_pct"]) for r in opt["recommendations"]}
            self.assertEqual(len(keys), 3)

    def test_inflow_and_outflow_predictors_both_tracks(self) -> None:
        for payload in (BANDRA_REDEV, THANE_JV_REV, KOTHRUD_OUTRIGHT):
            pin = predict_sales_cash_inflow(payload)
            pout = predict_cost_cash_outflow(payload)
            self.assertAlmostEqual(sum(pin["inflow_pct"]), 100.0, delta=0.15)
            self.assertTrue(len(pin["logic_summary"]) > 20)
            self.assertTrue(len(pout["overall_logic"]) > 20)
            for k, vec in pout["outflow_pcts"].items():
                self.assertAlmostEqual(sum(vec), 100.0, delta=0.15)
                self.assertTrue(len(pout["row_explanations"][k]) > 10)


class TestAiFallbacksAndHttpApi(unittest.TestCase):
    def test_what_if_fallbacks_and_ic_memo(self) -> None:
        for q in (
            "What happens to Equity IRR if selling price drops 5% and debt ratio is 60%?",
            "Switch collection plan to 20:80 possession linked",
            "What if construction is delayed by 4 quarters?",
            "What if extra area is 40%?",
        ):
            res = run_what_if_analyst(BANDRA_REDEV, q)
            self.assertIn("what_if_delta", res, f"Failed fallback for: {q}")
            self.assertTrue(res["answer"])

        s6 = evaluate_section6(BANDRA_REDEV)
        memo = generate_ic_memo(s6)
        self.assertIn(memo["ic_verdict"], ("APPROVE", "CONDITIONAL APPROVE", "PASS / RESTRUCTURE"))
        self.assertTrue(memo.get("regulatory_note"))

        opt = optimize_mix_and_pricing(BANDRA_REDEV)
        rat = explain_optimizer_result(opt)
        self.assertTrue(rat.get("headline") and rat.get("rationale"))

        brief = parse_site_brief("6,500 sqm mixed-use JV project on 24m road Thane West with 28% revenue share")
        self.assertEqual(brief["location_id"], "MMR_THANE_W")
        self.assertEqual(brief["scenario"], "greenfield")

        qa_res = run_quick_analysis("2,400 sqm redevelopment in Bandra West, 28 members, 21,500 sqft carpet on 18.3m road")
        self.assertTrue(qa_res["section6"]["valid"])

    def test_http_server_routes_end_to_end(self) -> None:
        port = 8040
        for cand in range(8040, 8060):
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                if s.connect_ex(("127.0.0.1", cand)) != 0:
                    port = cand
                    break

        env = {**os.environ, "PORT": str(port), "HOST": "127.0.0.1"}
        proc = subprocess.Popen(
            [sys.executable, str(ROOT_DIR / "server.py")],
            cwd=str(ROOT_DIR),
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.STDOUT,
        )
        try:
            for _ in range(30):
                try:
                    c = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
                    c.request("GET", "/api/health")
                    r = c.getresponse()
                    if r.status == 200:
                        c.close()
                        break
                except Exception:
                    time.sleep(0.15)

            for path in ("/api/health", "/api/locations", "/api/data/igr?location_id=MUM_BANDRA_W", "/api/data/rera", "/", "/app.js", "/styles.css"):
                c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                c.request("GET", path)
                r = c.getresponse()
                r.read()
                self.assertEqual(r.status, 200, f"GET {path} returned {r.status}")
                c.close()

            post_cases = [
                ("/api/section1/evaluate", BANDRA_REDEV["section1"]),
                ("/api/section6/evaluate", BANDRA_REDEV),
                ("/api/optimize-mix", KOTHRUD_OUTRIGHT),
                ("/api/ai/optimize-rationale", BANDRA_REDEV),
                ("/api/ai/predict-inflow", {"model": BANDRA_REDEV, "horizon_years": 4}),
                ("/api/predict-outflow", {"model": THANE_JV_REV, "horizon_years": 4}),
                ("/api/ai/section6-memo", BANDRA_REDEV),
                ("/api/ai/deal-qa", {"question": "What if construction is delayed by 4 quarters?", "model": BANDRA_REDEV}),
                ("/api/quick-analyze", {"brief": "3,200 sqm residential outright plot in Kothrud Pune on 15m road"}),
            ]
            for ep, body in post_cases:
                c = http.client.HTTPConnection("127.0.0.1", port, timeout=25)
                c.request("POST", ep, body=json.dumps(body).encode("utf-8"), headers={"Content-Type": "application/json"})
                r = c.getresponse()
                raw = r.read().decode("utf-8")
                self.assertEqual(r.status, 200, f"POST {ep} -> {r.status}: {raw}")
                data = json.loads(raw)
                self.assertIsInstance(data, dict)
                c.close()

            # Check unknown API route returns 404
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            c.request("POST", "/api/nonexistent", body=b"{}", headers={"Content-Type": "application/json"})
            r = c.getresponse()
            r.read()
            self.assertEqual(r.status, 404)
            c.close()
        finally:
            proc.terminate()
            proc.wait(timeout=5)


if __name__ == "__main__":
    unittest.main(verbosity=2)
