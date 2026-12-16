# PropFeas AI — Real Estate Financial Feasibility Tool

An AI-enabled Real Estate Financial Feasibility prototype supporting **Track 1: Greenfield Development** (Outright Purchase vs. JV Revenue Share vs. JV Area Share) and **Track 2: Brownfield / Society Redevelopment** across three synthetic Maharashtra micro-markets (**Bandra West - DCPR 2034**, **Thane West - UDCPR**, **Kothrud Pune - UDCPR**).

---

## Features

- **Dual Workflow Modes:**
  - **4-Step Guided Flow + Always-Live KPI Bar (Human-in-the-Loop):**
    1. *Site & Deal Setup* (Track 1 Greenfield Outright/JV vs. Track 2 Brownfield Society Redevelopment, Quick Presets, FSI stack & itemized member outflows sidebar, collapsible advanced FSI/rehab controls including `corpus_upfront_pct`, and full-building advisory parking/envelope checks)
    2. *Mix, Pricing & Costs* (Elasticity-driven Ticket-Size & Product Mix Optimizer with 3 distinct trade-offs, constrained integer unit mix, 3 selectable CLP milestone plans, collapsible cost/capital benchmarks, and live Costing Split with interactive `i` formula drawers)
    3. *Cashflow (`Y0–YN`)* (Year-on-Year Revenue Cash Inflow `%` & Individual Cost Outflow `%` tables, `Predict Sales Cash Inflow (AI + IGR)` using IGR transaction trends, `Predict Cost Outflows (Smart Logic)` using Bell/front-loaded/rent curves with hover `i` logic explanations, plus live Net CF & IRR ledger)
    4. *Feasibility & AI Analyst Dashboard* (6 Decision KPIs, Area Waterfall, Cost & Revenue breakdown, `Y0–YN` annual cash flow chart & CSV export, 5×5 Selling Price × Construction Cost sensitivity, Side-by-Side Scenario Comparison, Groq IC Memo & Interactive What-If Analyst)
  - **Automated 1-Click Quick-Analysis Mode:** Paste a natural-language deal brief and run the full deterministic + AI model in one step (syncing header KPIs and editable Step 1–3 inputs).
- **IGR & RERA Grounded Synthetic Data (`data/`):**
  - `igr_transactions.json` / `.csv` (210 registered transactions across `2025-Q1` to `2026-Q4`)
  - `rera_projects.json` / `.csv` & `rera_unit_mix.csv` (15 MahaRERA-style projects)
  - `regulatory_benchmarks.json` (`DCPR 2034` & `UDCPR` road-width slabs, cost norms, & advisory envelope/parking norms)
  - `market_demand_curves.json` (configuration ticket-size elasticity curves & CLP collection templates)
- **Embedded Architecture & Methodology Walkthrough:** Accessible directly in the UI (**Architecture & Logic** button) and documented in [ARCHITECTURE_AND_LOGIC.md](ARCHITECTURE_AND_LOGIC.md).

---

## Quick Start (Python 3.11+)

1. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```
2. **Configure Groq AI environment:**
   Copy `.env.example` to `.env` and add your Groq API key:
   ```env
   GROQ_API_KEY=your_groq_api_key_here
   GROQ_MODEL=openai/gpt-oss-120b
   GROQ_BASE_URL=https://api.groq.com/openai/v1
   ```
   *(If no API key is configured, all AI features gracefully fall back to deterministic parsers and analysts.)*
3. **Run the server:**
   ```bash
   python server.py
   ```
4. Open **http://127.0.0.1:8000** in your browser.

---

## Regenerating Synthetic Data

```bash
python -X utf8 scripts/generate_synthetic_data.py
```
