# ITSM Analytics & Automated Audit System

[**Open the live Streamlit dashboard ↗**](https://itsm-analytics-automated-audit-system-6acuubaqbzvlzezvptfozv.streamlit.app/)

Explore 26,000 synthetic tickets. Changes last for your session only. Please use synthetic data for uploads.

![Python](https://img.shields.io/badge/Python-3.11%2B-2768A2)
![Streamlit](https://img.shields.io/badge/Streamlit-dashboard-E34343)
![SQLite](https://img.shields.io/badge/SQLite-local-16446B)
![License](https://img.shields.io/badge/license-MIT-13886B)

Relay helps service desk leads reconcile ticket flow, investigate missed targets and turn audit findings into assigned actions. Its 12 Streamlit pages use one reporting contract across dashboards and monthly Excel and PDF packs.

![Executive dashboard with synthetic ticket totals](screenshots/overview.png)

## Why it matters

A team can resolve tickets faster while its backlog grows. In the seeded December extract, MTTR fell by 0.90 hours, yet 2,048 arrivals against 1,968 resolutions left 80 additional tickets open. Compare the [service review](docs/BUSINESS_INSIGHTS.md) with [34 executable SQLite analyses](sql/portfolio.sql).

## Start locally

Use Python 3.11 or later with a compatible dependency set. The local validation used Python 3.14. Run from the repository root.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m streamlit run app.py --server.address 127.0.0.1
```

On Windows PowerShell use `py -m venv .venv` and `.\.venv\Scripts\Activate.ps1` for the first two commands. Open the local address printed by Streamlit.

The default app creates an isolated in-memory database per browser session. For persistent single-user operation set the environment variable `ITSM_DB=sqlite:///database/service.db` before launching. First launch initializes SQLite with 26,000 synthetic tickets from January through December 2025. Seed 42 fixes generated demand, seasonality, peak hours, queue imbalance, bad documentation, dependencies and classification errors. [Inspect 250 example records](data/sample/tickets.csv).

To regenerate the full CSV, XLSX and SQLite versions run `python -m src.store` with the server stopped. **This replaces the ticket extract and clears overrides.** Back up the database first if you have work to keep. Full extracts and generated reports are ignored by Git.

## Walkthrough

1. Choose Calendar and December 2025. Filter by client or queue. Compare creations and resolutions by their own event timestamps. Burn rate divides resolutions by creations. Open includes pending. [All KPI formulas](docs/KPI_DEFINITIONS.md)
2. Drill into Ticket Analytics, inspect approaching targets in SLA Performance and compare agents by sample size, impact and workload. Settings supports elapsed and business hours, holidays and client exceptions.
3. Review the 12 weighted checks in Automated Audit. Save an override, then register the corrective owner and deadline in Action Tracker. Only decided weights enter the score. [Audit method](docs/AUDIT_METHODOLOGY.md)
4. Use Ticket Ageing for unresolved dependencies and Root Cause Analysis for TF-IDF and K-means patterns. Compare inferred groups with recorded causes.
5. Select Full history for Predictive Analytics. Use MPR Report Generator with a calendar month or 21st–20th cycle for a prior-period comparison.
6. For a new extract, map CSV or XLSX fields in Data Upload. Inspect validation counts before replacing data. [Field definitions](docs/DATA_DICTIONARY.md)

![SLA monitoring dashboard](screenshots/sla.png)

## Design

```mermaid
flowchart LR
  A[Seeded NumPy generator] --> C[Pandas validation and IST conversion]
  B[CSV or Excel] --> C
  C --> D[(SQLite via SQLAlchemy)]
  D --> E[KPIs and YAML audit rules]
  D --> F[Scikit-learn estimates]
  E --> G[Streamlit and Plotly]
  F --> G
  E --> H[OpenPyXL and ReportLab]
  G --> I[Actions and overrides]
  I --> D
```

```mermaid
erDiagram
  TICKETS ||--o{ OVERRIDES : receives
  TICKETS {
    text ticket_id PK
    text client
    datetime created
    datetime resolved
  }
  OVERRIDES {
    text ticket_id PK
    text parameter PK
    text result
  }
  ACTIONS {
    text action_id PK
    text client
    text owner
    text target
    text status
  }
  RUNS {
    datetime run_at
    text summary
  }
```

Actions associate by client name. Runs record load summaries independently. See [runtime design](docs/ARCHITECTURE.md) for import and persistence behavior.

## Model results

With 20,014 earlier resolved examples and 5,132 later decided outcomes, logistic regression scored 0.631 ROC-AUC, random forest 0.627 and gradient boosting 0.633. Boosting recall was only 16.4% at the 50% threshold. Keep SLA clocks as the escalation control. The weekday forecast reduced daily MAE from 26.51 to 14.93 on the final 30 days. [Full evaluation and confusion matrices](docs/MODEL_EVALUATION.md)

## Validation and deployment

```sh
ruff check .
python -m pytest -q
docker build -t relay-itsm .
docker run --rm -p 127.0.0.1:8501:8501 -v relay-db:/app/database relay-itsm
```

The [CI workflow](.github/workflows/ci.yml) covers linting, tests and Streamlit navigation on Linux, macOS and Windows after a push or pull request. Local validation does not establish hosted CI status.

For Streamlit Community Cloud, choose main, app.py and Python 3.12. Leave ITSM_DB unset. Only the initial synthetic database is shared. Imports, actions, reviews and calculated results stay in a temporary session. Use synthetic inputs only. Export work before leaving the session.

## Limits and next steps

The demo assumes one approved pause per ticket. Historical pending counts use current status. Catalogue checks depend on trustworthy item codes. Synthetic validation cannot establish production performance. Future work includes status history, multiple pause intervals, reviewer identity, probability calibration and authenticated multi-user storage.

Released under the [MIT License](LICENSE).

## PowerPoint from a Raw worksheet

Choose MPR Report Generator → PowerPoint from Raw workbook. Upload the unmodified XLSX with three calendar months of tickets. Use the matching 22-slide reference file or place a private copy at data/private/template.pptx on a trusted local installation. Select the month and generate the deck. This workflow reads only the export, bypassing SQLite, dashboard filters and synthetic SLA rules. Never deploy the private template in a shared environment.

The report deduplicates ticket IDs, counts arrivals by creation date and uses resolution date for SLA decisions, survey scores and productivity. Blank SLA decisions are excluded. MTTR is mean wall-clock days. Open count is the extract snapshot. Scores use points earned divided by twice the survey count. The template uses a 95% target. To label location codes locally, supply a JSON object such as `{"A1":"North office"}` in the ignored file `data/private/locations.json`. The confidential PowerPoint template is excluded from this repository. The dashboard, Excel and PDF workflows run without it. Slide 20 automatically audits every resolution. Download the ticket audit workbook for findings and actions. You can optionally retain a verified manual audit for the matching month instead. See the [audit methodology](docs/AUDIT_METHODOLOGY.md). Unavailable history may appear as zero volume, so provide all three months.
