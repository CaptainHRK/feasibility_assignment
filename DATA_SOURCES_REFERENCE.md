# PropFeas AI — Data Sources, Schemas & Field Logic Reference

> **Purpose:** Crisp reference covering (1) the synthetic datasets and schemas aligned to real-world sources (`IGR`, `MahaRERA`, `DCPR 2034 / UDCPR`), (2) key assumptions, and (3) a plain-English Manual vs. Computed table with exact formulas.

---

## 1. Synthetic Datasets & Source Alignment

| Dataset File | Scale | Authoritative Real-World Source | What It Supplies |
| :--- | :--- | :--- | :--- |
| `data/igr_transactions.json` / `.csv` | 210 deeds (`2025-Q1`–`2026-Q4`, 70/market) | **Maharashtra IGR Index-II & Ready Reckoner (ASR)** | Primary & Resale flat prices (`₹/sf`), config rates, YoY escalation %, Q4-2026 RR rates, stamp duty %, and deal volume trend. |
| `data/rera_projects.json` / `.csv` + `rera_unit_mix.csv` | 15 projects (5/market) + unit rows | **MahaRERA Project Registry (Form 1 & Form 2)** | Carpet-to-BUA efficiency ratio, Res/Comm split, unit mix shares & avg sizes, build duration (quarters), and quarterly absorption %. |
| `data/regulatory_benchmarks.json` | 3 micro-markets (`Bandra`, `Thane`, `Kothrud`) | **DCPR 2034 (Mumbai), UDCPR (Thane/Pune) & Cost Norms** | Road-width FSI/TDR slabs, % of RR premiums, land RR multiples, rehab entitlements, construction/finance defaults, and parking/setback norms. |
| `data/market_demand_curves.json` | 3 market curves + 4 CLP plans | **IGR + RERA Calibration & RERA Payment Norms** | Per-config price elasticity (`-1.15` to `-2.20`), sweet-spot tickets, and CLP payment templates (`Booking / Slab / OC`). |

---

## 2. Dataset Schemas (Aligned to Exact Source)

### 2A. IGR Transactions (`igr_transactions.json` / `.csv`)
| Schema Fields | Aligned Source | One-Line Purpose |
| :--- | :--- | :--- |
| `txn_id`, `document_number`, `sro_office` | **IGR Index-II / SRO Registry** | Unique deed ID, Sub-Registrar document number, and local SRO office. |
| `registration_date`, `quarter`, `location_id`, `micro_market` | **IGR Index-II / ASR Zone** | Registration date (`2025-Q1`–`2026-Q4`) and micro-market identifier. |
| `transaction_type`, `rera_id`, `project_name` | **IGR Deed + MahaRERA Link** | `"Primary Sale"` (linked to `rera_id`) or `"Resale"` (`rera_id = null`). |
| `asset_class`, `configuration`, `floor_number`, `floor_band`, `rera_carpet_sqft` | **MahaRERA / Index-II Spec** | Residential vs. Retail, BHK type (`1BHK–4BHK`, `Retail`), floor tier, and carpet area. |
| `ready_reckoner_rate_sqft`, `agreement_value_inr`, `rate_per_sqft_carpet`, `market_to_rr_multiple` | **ASR Ready Reckoner & Deed Value** | Govt. minimum rate, registered price (`agreement / carpet`), and Market-to-RR ratio. |
| `stamp_duty_pct`, `stamp_duty_paid_inr`, `registration_fee_inr` | **Maharashtra Stamp Act** | Stamp duty (`6%` Mumbai, `7%` Thane/Pune) and registration fee (`₹30,000` cap). |

### 2B. MahaRERA Projects & Unit Mix (`rera_projects.json` / `.csv`, `rera_unit_mix.csv`)
| Schema Fields | Aligned Source | One-Line Purpose |
| :--- | :--- | :--- |
| `rera_id`, `project_name`, `developer_name`, `location_id`, `micro_market`, `city`, `regulatory_regime` | **MahaRERA Form-A** | Official registration ID, builder info, and planning code (`DCPR 2034` / `UDCPR`). |
| `development_type`, `zoning`, `road_width_m`, `plot_area_sqm` | **Municipal DP / Sanction Plan** | Greenfield vs. Redevelopment, zoning, abutting road width, and plot size. |
| `base_fsi`, `incentive_or_paid_fsi`, `tdr_fsi`, `fungible_ancillary_fsi`, `total_sanctioned_fsi`, `total_sanctioned_bua_sqft` | **DCPR / UDCPR Sanction** | Approved FSI layers and total permitted built-up area (`Plot Area × Total FSI`). |
| `existing_members_count`, `existing_carpet_sqft`, `member_extra_area_pct`, `rehab_carpet_sqft`, `rehab_bua_sqft` | **Society Rehab Plan** | Redevelopment member obligations (`null` / `0` for Greenfield). |
| `sale_bua_sqft`, `efficiency_carpet_to_bua`, `total_sale_rera_carpet_sqft`, `residential_sale_carpet_sqft`, `commercial_sale_carpet_sqft` | **MahaRERA Form-1 (Architect)** | Developer free-sale BUA, empirical carpet efficiency, and Res/Comm carpet split. |
| `launch_quarter`, `proposed_completion_quarter`, `project_duration_quarters`, `quarters_elapsed`, `construction_progress_pct` | **MahaRERA Quarterly Filing** | Timeline from launch to completion and current % construction progress. |
| `total_sale_units`, `booked_units`, `unsold_units`, `inventory_sold_pct`, `avg_quarterly_absorption_pct` | **MahaRERA Form-2 Inventory** | Units sold vs. unsold and average quarterly sales speed (`% sold / quarters elapsed`). |
| `unit_mix` (`config`, `asset_class`, `units`, `avg_carpet_sqft`, `booked_units`) | **MahaRERA Unit Breakdown** | Configuration-level counts, average carpet sizes, and bookings (`rera_unit_mix.csv`). |

### 2C. Regulatory & Demand Benchmarks (`regulatory_benchmarks.json` & `market_demand_curves.json`)
| Schema Block | Aligned Source | One-Line Purpose |
| :--- | :--- | :--- |
| `road_width_slabs` (`<9m` to `24m+`) | **DCPR 2034 / UDCPR Rules** | Sets `base_fsi`, `paid_fsi`, `max_tdr_fsi`, `redev_incentive_fsi`, and `fungible_res/comm_pct`. |
| `premium_rates_pct_of_rr` & `greenfield_defaults` | **MCGM/TMC/PMC RR & Stamp Act** | % of RR charged for FSI/TDR/Fungible, land RR multiple (`1.30–1.55×`), and stamp duty/JV defaults. |
| `redevelopment_norms` | **Maharashtra CHSL Practice** | Default extra free area (`28–35%`), corpus, monthly rent, escalation, shifting, `5%` PAAA duty, `0.72` rehab eff. |
| `cost_and_finance_defaults` & `envelope_and_parking` | **Cost Indices & Planning Norms** | Default hard/soft/marketing costs, debt %, interest, WACC, setbacks, 10% RG, 45m aviation NOC, and parking bays. |
| `demand_curves` & `collection_templates` | **IGR/RERA Elasticity & CLP** | Per-BHK price elasticity (`-1.15` to `-2.20`) for Optimizer + 4 CLP templates (`10/85/5`, `20/0/80`, `25/70/5`, `100/0/0`). |

---

## 3. Field-Wise Manual vs. Computed Logic

**Mode Legend:** **Manual** = user enters; **Default + Override** = auto-filled from IGR/RERA/Reg, editable by user; **Computed** = pure formula (locked).

### 3A. Step 1 — Site, Deal Setup, FSI & Member Entitlements
| Field | Mode | Source | One-Line Logic & Formula |
| :--- | :--- | :--- | :--- |
| `scenario`, `location_id`, `zoning`, `plot_area_sqm`, `road_width_m` | **Manual** | User (or AI Brief) | Core site inputs; converts `Plot Sq.Ft = Plot Sq.M × 10.7639` and matches `road_width_m` to FSI slab. |
| `acquisition_structure` *(Track 1)* | **Manual** | User | Selects `Outright`, `JV Revenue Share`, or `JV Area Share`. |
| `land_cost_cr` *(Track 1 Outright)* | **Default + Override** | User / IGR RR | User quote or `(Plot Sq.Ft × Q4-2026 Res RR × Market Multiple) / 1 Cr`. |
| `land_stamp_duty_pct` / `landowner_share_pct` / `refundable_deposit_cr` | **Default + Override** | User / Reg Norms | Stamp duty (`6–7%`), JV landowner share (`26–36%`), or JV deposit (`6–7%` of benchmark land, returned at OC). |
| `existing_members_count`, `existing_carpet_sqft` *(Track 2)* | **Manual** | User | Existing society flats count and total existing RERA carpet area (`sq. ft.`). |
| `base_fsi`, `paid_fsi`, `incentive_fsi`, `tdr_fsi`, `fungible_pct` | **Default + Override** | User / DCPR-UDCPR | Pre-filled from road-width slab; `Total FSI = (Base + Incentive + Paid + TDR) × (1 + Fungible %)`. |
| `Total BUA`, `Rehab BUA`, `Net Sale BUA` | **Computed** | Python Engine | `Total BUA = Plot Sq.Ft × Total FSI`; `Rehab BUA = Existing Carpet × (1 + Extra%) / 0.72`; `Sale BUA = Total − Rehab`. |
| `paid_fsi_premium_cr`, `tdr_purchase_cr`, `sale_fungible_premium_cr` | **Computed** | IGR RR + Reg | `BUA × RR Rate × Statutory %` (concessional rule charges `₹0` fungible premium on Rehab BUA share). |
| `corpus_total_cr`, `rent_total_cr`, `shifting_brokerage_cr`, `paaa_stamp_duty_cr` *(Track 2)* | **Default + Computed** | User / RERA + IGR | Corpus split `Y0/OC`; Rent escalates yearly (`base × (1+esc)^yr`) with advance months shifted to `Y0`; PAAA = `Extra Carpet × RR × 5%`. |
| `estimated_height_m`, `required_parking_bays`, `rg_open_space_sqm` | **Computed** | DCPR-UDCPR | Advisory checks: height (`45m` NOC trigger), `10%` RG (`>=1000 sqm`), and full-building parking bays (incl. rehab & JV). |

### 3B. Step 2 — Product Mix, Editable Rates, Costs & CLP Schedule
| Field | Mode | Source | One-Line Logic & Formula |
| :--- | :--- | :--- | :--- |
| `residential_bua_pct`, `res_efficiency`, `comm_efficiency` | **Default + Override** | User / RERA | `100/0` or RERA Mixed ratio (`~85/15`); `Gross Carpet = Sale BUA × Efficiency` (remainder = non-carpet common BUA). |
| `net_dev_saleable_carpet_sqft` | **Computed** | Python Engine | `Gross Carpet − Landowner Area Share` (deducted only for `JV Area Share`). |
| `unit_mix` (`active`, `share_pct`, `avg_carpet_sqft`) | **Default + Override** | User / RERA | Pre-filled from local RERA sizes/shares; active shares sum to `100%` per asset class. |
| `igr_rate_sqft` *(Editable Rate Column)* | **Default + Override** | User / IGR | Defaults to config-wise IGR Primary median (fallback `Primary Median × [0.96–1.08]`); user edit updates downstream price. |
| `units`, `avg_ticket_cr`, `weighted_res_price_sqft` | **Computed** | Python Engine | Constrained integer unit fit `<= Saleable Carpet`; `Ticket = (Avg Carpet × Rate) / 1 Cr`; `Weighted Price = GDV / Reconciled Carpet`. |
| `rehab_hard`, `sale_res_hard`, `sale_comm_hard`, `soft_pct`, `cont_pct`, `mktg_pct` | **Default + Override** | User / Reg Norms | `Hard = BUA × Rate`; `Soft/Cont = Hard × %`; `Total Cost = Land/JDA + Statutory + Members + Construction + Marketing`. |
| `base_res_price_sqft`, `price_escalation_pa_pct`, `construction_quarters`, `quarterly_absorption_pct` | **Default + Override** | Sec 3 + IGR + RERA | `Base Price` pulls weighted mix rate; `Escalation` from IGR YoY growth; `Duration & Absorption` from RERA means. |
| `collection_mode` & `booking_schedule` (`Q1..QN`) | **Default + Computed** | CLP + Python | Simulates `Q1` launch + `Q2+` absorption, escalates price `(1+esc)^((q-1)/4)`, and applies Bell-curve slab + CLP rules (`100%` post-OC). |

### 3C. Step 3 & Step 4 — Cashflow, Returns, Sensitivity & AI
| Field | Mode | Source | One-Line Logic & Formula |
| :--- | :--- | :--- | :--- |
| `inflow_pct[Y0..YN]` & `outflow_pcts[row][Y0..YN]` | **Default / AI / Manual** | CLP / Groq / User | Defaults from `booking_schedule` & Bell/upfront rules; editable in Step 3 (`100%` row sum) or predicted via AI/Smart buttons. |
| `debt_drawn_y`, `interest_y`, `tax_y` | **Computed** | Python Engine | Y0 equity-funded; Y1+ draws up to `(Const + Stat) × Debt%` on deficit, accrues `Opening Debt × Rate`, sweeps surplus to repay. |
| `gross_margin_pct`, `net_margin_pct` | **Computed** | Python Engine | `Gross = (Dev Rev − Unlevered Cost) / Dev Rev`; `Net = (Gross Profit − IDC − Tax) / Dev Rev`. |
| `project_irr_pct`, `equity_irr_pct`, `project_npv_cr` | **Computed** | Python Engine | Hardcoded bisection IRR on `unlevered_cf` / `equity_cf`; `NPV = sum(unlevered_cf / (1 + WACC)^t)`. |
| `peak_equity_funding_cr`, `payback_years` | **Computed** | Python Engine | `Peak Eq = abs(min(0, min(CumEq)))`; `Payback = (y−1) + (-CumEq[y−1] / (CumEq[y] − CumEq[y−1]))`. |
| `sensitivity_matrix` & `optimize_mix_and_pricing` | **Computed** | Python + Curves | Re-runs full cashflow over `±10%` Price × Cost (25 cells) and 4 mixes × 5 prices with elasticity (`1.40×` hike / `0.85×` discount). |
| Brief Intake, Inflow Forecast, IC Memo, What-If | **AI Synthesis** | Groq LLM (`gpt-oss-120b`) | Extracts inputs, forecasts `Y0..YN` sales `%`, writes IC memo, and maps What-If queries to Python overrides (offline fallbacks included). |

---

## 4. Key Assumptions & Limitations

1. **Synthetic Data (`SEED = 42`):** All 210 IGR deeds (`2025-Q1`–`2026-Q4`) and 15 MahaRERA projects are deterministic synthetic substitutes, not live government API feeds.
2. **Open-Land RR Proxy:** Greenfield benchmark land cost uses `Q4-2026` Residential carpet Ready Reckoner × `1.30–1.55×` rather than separate parcel-level open-land ASR rates.
3. **Static Cost & Capital Benchmarks:** Construction costs (`₹/sf BUA`), soft costs, debt %, interest, and WACC are fixed micro-market defaults (not live CPWD/RBI feeds), all user-overridable.
4. **Mixed-Zoning Blending:** `Mixed` zoning blends Residential/Commercial fungible caps and RR rates `85% / 15%` in Step 1 until refined in Step 2.
5. **Advisory Physical Envelope:** Setbacks, 10% RG open space, 45m aviation NOC, and parking bays are rule-of-thumb compliance alerts rather than architectural CAD checks.
