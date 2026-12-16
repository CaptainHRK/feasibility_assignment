# PropFeas AI — Complete Variable, Data Source & Logic Reference

> **Purpose:** Section-by-section testing and logic-audit reference covering every input variable, calculated output, deterministic formula, data source (`User`, `IGR`, `RERA`, `DCPR / UDCPR`, `Calculated`, `Groq AI`), and plain-English explanation.

---

## Section 0: Market Intelligence & Synthetic Data Sources (`engine/market_data.py`)

Before any user input is entered, selecting a micro-market (`MUM_BANDRA_W`, `MMR_THANE_W`, or `PUN_KOTHRUD`) aggregates these baseline signals dynamically from `data/igr_transactions.json` (210 records), `data/rera_projects.json` (15 projects), and `data/regulatory_benchmarks.json`:

| Variable | Type | Source | Logic / Formula Used | Layman Explanation & Expected Output |
| :--- | :--- | :--- | :--- | :--- |
| `latest_rr_res_sqft` | Derived | **IGR** | Median `ready_reckoner_rate_sqft` of `2026-Q4` Residential IGR transactions | Government minimum property rate per sq. ft. used as the base for stamp duty & FSI premiums (e.g., ₹32,540 Bandra, ₹12,390 Thane, ₹10,970 Kothrud). |
| `latest_rr_comm_sqft` | Derived | **IGR** | Median `ready_reckoner_rate_sqft` of `2026-Q4` Commercial IGR transactions (fallback `1.4 × Res RR`) | Government minimum rate per sq. ft. for retail/commercial space (higher than residential). |
| `primary_res_median_sqft` | Derived | **IGR** | Median `rate_per_sqft_carpet` of all `Primary Sale` Residential IGR deals | Typical market selling price of brand-new flats per sq. ft. of RERA carpet (e.g., ₹64,128 Bandra, ₹21,099 Thane, ₹18,028 Kothrud). |
| `resale_res_median_sqft` | Derived | **IGR** | Median `rate_per_sqft_carpet` of `Resale` Residential IGR deals | Typical market price of older/second-hand flats in the same neighborhood for comparison. |
| `primary_comm_median_sqft` | Derived | **IGR** | Median `rate_per_sqft_carpet` of `Primary Sale` Commercial/Retail deals | Typical selling price per sq. ft. for new ground-floor retail shops. |
| `market_to_rr_multiple` | Derived | **IGR** | `primary_res_median_sqft / latest_rr_res_sqft` | How many times higher actual market price is than the government Ready Reckoner rate (~1.6x–2.0x). |
| `yoy_escalation_pct` | Derived | **IGR** | `((median_2026_primary / median_2025_primary) - 1) × 100` | How fast flat prices rose per year in that area based on actual registered deals (e.g., 4.80% Bandra, 8.09% Thane, 6.49% Kothrud). |
| `mean_efficiency_ratio` | Derived | **RERA** | Mean of `efficiency_carpet_to_bua` across all 5 local RERA projects | Average % of constructed area that actually becomes usable RERA carpet inside flats (~70.5%–73.5%). |
| `mean_quarterly_absorption_pct` | Derived | **RERA** | Mean of `avg_quarterly_absorption_pct` across local RERA projects | Average % of total project flats sold every 3 months (e.g., 5.89% Bandra, 9.78% Thane, 8.67% Kothrud). |
| `mean_duration_quarters` | Derived | **RERA** | Mean of `project_duration_quarters` across local RERA projects | Typical construction duration in quarters (12–16 quarters = 3 to 4 years). |

---

## Section 1: Project Setup, Site Context & Land / Society Baseline (`engine/market_data.py`)

