# Freedom Broker – test assignment deliverables

Prepared 10 October 2026. Market data as of early October 2026; the latest reported SKYX period is Q2-2026.

| File | Task | What it is |
|---|---|---|
| `SKYX_Financial_Model.xlsx` | 1 | Three-statement model (IS / BS / CF, 2023A–2035E), DCF, WACC, sensitivities, scenarios, sources |
| `SKYX_Investment_Memo.pdf` | 1 | 2-page A4 investment memo: **SELL, 12-month target price $0.46 (−60% vs $1.15)** |
| `Cloud_Infrastructure_Market_Analysis.pdf` | 2 | 2-page A4 note on the global cloud infrastructure (IaaS + PaaS) market: CAGR, players, share outlook, conclusions for HNW investors |

## SKYX model – how it works

- **Cover** – recommendation, target price, key outputs, integrity checks (balance sheet balances in every year).
- **Assumptions** – every input in its own cell, each with its rationale. Two switches:
  - `Scenario` (1 = Bear, 2 = Base, 3 = Bull) drives revenue growth, gross margin and cash opex.
  - `Include Deako merger` (1/0) – the all-stock merger signed on 10-Sep-2026 (25m shares + $4m cash + $8.5m 12% notes).
- **IS / BS / CF** – fully linked. Cash comes from the cash-flow statement. Equity, PP&E, intangibles, Deako notes, NOLs and share count each have their own schedule. If year-end cash would fall below the $10m minimum, the model raises new equity at $1.00/share (the "funding gap").
- **DCF** – unlevered FCF after stock-based compensation, mid-year discounting from 31-Dec-2026:
  - Terminal value is 50% perpetuity growth (g = 3.0%) and 50% exit multiple (8x adj. EBITDA). WACC is 14.1%.
  - Fair value is discounted to the valuation date, then rolled forward 12 months at the cost of equity.
  - Sensitivity grids: WACC × g and WACC × exit multiple.
- **Scenarios** – Bear / Base / Bull / ex-Deako outputs and a probability-weighted value. These are static values produced by recalculating the model under each switch setting.
- **Data & Sources** – quarterly revenue, Q2-2026 snapshot, Deako terms, market data and source links.

Colour code: blue = input or historical data, black = formula, green = link to another sheet, yellow = key assumption.

## Data notes

- Historical figures come from SKYX's 10-K/10-K/A for FY2025, its Q2-2026 10-Q and its 8-K releases. Balance-sheet lines that are only reported in aggregate were split by the analyst; each split is flagged in a cell comment.
- Cloud market figures follow Synergy Research Group's definition (IaaS, PaaS and hosted private cloud). Shares for providers outside the top three, and all 2026E–2030E figures, are analyst estimates.
- These documents are illustrative research prepared for a selection process. They are not investment advice.
