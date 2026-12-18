# GET /api/market?keys=SPX,AAPL: live market inputs for the Book tab.
#
# A Vercel Python function. It parses the request, calls scripts/data.py and
# formats its answers as JSON. Every number is data.py's, as data.py returns it
# (decimals, not percent); nothing here fetches, computes or converts market data.
#
# Response:
#   {"asof": ISO time of the oldest spot, "rate": 0.0437, "rate_source": "13-week T-bill",
#    "underlyings": {"SPX": {"spot", "vol", "vol_source", "q", "q_source", "cs", "cs_source"}},
#    "errors": {"XYZ": "no price data for XYZ (Yahoo symbol XYZ)", "rate": "..."}}
# A key data.py can't price goes in "errors" and the other keys still return.
# Bad keys get a 400 with {"error": "..."}.

import json
import os
import re
import sys
import traceback
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))

import data  # noqa: E402  scripts/data.py

MAX_KEYS = 10
KEY = re.compile(r"[A-Z0-9.^=-]{1,12}")
CACHE = "public, s-maxage=60, stale-while-revalidate=300"
# Keys are fetched side by side: each credit spread waits several seconds on FRED
WORKERS = 5


def parse_keys(query: str) -> list[str]:
    """The request's keys, trimmed, uppercased and de-duplicated, or ValueError saying what's wrong."""
    raw = parse_qs(query, keep_blank_values=True).get("keys")
    if raw is None or not raw[0].strip():
        raise ValueError("no tickers given")
    if len(raw) > 1:
        raise ValueError("pass keys once, comma-separated")
    keys = [k.strip().upper() for k in raw[0].split(",")]
    for k in keys:
        if not k:
            raise ValueError("a ticker in the list is empty")
        if not KEY.fullmatch(k):
            raise ValueError(f"“{k}” isn’t a ticker (up to 12 letters, digits and . ^ = -)")
    keys = list(dict.fromkeys(keys))
    if len(keys) > MAX_KEYS:
        raise ValueError(f"at most {MAX_KEYS} tickers at a time")
    return keys


def load_rate():
    try:
        return data.get_rate(), None
    except data.DataError as e:
        return None, str(e)


def load_key(k: str):
    """(inputs, spot timestamp, None) for one key, or (None, None, data.py's message)."""
    try:
        spot, ts = data.get_spot(k)
        vol = data.get_vol(k)
        q = data.get_div_yield(k)
    except data.DataError as e:
        return None, None, str(e)

    if data.YAHOO.get(k, k).startswith("^"):
        cs, cs_source = None, "Index, no issuer"
    else:
        try:
            cs, bucket = data.get_credit_spread(k)
            cs_source = f"Rated {bucket} from coverage"
        except data.DataError:
            cs, cs_source = None, "No credit rating found"

    return {
        "spot": spot,
        "vol": vol,
        "vol_source": f"From {data.VOL_INDEX[k].removeprefix('^')}" if k in data.VOL_INDEX else "1-year realized",
        "q": q,
        "q_source": f"{data.DIV_PROXY[k]}, last 12 months" if k in data.DIV_PROXY else "Last 12 months",
        "cs": cs,
        "cs_source": cs_source,
    }, ts, None


def market(keys: list[str]) -> dict:
    with ThreadPoolExecutor(max_workers=min(len(keys), WORKERS) + 1) as pool:
        rate_job = pool.submit(load_rate)
        rows = list(pool.map(load_key, keys))
        rate, rate_err = rate_job.result()

    errors = {"rate": rate_err} if rate_err else {}
    underlyings, times = {}, []
    for k, (row, ts, err) in zip(keys, rows):
        if err is not None:
            errors[k] = err
        else:
            underlyings[k] = row
            times.append(ts)

    return {
        "asof": min(times).isoformat() if times else None,
        "rate": rate,
        "rate_source": "13-week T-bill",
        "underlyings": underlyings,
        "errors": errors,
    }


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        try:
            keys = parse_keys(urlsplit(self.path).query)
        except ValueError as e:
            return self.send_json(400, {"error": str(e)}, cache=False)
        try:
            body = market(keys)
        except Exception as e:  # anything data.py doesn't raise as a DataError: network, Yahoo, FRED
            traceback.print_exc()
            return self.send_json(502, {"error": str(e) or type(e).__name__}, cache=False)
        self.send_json(200, body)

    def send_json(self, status: int, body: dict, cache: bool = True):
        raw = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", CACHE if cache else "no-store")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)