### 1A. Inputs
| Variable | Type | Source | Logic / Default Rule | Layman Explanation |
| :--- | :--- | :--- | :--- | :--- |
| `scenario` | Input (Mandatory) | **User** (or **Groq AI** intake) | `"greenfield"` or `"redevelopment"` | Whether you are building on fresh empty land or redeveloping an old housing society. |
| `location_id` | Input (Mandatory) | **User** (or **Groq AI** intake) | `"MUM_BANDRA_W"`, `"MMR_THANE_W"`, or `"PUN_KOTHRUD"` | Which micro-market the plot is in—determines city rules, prices, and absorption speed. |
| `project_name` | Input (Optional) | **User** | Defaults to `"<Micro-Market> <Scenario>"` | Name tag for the project shown on reports and headers. |
| `plot_area_sqm` | Input (Mandatory) | **User** | Must be `> 0` (UI toggles `sq. m.` ↔ `sq. ft.` via `× 10.7639`) | Total size of the land parcel. |
| `zoning` | Input (Mandatory) | **User** | `"Residential"`, `"Commercial"`, or `"Mixed"` | Allowed building use; determines FSI fungible caps and retail split. |
| `road_width_m` | Input (Mandatory) | **User** | Must be `> 0`; matched to slab (`<9`, `9–12`, `12–18`, `18–24`, `24+`) | Width of the road touching the plot—wider roads unlock more FSI and TDR under DCPR/UDCPR. |
| `acquisition_structure` | Input (Mandatory, Track 1) | **User** | `"outright"`, `"jv_revenue_share"`, or `"jv_area_share"` | How the developer acquires fresh land: buy it outright, split sales money (JV Rev), or split flats (JV Area). |
| `land_cost_cr` | Input (Optional, Track 1 Outright) | **User** / **IGR** Fallback | If blank: `(plot_area_sqft × latest_rr_res_sqft × land_benchmark_rr_multiple) / 1e7` | Price paid to buy the land in ₹ Crores (auto-estimated from Ready Reckoner if left blank). |
| `land_stamp_duty_pct` | Input (Optional, Track 1 Outright) | **IGR** / **DCPR-UDCPR** | Default `6%` (Mumbai) or `7%` (Thane & Pune) | Government stamp duty & registration tax on buying the land. |
| `landowner_share_pct` | Input (Optional, Track 1 JV) | **User** / **Market Norm** | Default: `32%` Rev / `36%` Area (Bandra); `26%` Rev / `30%` Area (Thane/Pune); bounds `5–70%` | Share of project sales money or built carpet area given to the landowner instead of buying the land. |
| `refundable_deposit_cr` | Input (Optional, Track 1 JV) | **User** / **Market Norm** | Default: `benchmark_land_cost_cr × 6–7%` | Upfront refundable security deposit paid to landowner on Day 0 (returned at completion). |
| `existing_members_count` | Input (Mandatory, Track 2) | **User** | Integer `> 0` | Number of existing society members/tenants who must get new flats. |
| `existing_carpet_sqft` | Input (Mandatory, Track 2) | **User** | Float `> 0` | Combined current RERA carpet area of all existing members’ flats. |
| `society_category` | Input (Optional, Track 2) | **User** | `"Standard CHSL"`, `"Old / Dilapidated (>30 yrs)"`, `"Tenanted / Cessed"` | Descriptive tag for the society type. |

### 1B. Section 1 Outputs & Checkpoint
| Variable | Type | Source | Logic / Formula Used | Layman Explanation & Expected Output |
| :--- | :--- | :--- | :--- | :--- |
| `max_potential_fsi` | Output | **DCPR / UDCPR** + **Calculated** | `(base_fsi + paid_or_incentive + max_tdr) × (1 + eff_fungible_pct)` | Maximum total building multiple allowed on the plot under local road-width rules (e.g., `3.44x` for 18.3m Bandra Redev). |
| `est_max_bua_sqft` | Output | **Calculated** | `plot_area_sqft × max_potential_fsi` | Maximum total built-up area that can theoretically be built on the plot. |
| `total_acquisition_cr` | Output (Track 1 Outright) | **Calculated** | `land_cost_cr × (1 + land_stamp_duty_pct / 100)` | Full cash needed to buy the land including stamp duty. |
| `land_to_gdv_pct` | Output (Track 1 Outright) | **Calculated** | `(land_cost_per_max_bua / (primary_res_median × mean_eff)) × 100` | Sanity ratio showing what % of expected flat sales goes just to land (>48% triggers a tight-margin warning). |
| `avg_carpet_per_member_sqft` | Output (Track 2) | **Calculated** | `existing_carpet_sqft / existing_members_count` | Current average flat size per society member (quick sanity check for typos). |
| `existing_consumed_fsi` | Output (Track 2) | **Calculated** | `(existing_carpet_sqft / 0.72) / plot_area_sqft` | How much FSI the old building already uses up before adding extra free area. |
| `free_sale_headroom_pct` / `viability_status` | Output (Track 2) | **Calculated** | `(est_max_bua - est_rehab_bua_with_extra) / est_max_bua × 100`; `>=42%` Healthy, `25–42%` Tight, `<25%` Critical | Early warning showing how much of the new building is left for the developer to sell after giving members free extra area. |

---

## Section 2: Regulatory FSI Build-Up & Member Entitlements (`engine/fsi_engine.py`)

### 2A. Inputs
| Variable | Type | Source | Logic / Default Rule | Layman Explanation |
| :--- | :--- | :--- | :--- | :--- |
| `base_fsi` | Input (Optional) | **DCPR / UDCPR** | `1.00` (Mumbai DCPR 2034) or `1.10` (UDCPR Thane/Pune) | Free basic building permission that comes with every plot. |
| `incentive_fsi` | Input (Optional, Track 2) | **DCPR / UDCPR** | Road-slab norm (`0.35–0.75` Mumbai; `0.25–0.60` UDCPR) | Bonus FSI granted by the government specifically for redeveloping an existing society. |
| `paid_fsi` | Input (Optional) | **DCPR / UDCPR** | Slab `paid_fsi` (`0.30–0.50`) for Greenfield; `0.00` default for Redev (optional override) | Extra FSI bought directly from the municipal corporation by paying a Ready Reckoner premium. |
| `tdr_fsi` | Input (Optional) | **DCPR / UDCPR** | Road-slab `max_tdr_fsi` (`0.00–1.40`) | Extra FSI bought in the open market (Transferable Development Rights) and loaded onto the plot. |
| `fungible_pct` | Input (Optional) | **DCPR / UDCPR** | `35%` Res / `20%` Comm (DCPR 2034); `60%` Res / `80%` Comm (UDCPR); weighted `85/15` if Mixed | Extra percentage over gross FSI for balconies, lobbies, and elevation features (called Ancillary FSI in UDCPR). |
| `rehab_fungible_concessional` | Input (Optional, Track 2) | **DCPR / UDCPR** | Default `True` | Rule that the developer pays ₹0 fungible premium on the member rehab portion of the building. |
| `extra_area_pct` | Input (Optional, Track 2) | **DCPR / UDCPR** (Norm) | Default `35%` Bandra, `30%` Thane, `28%` Kothrud | Free extra carpet area % promised to society members on top of their current flat size. |
| `corpus_mode`, `corpus_per_sqft`, `corpus_per_member_lakhs` | Input (Optional, Track 2) | **DCPR / UDCPR** (Norm) | Default `₹1,600/sf` Bandra, `₹850/sf` Thane, `₹700/sf` Kothrud (or ₹ Lakhs/member toggle) | Cash gift paid to the society/members as a permanent maintenance fund. |
| `corpus_upfront_pct` | Input (Optional, Track 2) | **User** (Default `50%`) | `50%` paid at Q0 (vacating), `50%` paid at OC (completion) | Splits corpus payout between Day 0 and project completion. |
| `monthly_rent_per_sqft` | Input (Optional, Track 2) | **DCPR / UDCPR** (Norm) | Default `₹150/sf` Bandra, `₹65/sf` Thane, `₹52/sf` Kothrud | Monthly alternate-accommodation rent paid to members per sq. ft. of their existing carpet while building is constructed. |
| `rent_escalation_pa_pct` | Input (Optional, Track 2) | **DCPR / UDCPR** (Norm) | Default `7%` Bandra, `6%` Thane & Kothrud | Annual % increase in transit rent every 12 months. |
| `rent_duration_months` | Input (Optional, Track 2) | **RERA** | `round(mean_duration_quarters × 3 + 3)` (RERA build time + 3 months grace) | Total months of transit rent the developer pays until members move back in. |
| `upfront_rent_months` | Input (Optional, Track 2) | **DCPR / UDCPR** (Norm) | Default `12` months | Advance months of rent paid upfront at Q0 (counted inside total rent—never double-counted). |
| `shifting_brokerage_per_member` | Input (Optional, Track 2) | **DCPR / UDCPR** (Norm) | Default `₹2.5L` Bandra, `₹1.2L` Thane, `₹1.0L` Kothrud | Two-way moving & broker allowance per family. |
| `rehab_paaa_stamp_duty_pct` | Input (Optional, Track 2) | **DCPR / UDCPR** (Norm) | Default `5%` (+ ₹1,000 reg fee per member) | Stamp duty the developer pays on the new rehab agreement (taxed on the free extra area at RR rate). |
| `rehab_efficiency` | Input (Optional, Track 2) | **DCPR / UDCPR** (Norm) | Default `0.72` | Ratio converting member rehab carpet into rehab construction BUA (`rehab_carpet / 0.72`). |

