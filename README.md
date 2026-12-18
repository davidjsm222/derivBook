# derivBook

VIEW ON VERCEL: https://derivative-book.vercel.app/#/

A small derivatives book priced from first principles. Build a book of options, futures and convertibles on real tickers, load live market data, then shock the book to see which positions move, by how much, and why.

The pricing engine is plain Python. The site runs that same engine in your browser through Pyodide, so there's no pricing server.

## What's in it

- **Explorer.** One instrument at a time: price, delta, gamma and theta as spot, vol, time and rates move.
- **Book.** Set the market, add positions, and load live data. Set the book when it's ready.
- **Exposure.** Run the set book through preset and custom scenarios: an exposure map by position and scenario, plus combined scenarios with the interaction each one adds.

| Instrument | Model |
|---|---|
| European call / put | Black-Scholes |
| American call / put | CRR binomial tree with early exercise |
| Index future | Cost of carry, S·e^((r−q)T) |
| 3-month SOFR future | 100 minus the 3-month rate |
| Convertible bond | Tsiveriotis-Fernandes tree: the equity part discounted at r, the debt part at r plus the credit spread |

Greeks come from bump-and-reprice. On tree-priced instruments, the bump is set to one node period of the tree, so the tree's grid noise cancels out.

## Live data

"Load live data" on the Book tab calls `/api/market`, a Vercel Python function that wraps `scripts/data.py`.

| Input | Source |
|---|---|
| Spot | Yahoo Finance, about 15 minutes delayed |
| Rate | 13-week T-bill (`^IRX`), converted from bank discount to a continuous rate |
| Dividend yield | Last 12 months of dividends over price. Indexes use their ETF (SPX → SPY) |
| Volatility | Indexes: their vol index (VIX, VXN, RVX). Stocks: 1-year realized |
| Credit spread | Rating inferred from interest coverage (Damodaran's synthetic-rating table), then that rating bucket's ICE BofA spread from FRED (St. Louis Fed) |

Any number can be typed over. A ticker the endpoint can't find keeps the numbers you entered.

## Layout

```
scripts/     the engine: market, pricing, trees, derivatives, greeks, book, shock, batch
             api.py      the entry point the browser calls
             data.py     live data (yfinance, FRED); runs server-side only
api/         market.py   Vercel function: /api/market?keys=SPX,AAPL
web/         Vite + React + TypeScript site; engine files listed in src/engine/manifest.json
tests/       pytest
design/      mockups
```

`data.py` never goes to the browser. Only the files listed in `web/src/engine/manifest.json` are copied into the site.

## Running locally

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt

cd web && npm ci && npm run dev:live    # site + /api/market at http://localhost:5173
```

`npm run dev` runs the site without the endpoint, so "Load live data" will fail.

Tests: `pytest` from the repo root. Live data on its own: `python scripts/data.py`.

`requirements.txt` is what the endpoint needs, and it's what Vercel installs. `requirements-dev.txt` adds pytest and plotly for local work.

## Conventions

- Rates, vols, dividend yields and credit spreads are annual decimals: `0.04`, never `4`. The UI shows percent and basis points and converts at the edge.
- Time is in years: 1 day = 1/365.
- Underlying keys are exact strings, and case matters: `"SPX"`, `"AAPL"`.

## Deploying

Vercel builds from `main`. Pushing any other branch gives a preview link without touching the live site. `vercel.json` builds the site from `web/` and sets up the Python function.

## Known limits

- **One flat vol per underlying, no smile.** Every strike is priced at the same vol.
- **One flat rate** for every maturity.
- **Trailing dividend yield.** The futures market implies slightly more carry, so the engine's SPX future runs about 0.1% below ES over three months.
- **Coarse credit ratings.** Coverage-based ratings can be thrown off by one bad year, and every company in a bucket gets the same spread.
- **Yahoo data is unofficial and rate-limited.**

David Smith
