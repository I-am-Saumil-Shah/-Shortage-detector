# Shortage Alpha: auto-updating setup (free)

Files: `index.html` (the app), `data.json` (created by the job), `scripts/update.py`, `scripts/config.json`, `.github/workflows/update.yml`.

## One-time setup (about 5 minutes)
1. Create a new GitHub repo (public is simplest for free Pages), e.g. `shortage-alpha`. Upload everything in this folder.
2. Settings > Pages > Source: "Deploy from a branch" > `main` / root. Your app will be at `https://<user>.github.io/shortage-alpha/`.
3. Settings > Actions > General > Workflow permissions: "Read and write".
4. Optional: get a free key at comtradedeveloper.un.org, add it as repo secret `COMTRADE_KEY` (enables India import-trend signals).
5. Actions tab > "Refresh data" > Run workflow once. After that it runs every weekday at 17:00 IST.

## What updates automatically
- Share prices, 1M and 1Y change (Yahoo Finance chart endpoint, unofficial, may break or rate-limit).
- News-volume momentum per component (GDELT, free, no key): last 30 days vs the prior 90.
- India import value YoY per HS code (UN Comtrade, needs the free key; HS codes only fit some parts).
The page shows a "data: date" stamp and turns it red when older than 7 days.

## What does NOT update automatically
The shortage score, forecast, company links and AMFI market-cap bands are hand-maintained in index.html. News and import signals are shown beside the score; they do not change it. Update AMFI bands in Jan-Feb and Jul-Aug.