### 2B. Section 2 Outputs
| Variable | Type | Source | Logic / Formula Used | Layman Explanation & Expected Output |
| :--- | :--- | :--- | :--- | :--- |
| `total_sanctioned_fsi` | Output | **Calculated** | `(base + incentive + paid + tdr) × (1 + fungible_pct / 100)` | Final FSI multiple approved for the project. |
| `total_permissible_bua_sqft` | Output | **Calculated** | `plot_area_sqft × total_sanctioned_fsi` | Total square feet of construction permitted on the plot. |
| `rehab_carpet_sqft` / `rehab_bua_sqft` | Output (Track 2) | **Calculated** | `existing_carpet × (1 + extra_area_pct / 100)`; `rehab_bua = rehab_carpet / rehab_efficiency` | Total carpet and constructed area dedicated purely to existing members (0 revenue to developer). |
| `net_sale_bua_sqft` | Output | **Calculated** | `total_permissible_bua_sqft - rehab_bua_sqft` (must be `> 0`) | Constructed area left over for the developer to build and sell. |
| `est_sale_rera_carpet_sqft` | Output | **Calculated** + **RERA** | `net_sale_bua_sqft × mean_efficiency_ratio` | Early preview of developer saleable carpet before Section 3 product mix refinement. |
| `paid_fsi_premium_cr` | Output | **Calculated** + **IGR** + **Reg** | `paid_bua × blended_rr_sqft × paid_fsi_pct_rr` (`50%` Mumbai / `40%` UDCPR) | Municipal fee paid to buy Paid FSI. |
| `tdr_purchase_cr` | Output | **Calculated** + **IGR** + **Reg** | `tdr_bua × latest_rr_res_sqft × tdr_cost_pct_rr` (`42%` Mumbai / `38%` Thane / `36%` Pune) | Cost to buy TDR certificates in the market. |
| `sale_fungible_premium_cr` | Output | **Calculated** + **IGR** + **Reg** | `taxable_fungible_bua × blended_rr × fung_rr_pct` (exempts rehab share if concessional = True) | Municipal premium for fungible/ancillary FSI on the saleable portion (`50–60%` RR Mumbai; `15–20%` RR UDCPR). |
| `rent_total_cr`, `rent_advance_q0_cr`, `rent_ongoing_cr` | Output (Track 2) | **Calculated** | Month-by-month sum `base_monthly × (1 + esc)^(m // 12)`; first `upfront_rent_months` = Q0 advance | Total escalated transit rent split cleanly into Day-0 advance and ongoing quarterly rent. |
| `rehab_paaa_stamp_duty_cr` | Output (Track 2) | **Calculated** + **IGR** | `(extra_free_carpet × rr_res × paaa_sd_pct) + (members × 1000)` | Stamp duty & registration cost borne by developer on members' new free area. |
| `total_member_outflows_cr` / `q0_upfront_member_outflows_cr` | Output (Track 2) | **Calculated** | Sum of Corpus + Transit Rent + Shifting/Brokerage + PAAA Stamp Duty | Total cash paid to/for society members, highlighting how much hits Day 0. |
| `tradeoff_table` | Output (Track 2) | **Calculated** | Re-evaluates `extra_area_pct` at `-5%`, `0%`, `+5%` | Shows how giving members 5% more free area shrinks saleable area and increases stamp duty. |

---

## Section 3: Development & Product Mix (`engine/product_mix_engine.py`)

