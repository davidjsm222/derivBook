Booting up .venv

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt

requirements.txt is what the live-data endpoint (api/market.py) needs, and what
Vercel installs for it. requirements-dev.txt adds the tools for working locally
(pytest, plotly).

Running the site locally, with live data

cd web && npm run dev:live

That runs the site (Vite, http://localhost:5173) and the /api/market endpoint
together, so "Load live data" on the Book tab works. The endpoint runs on
.venv's Python (or python3 if there's no .venv), so install requirements.txt
first. Plain `npm run dev` runs the site alone; "Load live data" then reports
that the live data server answered 502.
