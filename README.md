# PropFeas AI — Real Estate Financial Feasibility Tool

An AI-enabled Real Estate Financial Feasibility prototype supporting **Track 1: Greenfield Development** (Outright Purchase vs. JV Revenue Share vs. JV Area Share) and **Track 2: Brownfield / Society Redevelopment** across three synthetic Maharashtra micro-markets (**Bandra West - DCPR 2034**, **Thane West - UDCPR**, **Kothrud Pune - UDCPR**).

---

## Features

- **Dual Workflow Modes:**
  - **6-Step Guided Flow (Human-in-the-Loop):**
    1. *Site & Baseline* (Plot geometry, zoning, road width, acquisition structure or existing society density)
    2. *Regulatory FSI & Entitlements* (Base, Paid, Incentive, TDR, Fungible FSI, concessional rehab fungible rule, corpus, escalated transit rent, shifting/brokerage, PAAA stamp duty)
    3. *Development & Product Mix* (Res/Comm BUA split, BUA-to-RERA Carpet efficiency ratios, JV area share deduction, unit configuration mix)
    4. *Cost Structure & Statutory Outflows* (Land/JDA, FSI/TDR & municipal approvals, split Rehab vs. Saleable hard/soft/contingency costs, Q0 upfront cash)
    5. *Revenue, Phasing & Financing* (Escalated selling prices, RERA milestone vs. uniform collections, debt drawdown/IDC/cash sweep, IRR, NPV, Peak Funding, Payback)
    6. *Executive Feasibility Dashboard & Sensitivity* (Area Waterfall, Cost & Revenue breakdown, `Q0–QN` cash flow chart & CSV export, 5×5 Selling Price × Construction Cost matrix, Track-specific stress tests, Groq IC Memo & Analyst Q&A)
  - **Automated Quick-Analysis Mode:** Paste a natural-language deal brief and run the full deterministic + AI model in one step.
- **IGR & RERA Grounded Synthetic Data (`data/`):**
  - `igr_transactions.json` / `.csv` (210 registered transactions across `2025-Q1` to `2026-Q4`)
  - `rera_projects.json` / `.csv` & `rera_unit_mix.csv` (15 MahaRERA-style projects)
  - `regulatory_benchmarks.json` (`DCPR 2034` & `UDCPR` road-width slabs & cost norms)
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