### 3A. Inputs
| Variable | Type | Source | Logic / Default Rule | Layman Explanation |
| :--- | :--- | :--- | :--- | :--- |
| `residential_bua_pct` / `commercial_bua_pct` | Input (Optional) | **RERA** + **User** | `100/0` if Residential, `0/100` if Commercial; empirical Mixed-Use RERA split (`~85/15`) if Mixed | Splits the developer's saleable BUA between apartments and retail shops. |
| `res_efficiency` / `comm_efficiency` | Input (Optional) | **RERA** | `res_efficiency` = RERA `mean_efficiency_ratio`; `comm_efficiency = min(0.84, res_eff + 0.04)` | Converts BUA into sellable RERA Carpet (higher efficiency = less wasted lobby/wall area). |
| `unit_mix` (`active`, `share_pct`, `avg_carpet_sqft`) | Input (Mandatory sum 100%) | **RERA** | Pre-filled from local RERA projects' empirical `1BHK/2BHK/3BHK/4BHK/Retail` shares and sizes; active shares per asset class must sum to `100%` | Decides how many 1BHK, 2BHK, 3BHK, 4BHK, or Retail units to build and their average sizes. |

### 3B. Section 3 Outputs
| Variable | Type | Source | Logic / Formula Used | Layman Explanation & Expected Output |
| :--- | :--- | :--- | :--- | :--- |
| `res_sale_bua_sqft` / `comm_sale_bua_sqft` | Output | **Calculated** | `net_sale_bua_sqft × (res_or_comm_bua_pct / 100)` | Constructed area allocated to residential vs. commercial buildings (cost basis for Section 4). |
| `non_carpet_common_bua_sqft` | Output | **Calculated** | `developer_sale_bua_sqft - total_gross_sale_carpet_sqft` | Corridors, staircases, walls, and lobbies—costs money to build, cannot be sold directly as carpet. |
| `landowner_total_carpet_sqft` | Output (Track 1 JV Area) | **Calculated** | `gross_sale_carpet × (landowner_area_share_pct / 100)` (`0` unless `jv_area_share`) | Flats handed over to the landowner in an Area Share JV deal. |
| `dev_res_carpet_sqft` / `dev_comm_carpet_sqft` / `net_dev_saleable_carpet_sqft` | Output | **Calculated** | `gross_carpet - landowner_carpet` | Exact net RERA carpet area left for the developer to sell (revenue basis for Section 5). |
| `units` / `reconciled_carpet_sqft` / `unallocated_residual_carpet_sqft` | Output | **Calculated** + **IGR** | Constrained floor + largest-remainder allocation so integer units stay `<= net_dev_saleable_carpet_sqft` | Exact integer units per configuration fitted strictly inside sanctioned FSI without over-allocating. |
| `weighted_res_price_sqft` / `weighted_comm_price_sqft` / `indicative_gdv_cr` | Output | **IGR** + **Calculated** | Weighted average of config IGR primary medians; `GDV = sum(reconciled_carpet × igr_rate)` | Early pre-escalation sales value benchmark based purely on today's IGR prices. |

---

## Section 4: Cost Structure & Statutory Outflows (`engine/cost_engine.py`)

### 4A. Inputs
| Variable | Type | Source | Logic / Default Rule | Layman Explanation |
| :--- | :--- | :--- | :--- | :--- |
| `jda_stamp_duty_pct` | Input (Optional, Track 1 JV) | **DCPR / UDCPR** | Default `5%` on `(benchmark_land_cr × landowner_share_pct)` | Stamp duty payable on registering a Joint Venture / Development Agreement. |
| `approval_fees_sqft_bua` | Input (Optional) | **DCPR / UDCPR** (Cost Index) | `₹400/sf` Bandra, `₹260/sf` Thane, `₹240/sf` Pune (applied to `total_permissible_bua_sqft`) | Municipal scrutiny, development, IOD, CC, and OC fees per sq. ft. of total building area. |
| `statutory_upfront_pct` | Input (Optional) | **User** (Default `50%`) | `50%` paid at Q0, remaining `50%` staggered over `Q1–Q4` | Share of FSI/TDR premiums & approvals needed upfront before launch. |
| `rehab_hard_cost_sqft` | Input (Optional, Track 2) | **Cost Benchmark** | `₹3,900/sf` Bandra, `₹2,900/sf` Thane, `₹2,700/sf` Pune (applied to `rehab_bua_sqft`) | Raw construction cost per sq. ft. to build the society members' rehab building. |
| `sale_res_hard_cost_sqft` / `sale_comm_hard_cost_sqft` | Input (Optional) | **Cost Benchmark** | Res: `₹5,200` Bandra / `₹3,400` Thane / `₹3,100` Pune; Comm: `₹5,600` / `₹3,800` / `₹3,500` | Raw construction cost per sq. ft. for the luxury/saleable residential and retail areas. |
| `soft_cost_pct` | Input (Optional) | **Cost Benchmark** | `12%` Bandra, `10%` Thane & Pune (of Hard Cost) | Fees for architects, structural/MEP engineers, PMC, legal, and MahaRERA compliance. |
| `contingency_pct` | Input (Optional) | **User** (Default `5%`) | `5%` of Hard Cost | Safety buffer for unexpected construction cost overruns. |
| `marketing_pct` | Input (Optional) | **Cost Benchmark** | `3.5%` Bandra/Pune, `4.0%` Thane (of Gross Sales Revenue) | Sales team, channel partner brokerage, and advertising spend. |

