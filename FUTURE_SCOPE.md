# PropFeas AI — Future Scope & Product Roadmap

> **Purpose:** A simple, high-level overview of the enhancements planned for PropFeas AI beyond this MVP prototype—explaining what is built today and how each module can evolve into a production-grade real estate underwriting platform.

---

## Roadmap Summary

| # | Area | Today (MVP Prototype) | Future Plan |
| :--- | :--- | :--- | :--- |
| 1 | **Land Identification** | Manual plot area & micro-market selection | Interactive map with coordinates & plot polygon drawing |
| 2 | **Road Width Automation** | Manual road width (`m`) input or quick pills | Auto-calculated from map coordinates & road layers |
| 3 | **Booking Schedule** | 3 fixed CLP templates + read-only quarterly table | Fully editable quarter-by-quarter booking & milestone table |
| 4 | **Mix & Price Optimizer** | Tests 4 fixed presets across ±10% price points | Continuous optimization using live demand & supply gaps |
| 5 | **Cost Automation** | Static per-market JSON cost defaults | Live construction cost benchmarking via LLM + web search |
| 6 | **Finance & Loan Engine** | Single debt cap % with annual interest & sweep | Full tranche-based loan management & escrow cashflow |
| 7 | **Sales Velocity & Inflow** | IGR trend + RERA mean absorption via Groq | Competitor-aware Sales Velocity (SV) & launch timing model |
| 8 | **Cost Outflow Logic** | Standard Bell/S-curves & upfront/OC rules | Stage-wise construction & vendor payout curve engine |
| 9 | **Quick Feasibility Logic** | Brief parser + default micro-market fallback | Smarter end-to-end auto-underwriting with confidence bands |

---

## Planned Enhancements (Detailed)

### 1. Land Identification (Interactive Map & Plot Drawing)
Users will be able to enter latitude/longitude coordinates, search an address/CTS number, or draw the exact land parcel boundary directly on an interactive map. The tool will automatically compute accurate plot area, shape/frontage, and micro-market location without manual conversion.

### 2. Automated Road Width Calculation
Once a plot is pinpointed or drawn on the map, the system will automatically identify all abutting roads and calculate the exact road width from GIS / municipal Development Plan (DP) layers. This removes human guesswork when determining eligible Base FSI, Paid FSI, and TDR slabs.

### 3. Fully Editable Booking & Payment Schedule
Instead of choosing only from the 3 preset CLP templates (`Standard RERA`, `20:80 Possession`, `Front-Loaded`), users will get a fully editable booking and collection grid. Developers will be able to customize quarterly unit bookings, specific slab percentages, tower-wise launch dates, and bespoke buyer payment plans directly in the table.

### 4. Smarter Ticket-Size & Product Mix Optimizer
Currently, the optimizer tests 4 pre-defined unit mix recipes per market. In the future, it will dynamically solve for the optimal unit sizes (`sq. ft.`), unit counts, and pricing per BHK using granular micro-market sales velocity, unsold inventory gaps, and buyer ticket-size affordability data.

### 5. Automated Construction & Input Costs (LLM + Web Search)
Instead of relying on static cost tables in JSON, an AI research workflow using web search + LLMs will pull current local construction rates (cement/steel/MEP labor trends, CPWD indices, and comparable contractor benchmarks) matched to the building height and tower typology.

### 6. Automated Finance Costs & Full Loan Management System
The current single debt-ratio cap and annual interest calculation will expand into a complete project-finance module supporting multiple debt tranches (land loan, construction finance, NBFC lines), moratorium periods, processing/structuring fees, RERA 70% escrow retention rules, and quarterly repayment schedules.

### 7. Competitor-Aware Sales Cash Inflow & Velocity (SV) Model
Sales Cash Inflow prediction will evolve into a dedicated **Sales Velocity (SV)** engine that factors in nearby comparable projects, active competitor launch pipelines, competitor pricing, historical absorption curves, and expected completion timelines—producing far more accurate quarterly collection forecasts.

### 8. Improved Cost Outflow Prediction Logic
Outflow prediction will move beyond generic Bell/S-curves to granular engineering-linked schedules—tying cash outflows directly to physical stages (approvals, excavation, podium, RCC slabs, facade, MEP, OC finishing), contractor retention money, and material payment cycles.

### 9. Overhauled Quick Feasibility Estimation Logic
The 1-Click Quick Analysis mode will be redesigned from a simple brief-extractor-plus-defaults into a smart preliminary underwriting engine that infers realistic deal structures, phased timelines, risk flags, and best/base/worst return ranges from minimal site clues.

