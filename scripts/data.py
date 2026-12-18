# This is the data engine, which pulls yfinance data
# It powers the frontend, which gives the user the option to import live quotes for analysis

# David Smith

import math
from datetime import date
import numpy as np
import pandas as pd
import yfinance as yf

from market import Market
from derivatives import Future

YAHOO = {
    "SPX": "^SPX",
    "XSP": "^XSP",
    "NDX": "^NDX",
    "RUT": "^RUT",
    "DJI": "^DJI",
}

DIV_PROXY = {
    "SPX": "SPY",
    "XSP": "SPY",
    "NDX": "QQQ",
    "RUT": "IWM",
    "DJI": "DIA",
}

CHECKS = {
    "ES":  "ES=F",
    "NQ":  "NQ=F",
    "RTY": "RTY=F",
    "SR3": "SR3=F",
    "3M":  "^IRX",
    "10Y": "^TNX",
}

VOL_INDEX = {
    "SPX": "^VIX", 
    "XSP": "^VIX", 
    "NDX": "^VXN", 
    "RUT": "^RVX"
}

FRED_SPREAD = {
    "AAA": "BAMLC0A1CAAA",
    "AA":  "BAMLC0A2CAA",
    "A":   "BAMLC0A3CA",
    "BBB": "BAMLC0A4CBBB",
    "BB":  "BAMLH0A1HYBB",
    "B":   "BAMLH0A2HYB",
    "CCC": "BAMLH0A3HYC",
}

COVERAGE_BUCKETS = [
    (8.5,  "AAA"),
    (6.5,  "AA"),
    (3.0,  "A"),
    (2.5,  "BBB"),
    (2.0,  "BB"),
    (1.25, "B"),
]

class DataError(Exception):
    pass

def get_coverage(key: str) -> float:
    sym = YAHOO.get(key, key)
    t = yf.Ticker(sym)
    if t.info.get("sector") == "Financial Services":
        raise DataError(f"{key}: coverage means nothing for a bank or insurer, pass an override")

    stmt = t.income_stmt
    if stmt.empty or "EBIT" not in stmt.index:
        raise DataError(f"no income statement for {key} ({sym})")
    ebit = stmt.loc["EBIT"].dropna()
    if ebit.empty:
        raise DataError(f"no EBIT for {key} ({sym})")

    interest = stmt.loc["Interest Expense"].dropna() if "Interest Expense" in stmt.index else pd.Series(dtype=float)
    if interest.empty or float(interest.iloc[0]) == 0:
        return math.inf
    return float(ebit.iloc[0]) / abs(float(interest.iloc[0]))


def rating_bucket(coverage: float) -> str:
    for floor, bucket in COVERAGE_BUCKETS:
        if coverage > floor:
            return bucket
    return "CCC"


def fred_latest(series_id: str) -> float:
    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}"
    vals = pd.read_csv(url, na_values=".").iloc[:, 1].dropna()
    if vals.empty:
        raise DataError(f"no FRED data for {series_id}")
    return float(vals.iloc[-1]) / 100


def get_credit_spread(key: str) -> tuple[float, str]:
    bucket = rating_bucket(get_coverage(key))
    s = fred_latest(FRED_SPREAD[bucket])
    if not (0 < s <= 0.30):
        raise DataError(f"credit spread {s:.2%} for {key} looks wrong")
    return (s, bucket)

def get_spot(key: str) -> tuple[float, pd.Timestamp]:

    sym = YAHOO.get(key, key)
    t = yf.Ticker(sym)
    hist = t.history(period="1d", interval="1m")

    close = hist["Close"].dropna()
    if close.empty: raise DataError(f"no price data for {key} (Yahoo symbol {sym})")

    price = float(close.iloc[-1])
    asof = close.index[-1]
    if price <= 0: raise DataError(f"bad price {price} for {key} ({sym})")

    return price, asof

def get_rate() -> float:
    t = yf.Ticker("^IRX")
    hist = t.history(period="5d")

    close = hist["Close"].dropna()
    if close.empty:
        raise DataError("no rate data for ^IRX")

    quote = float(close.iloc[-1]) / 100

    P = 1 - quote * 91 / 360

    r = -math.log(P) / (91 / 365)

    if not (0 <= r <= 0.20):
        raise DataError(f"rate {r} out of range (quote {quote})")

    return float(r)

def get_div_yield(key: str) -> float:
    sym = DIV_PROXY.get(key, YAHOO.get(key, key))

    divs = yf.Ticker(sym).dividends
    if divs.empty:
        return 0.0

    cutoff = pd.Timestamp.now(tz=divs.index.tz) - pd.Timedelta(days=365)
    D = float(divs[divs.index >= cutoff].sum())

    S, _ = get_spot(sym)
    q = math.log(1 + D / S)
    if q > 0.20:
        raise DataError(f"dividend yield {q:.2%} for {key} ({sym}) looks wrong")

    return float(q)

def get_vol(key: str) -> float:
    if key in VOL_INDEX:
        level, _ = get_spot(VOL_INDEX[key])
        vol = level / 100
    else:
        sym = YAHOO.get(key, key)
        close = yf.Ticker(sym).history(period="1y")["Close"].dropna()
        if len(close) < 60:
            raise DataError(f"not enough price history for vol on {key} ({sym})")

        returns = np.log(close).diff().dropna()    # daily log returns
        vol = float(returns.std() * math.sqrt(252))

    if not (0 < vol <= 3.0):
        raise DataError(f"vol {vol:.2%} for {key} looks wrong")

    return float(vol)

def build_market(keys: list[str], credit_override: dict[str, float] | None = None) -> tuple[Market, pd.Timestamp]:
    if not keys:
        raise ValueError("build_market needs keys list to have at least one item")
    credit_override = credit_override or {}
    credit_spreads = {}
    r = get_rate()
    spots, div_yields, vols, times = {}, {}, {}, []
    for k in keys:
        price, ts = get_spot(k)
        spots[k] = price
        times.append(ts)
        div_yields[k] = get_div_yield(k)
        vols[k] = get_vol(k)

        if k in credit_override:
            credit_spreads[k] = credit_override[k]
        elif not YAHOO.get(k, k).startswith("^"):
            try:
                credit_spreads[k], _ = get_credit_spread(k)
            except DataError:
                pass

    m = Market(time=0.0, rate=r, spots=spots, vols=vols, div_yields=div_yields, credit_spreads=credit_spreads)
    return m, min(times)

if __name__ == "__main__":
    m, asof = build_market(["SPX", "AAPL"])
    print("as of", asof)
    print(m)

    for k in ["AAPL", "F"]:
        cov = get_coverage(k)
        s, b = get_credit_spread(k)
        print(f"{k}: coverage {cov:.1f}, bucket {b}, spread {s:.2%}")

    T = (date(2027, 3, 19) - date.today()).days / 365
    engine = float(Future("SPX", T).price(m))
    es, es_asof = get_spot("ESH27.CME")
    gap = abs(engine - es) / es
    print(f"ES Mar27  engine {engine:.2f}  market {es:.2f}  gap {gap:.3%}  ({es_asof})")

    es_bars = yf.Ticker("ESH27.CME").history(period="1d", interval="1m")["Close"].dropna()
    es = float(es_bars.asof(asof))                         # ES at the SPX timestamp
    gap = abs(engine - es) / es
    implied = math.log(es / m.spots["SPX"]) / T           # market's r - q
    print(f"gap {gap:.3%}   carry: market {implied:.3%}  ours {m.rate - m.div_yields['SPX']:.3%}")