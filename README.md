# BizOps · Leads Dashboard

A self-contained static dashboard for lead generation: acquisition by channel,
the marketing-to-sales conversion funnel (Lead → MQL → SQL → Opportunity →
Customer), new-vs-converted trend, lead-status mix, and per-channel performance.

Part of the **BizOps** dashboard suite:

- **bizops-pipeline** — sales pipeline
- **bizops-leads** — lead generation & conversion (this repo)
- **bizops-kpi** — executive KPI overview

## Stack

Plain HTML/CSS + a small dependency-free inline-SVG chart library
(`assets/charts.js`). No build step. Colors use a validated, colorblind-safe
palette and adapt to light/dark mode.

> Data in this dashboard is **mock/demo data** baked into `index.html`. Swap the
> data arrays (or wire them to an API) to go live.

## Run locally

```bash
python3 -m http.server 8000
# open http://localhost:8000
```

## Deploy

Deploys to Vercel as a static site — no configuration required.
