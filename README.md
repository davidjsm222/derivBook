# derivBook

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

Tests: