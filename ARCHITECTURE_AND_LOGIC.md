# PropFeas AI — System Architecture, Data Sources & Calculation Logic

> Supporting Architecture & Logic Note for the **AI-Enabled Real Estate Financial Feasibility Tool** covering **Track 1 (Greenfield)** and **Track 2 (Society Redevelopment)**.

---

## 1. Data Sources & Synthetic Dataset Assumptions

The tool strictly distinguishes **User-Inputted Site Parameters** from **Data-Derived Benchmarks** and **Regulatory Rules**:

1. **IGR Index-II Transaction Substitute (`data/igr_transactions.json` / `.csv` — 210 records)**
   - **Coverage:** 70 registered transactions per micro-market (`Bandra West`, `Thane West - Pokhran Rd 2`, `Kothrud`) across 8 quarters (`2025-Q1` to `2026-Q4`), split ~65% Primary Sales (referentially linked via `rera_id`) and ~35% Resale.
   - **Signals Derived Dynamically:**
     - Configuration-wise Primary Sale median prices (`₹/sq. ft.` RERA Carpet) and Resale medians.
     - 8-quarter YoY Price Escalation (`% p.a.`).
     - Latest `Q4-2026` Residential & Commercial Ready Reckoner (ASR) rates (`₹/sq. ft.`) and Market-to-RR multiples.
     - Stamp duty norms (`6%` Mumbai, `7%` Thane/Pune).

2. **MahaRERA Project Registry Substitute (`data/rera_projects.json` / `.csv` & `data/rera_unit_mix.csv` — 15 projects)**
   - **Coverage:** 5 active projects per micro-market (mix of Greenfield & Redevelopment, Residential & Mixed-Use).
   - **Signals Derived Dynamically:**
     - Empirical Carpet-to-BUA Efficiency Ratio (`0.705` Bandra, `0.735` Thane, `0.727` Kothrud).
     - Empirical Mixed-Use Residential vs. Commercial split.
     - Unit configuration mix shares (`1BHK`, `2BHK`, `3BHK`, `4BHK`, `Retail`) and average unit RERA carpet sizes.
     - Mean construction duration (quarters) and quarterly absorption velocity (`%` of inventory/quarter).

3. **Regulatory & Cost Benchmark Lookup (`data/regulatory_benchmarks.json`)**
   - **Coverage:** Road-width FSI slabs (`<9m`, `9–12m`, `12–18m`, `18–24m`, `24m+`) under `DCPR 2034` (Mumbai) and `UDCPR` (Thane & Pune), statutory FSI/TDR/Fungible premium percentages of Ready Reckoner rate, redevelopment member entitlement norms, construction hard/soft cost benchmarks, and financing defaults.

---

## 2. Input Parameter Taxonomy (Mandatory vs. Optional)

| Section | Mandatory User Inputs | Optional / Auto-Populated Defaults & Sources |
| :--- | :--- | :--- |
| **1. Site & Baseline** | `scenario` (Greenfield / Redevelopment), `location_id`, `plot_area_sqm`, `road_width_m`, `zoning`; **Track 1:** `acquisition_structure` (`outright` / `jv_revenue_share` / `jv_area_share`); **Track 2:** `existing_members_count`, `existing_carpet_sqft` | `project_name`; Outright `land_cost_cr` (`IGR RR × benchmark multiple`), `land_stamp_duty_pct`; JV `landowner_share_pct` & `refundable_deposit_cr`; `society_category` |
| **2. FSI & Entitlements** | Validated `net_sale_bua_sqft > 0` | `base_fsi`, `paid_fsi`, `incentive_fsi`, `tdr_fsi`, `fungible_pct` (`Regulatory slab`); `rehab_fungible_concessional` (`True`); **Track 2:** `extra_area_pct`, `corpus_per_sqft` / `per_member`, `corpus_upfront_pct`, `monthly_rent_per_sqft`, `rent_escalation_pa_pct`, `rent_duration_months` (`RERA duration + 3m grace`), `upfront_rent_months`, `shifting_brokerage_per_member`, `rehab_paaa_stamp_duty_pct`, `rehab_efficiency` |
| **3. Product Mix** | Active configuration shares summing to `100%` per asset class | `residential_bua_pct` / `commercial_bua_pct`, `res_efficiency`, `comm_efficiency`, `unit_mix` avg carpet sizes (`RERA Derived`) |
| **4. Costs & Outflows** | Non-negative unit cost rates | `jda_stamp_duty_pct`, `approval_fees_sqft_bua`, `statutory_upfront_pct`, `rehab_hard_cost_sqft` vs `sale_res_hard_cost_sqft` & `sale_comm_hard_cost_sqft`, `soft_cost_pct`, `contingency_pct`, `marketing_pct` |
| **5. Revenue & Finance** | `quarterly_absorption_pct > 0`, `construction_quarters` (`4–32`) | `base_res_price_sqft`, `base_comm_price_sqft`, `price_escalation_pa_pct` (`IGR Derived`); `launch_presales_pct`, `collection_mode` (`milestone` vs `uniform`); `debt_ratio_pct`, `interest_rate_pa_pct`, `wacc_hurdle_pa_pct`, `tax_rate_pct` |

---

## 3. End-to-End User Flow & Deterministic Calculation Engine

Both **Guided Step-by-Step Mode** (`Sections 1 → 6`) and **Automated Quick-Analysis Mode** (`POST /api/quick-analyze`) execute the same chained deterministic Python pipeline:

1. **FSI & Area Build-Up (`engine/fsi_engine.py`):**
   - `Total Sanctioned FSI = (Base + Paid + Incentive + TDR) × (1 + Fungible %)`
   - `Total Permissible BUA = Plot Area (sq. ft.) × Total Sanctioned FSI`
   - *(Track 2)* `Rehab Carpet = Existing Carpet × (1 + Extra Area %)`, `Rehab BUA = Rehab Carpet / Rehab Efficiency`
   - `Net Developer Sale BUA = Total Permissible BUA − Rehab BUA`
   - **Concessional Rehab Fungible Rule:** Fungible FSI attributable to Member Rehab BUA carries ₹0 statutory premium; premium applies only to the Developer Sale share.
   - **Escalated Transit Rent:** Calculated month-by-month with annual step-ups; `upfront_rent_months` is shifted to `Q0` as advance rent (preventing double-counting).
   - **Rehab PAAA Stamp Duty:** `Extra Free Carpet × Residential RR Rate × PAAA Stamp Duty % + (Members × ₹1,000)`.

2. **Area Reconciliation & Product Mix (`engine/product_mix_engine.py`):**
   - Splits `Net Developer Sale BUA` into Residential & Commercial BUA, applies efficiency ratios to obtain Gross RERA Carpet, isolates non-carpet circulation/common BUA (cost-bearing in Section 4), deducts `Landowner Area Share` (if `jv_area_share`), and reconciles exact unit counts & ticket sizes.

3. **Split Cost Structure (`engine/cost_engine.py`):**
   - Models `Land / JDA` (treating JV refundable deposit strictly as a `Q0` cash outlay refunded at OC, not P&L cost), `Statutory Approvals & FSI/TDR`, `Member Rehab Outflows`, split `Rehab vs. Saleable Construction (Hard + Soft + Contingency)`, and `Marketing Overheads`.

4. **Phased Cash Flows, Debt/IDC & Returns (`engine/cashflow_engine.py`):**
   - **Bookings & Collections (`Q0..QN`):** Escalated bookings `(1 + esc_pa)^((q-1)/4)` collected via RERA construction-linked milestones (`10%` booking + `85%` S-curve construction + `5%` OC).
   - **Debt & Cash Sweep:** Construction debt draws against negative operating cash flows from `Q1` onward up to `Debt Ratio × (Construction + Statutory)`, accrues quarterly IDC (`interest_pa / 4`), and sweeps surplus operating cash to repay interest & principal before equity distributions.
   - **Metrics:** Exact bisection solver for **Project IRR** (unlevered) and **Equity IRR** (levered), annualized via `(1 + r_q)^4 - 1`; **Project NPV** discounted at WACC; **Peak Funding** (`min(cumulative CF)`); and linearly interpolated **Payback Period**.

5. **Sensitivity & Track Stress (`engine/sensitivity_engine.py`):**
   - Full deterministic re-evaluation across a **5×5 Selling Price (`-10%..+10%`) × Construction Cost (`-10%..+10%`)** grid, plus Track 2 **Extra Area % & Construction Delay** stress tests and Track 1 **Outright vs. JV Revenue/Area Share** comparison.

---

## 4. AI / LLM Value-Add vs. Deterministic Boundary

All LLM calls run via **Groq (`openai/gpt-oss-120b`)** in `engine/ai_copilot.py` (with offline deterministic fallbacks):
- **Where AI Adds Value:**
  1. **Natural-Language Intake (`parse_site_brief` & Quick-Analysis Mode):** Translates unstructured broker/society briefs into validated Section 1 inputs and unit conversions (`sq.ft / acres → sq.m`).
  2. **Stage-Gate Sanity Checks (`Sections 1–5`):** Contextualizes deterministic ratios against local IGR & RERA comps.
  3. **Investment Committee Memo & Q&A (`generate_ic_memo` & `answer_deal_question`):** Synthesizes area, returns, sensitivity corners, and market benchmarks into an executive verdict and answers natural-language "what-if" questions.
- **Strict Deterministic Guardrail:** LLMs **never** compute FSI, area reconciliation, transit rent, cash flows, IRR, NPV, or sensitivity numbers—they only interpret verified JSON outputs produced by the Python engine.
