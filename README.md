# Parental leave calculator

A small tool to **estimate Swedish parental benefit (föräldrapenning) and household cash flow** for two parents: weekly timelines, monthly income charts, and an optional **fair split** of the combined pool (earned salary + parental cash over the modelled period).

This is a **planning model**, not official advice. Försäkringskassan’s rules, SGI caps, and your actual days can differ—use the numbers as orientation for conversations and budgeting.

## What it does

- **Inputs**: Monthly salaries (SEK), shared SGI day pool, one parent’s leave length in the baby’s first year, double days, replacement rates (FK + optional employer *föräldralön* top-up), optional “leave already in progress” and SGI day adjustments, optional cap on the other parent’s post–month 13 full-rate leave.
- **Outputs**: Summary metrics, **fair split** (by share of earned income or 50/50) with a suggested net transfer, **monthly** parental vs household income chart (Altair), and a **week-by-week** table.
- **Core logic** lives in `parental_leave.py`; the browser UI is `app.py` (Streamlit).

## Requirements

- **Python 3.11+**

## Setup

From the project directory:

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install "altair>=5.0.0" matplotlib pandas "streamlit>=1.28.0"
```

Versions match `pyproject.toml`.

## Run the web app

```bash
streamlit run app.py
```

Opens the interactive calculator in your browser.

## Run the default script (plot + console)

Running the module uses built-in defaults, prints a short summary and the first weeks of the timeline, and writes **`monthly_income.png`** (matplotlib):

```bash
python parental_leave.py
```

You can also `import parental_leave` and call `compute_parental_leave(...)` from your own code—see the docstring in `parental_leave.py` for parameters.

## Project layout

| File | Role |
|------|------|
| `app.py` | Streamlit UI |
| `parental_leave.py` | Calculation engine, timeline, fair split |
| `.streamlit/config.toml` | Streamlit UI defaults |