### 4B. Section 4 Outputs
| Variable | Type | Source | Logic / Formula Used | Layman Explanation & Expected Output |
| :--- | :--- | :--- | :--- | :--- |
| `land_or_jda_cr` / `refundable_deposit_cr` | Output | **Calculated** | Outright land+SD, or JDA stamp duty (JV refundable deposit kept separate as Q0 cash flow) | P&L land expense vs. refundable deposit (deposits return at OC so they aren't a permanent cost). |
| `total_statutory_cr` | Output | **Calculated** | `total_fsi_tdr_premium_cr + municipal_approvals_cr` | Combined government premiums, TDR, and municipal approval fees. |
| `rehab_total_const_cr` / `sale_total_const_cr` / `total_const_cr` | Output | **Calculated** | `Hard × (1 + soft_pct + contingency_pct)` split by Rehab vs. Sale | Total construction budget clearly separated between member rehab and developer sale towers. |
| `total_unlevered_cost_cr` | Output | **Calculated** | `land_or_jda + total_statutory + member_outflows + total_const + est_marketing` | Full project cost before bank interest and corporate tax. |
| `q0_upfront_cash_cr` | Output | **Calculated** | `q0_land_or_deposit + q0_statutory + q0_member` | Exact cash the developer needs on Day 0 before selling a single flat. |
| `all_in_cost_per_dev_carpet_sqft` | Output | **Calculated** | `(total_unlevered_cost_cr × 1e7) / net_dev_saleable_carpet_sqft` | Break-even selling price per sq. ft. of net saleable carpet (before interest & tax). |
| `pre_finance_margin_pct` | Output | **Calculated** | `(dev_base_gdv - total_unlevered_cost) / dev_base_gdv × 100` | Early profit cushion before price escalation, debt interest, and tax (<15% triggers warning). |

---

## Section 5: Revenue, Phasing, Sales Velocity & Financing (`engine/cashflow_engine.py`)

### 5A. Inputs
| Variable | Type | Source | Logic / Default Rule | Layman Explanation |
| :--- | :--- | :--- | :--- | :--- |
| `base_res_price_sqft` / `base_comm_price_sqft` | Input (Optional) | **IGR** (via Section 3) | Defaults to `weighted_res_price_sqft` / `weighted_comm_price_sqft` | Starting selling price per sq. ft. of RERA carpet at launch (Q1). |
| `price_escalation_pa_pct` | Input (Optional) | **IGR** | Defaults to IGR 8-quarter `yoy_escalation_pct` (`4.80%` Bandra, `8.09%` Thane, `6.49%` Pune) | Annual price increase applied to flats sold in later quarters: `(1 + esc)^((q-1)/4)`. |
| `construction_quarters` | Input (Mandatory, 4–32) | **RERA** | Defaults to `round(mean_duration_quarters)` (14–15 quarters) | Number of 3-month quarters required to finish construction and get OC. |
| `launch_presales_pct` | Input (Optional) | **User** (Default `15%`) | `15%` of inventory booked in `Q1` | Share of flats sold immediately at project launch. |
| `quarterly_absorption_pct` | Input (Mandatory, >0–50%) | **RERA** | Defaults to `mean_quarterly_absorption_pct` (`5.89%` Bandra, `9.78%` Thane, `8.67%` Pune) | Share of total project flats sold each quarter from Q2 until 100% sold out. |
| `annual_cashflow` (`horizon_years`, `inflow_pct`, `outflow_pcts`) | Input (Step 3 Cashflow) | **User** / **AI+IGR** / **Smart Curves** | Year-on-Year `%` split over `Y0..YN` (each row strictly validated to `100%`) | Lets users override exact yearly collection % and individual cost outflow % or click 1-click AI/Smart predictors. |
| `debt_ratio_pct` | Input (Optional) | **Finance Benchmark** | Default `45%` of `(total_const_cr + total_statutory_cr)` | Maximum construction loan limit the bank will lend as a % of construction + approval costs. |
| `interest_rate_pa_pct` | Input (Optional) | **Finance Benchmark** | Default `12.5%` Bandra, `12.0%` Thane/Pune (`r_q = rate / 4`) | Annual interest rate charged by the construction lender. |
| `wacc_hurdle_pa_pct` | Input (Optional) | **Finance Benchmark** | Default `15.0%` Bandra, `14.5%` Thane/Pune | Minimum annual return threshold (discount rate) required to approve the project. |
| `tax_rate_pct` | Input (Optional) | **User** (Default `25.17%`) | `25.17%` Indian corporate tax on positive PBT (`0%` button for Pre-Tax view) | Corporate income tax applied to positive project profit. |

### 5B. Section 5 Outputs (Core Decision Metrics & Quarterly Schedule)
| Variable | Type | Source | Logic / Formula Used | Layman Explanation & Expected Output |
| :--- | :--- | :--- | :--- | :--- |
| `gross_escalated_gdv_cr` / `dev_escalated_rev_cr` | Output | **Calculated** | Sum of escalated quarterly bookings; `dev_rev = gross × (1 - jv_rev_share)` | Total sales revenue collected over time including annual price growth (after landowner JV cut if applicable). |
| `total_idc_cr` / `peak_debt_cr` | Output | **Calculated** | Sum of annual interest `opening_debt × interest_rate_pa` until cash sweep repays debt to `0` | Total interest paid to the bank during construction, and maximum loan balance ever reached. |
| `gross_profit_cr` / `gross_margin_pct` | Output | **Calculated** | `dev_escalated_rev - total_unlevered_cost` (uses dynamically escalated marketing) | Project profit and % margin before bank interest (IDC) and tax. |
| `net_profit_cr` / `net_margin_pct` | Output | **Calculated** | `gross_profit - total_idc - total_tax` | Final take-home profit (PAT) in ₹ Crores and % of developer revenue. |
| `project_irr_pct` | Output | **Calculated** | Annualized IRR on `unlevered_cf[0..N]` (`Y0..YN` via bisection) | Annual % return earned by the whole project assuming zero bank loan. |
| `equity_irr_pct` | Output | **Calculated** | Annualized IRR on `equity_cf[0..N]` (`Y0..YN` after debt drawdowns, IDC, debt repayment & tax) | Annual % return earned on the developer's own invested cash (higher than Project IRR when debt leverage helps). |
| `project_npv_cr` | Output | **Calculated** | `sum(unlevered_cf[y] / (1 + wacc_pa)^y)` | Today's extra rupee value created above the WACC hurdle rate (`> 0` = beats hurdle). |
| `peak_equity_funding_cr` / `equity_peak_quarter` | Output | **Calculated** | `abs(min(0, min(cum_equity_cf)))` and peak year `Y#` | Worst-case cumulative cash out of the developer's pocket before sales cash turns it around. |
| `peak_unlevered_funding_cr` | Output | **Calculated** | `abs(min(0, min(cum_unlevered_cf)))` | Peak cash needed if there were no bank loan at all. |
| `payback_quarters` / `payback_years` | Output | **Calculated** | Linearly interpolated year after trough where `cum_equity_cf` crosses `>= 0` | Exact time taken for the developer to recover 100% of their invested cash. |
| `schedule` (`Y0..YN`) | Output | **Calculated** | Annual ledger of inflow %, collections, outflows, debt, IDC, tax, equity CF, cumulative CF | Unified cash flow ledger powering Step 3 Cashflow summary, Step 4 chart, and CSV export. |
| `predict_cost_cash_outflow()` | Engine | **Calculated** (`Bell` + **Norms**) | Front-loads Land/JDA/Shifting/PAAA/Q0 Statutory at `Y0`; OC Corpus; `Y1..OC` Rent; S/Bell Curve Rehab & Saleable Construction; Sales-linked Marketing | Automatically populates realistic Year-on-Year `%` splits per cost item for both Greenfield & Brownfield with hover `i` explanations. |

---

## Section 6: Sensitivity, Track Stress Tests & Groq AI Layer (`engine/sensitivity_engine.py`, `engine/ai_copilot.py`)

### 6A. Sensitivity & Stress Outputs
| Variable / Module | Type | Source | Logic / Formula Used | Layman Explanation & Expected Output |
| :--- | :--- | :--- | :--- | :--- |
| `sensitivity_matrix` (5×5) | Output | **Calculated** | Re-runs full S4→S5 engine across Price `[-10%, -5%, 0%, +5%, +10%]` × Hard Cost `[-10%, -5%, 0%, +5%, +10%]` | 25 real simulations showing `Equity IRR`, `Net Margin`, `Project IRR`, and `NPV` if prices fall or costs spike. |
| `extra_area_stress` | Output (Track 2) | **Calculated** | Re-runs S2→S5 at `extra_area_pct` `-5%`, `0%`, `+5%`, `+10%` | Tests how giving society members extra free carpet erodes developer carpet, profit, and IRR. |
| `delay_stress` | Output (Track 2) | **Calculated** | Re-runs S2→S5 at `+0`, `+2`, `+4` delay quarters (`+6/+12` escalated transit rent months) | Tests how construction delays inflate transit rent and push back cash inflows. |
| `acquisition_comparison` | Output (Track 1) | **Calculated** | Re-runs S1→S5 across `Outright` vs. `JV Revenue Share` vs. `JV Area Share` | Side-by-side table showing how JV slashes Peak Equity and boosts Equity IRR compared to buying land outright. |
| `regulatory_envelope` (`required_parking_bays`, `estimated_height_m`, `rg_open_space_sqm`) | Output | **DCPR / UDCPR** + **Calculated** | Full-building bays on `res_gross_carpet + rehab_carpet` & `comm_gross_carpet`; height vs. aviation NOC; Plot vs. RG threshold | Physical setback, height/AAI NOC, RG open space, and total building ECS parking requirements (incl. JV/rehab flats). |
| `optimize_mix_and_pricing()` | Engine + **Groq AI** | **IGR** + **RERA** + **Calculated** | Simulates mix templates across `-10%..+10%` pricing using price-elastic demand & pre-sales velocity; returns 3 distinct trade-offs | Finds top distinct strategies for `Max Equity IRR`, `Max/Balanced NPV`, and `Lowest Peak Equity`. |
| `run_quick_analysis()` | Pipeline | **Groq AI** + **Calculated** | `parse_site_brief()` → auto-fills S1–S5 from IGR/RERA/Reg → `evaluate_section6()` + full UI sync | Lets a user paste 1 sentence and jump straight to the synced Step 3 executive dashboard. |

### 6B. Groq AI Copilot Boundary (`openai/gpt-oss-120b` with Deterministic Fallback)
| Function | Where Used | Inputs Passed | Strict Boundary & Output |
| :--- | :--- | :--- | :--- |
| `parse_site_brief()` | Step 1 Quick-Fill & Quick-Analysis | Raw user text | Extracts structured Section 1 fields & converts `sq.ft`/`acres` → `sq.m` (regex fallback if offline). |
| `explain_optimizer_result()` | Step 2 Mix Optimizer | Top 3 optimizer strategies + baseline | Explains IRR, NPV, Peak Equity & absorption trade-offs grounded strictly in simulated outputs. |
| `predict_sales_cash_inflow()` | Step 3 Cashflow Inflow | IGR quarterly trend + RERA absorption + CLP + track | Predicts normalized `Y0..YN` sales inflow `%` + `logic_summary` + yearly rationale (deterministic IGR fallback if offline). |
| `generate_ic_memo()` | Step 4 Dashboard | Full S6 summary + `regulatory_envelope` + 5×5 corners | Drafts IC Verdict (`APPROVE` / `CONDITIONAL APPROVE` / `PASS / RESTRUCTURE`), thesis, regulatory/parking note & risks. |
| `run_what_if_analyst()` | Step 4 What-If Analyst | Natural-language question + verified S6 model | Extracts validated parameter overrides (Groq or regex fallback), re-runs `evaluate_section6()`, and explains Base vs. What-If deltas. |
