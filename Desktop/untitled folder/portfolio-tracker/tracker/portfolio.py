import json
import numpy as np
import pandas as pd
import yfinance as yf
from pathlib import Path
from typing import Optional
from datetime import datetime, timedelta

HOLDINGS_FILE = Path(__file__).parent.parent / "holdings.json"


def load_holdings() -> dict:
    if not HOLDINGS_FILE.exists():
        return {"manual": [], "fidelity": [], "tsp": []}
    with open(HOLDINGS_FILE) as f:
        return json.load(f)


def save_holdings(data: dict):
    with open(HOLDINGS_FILE, "w") as f:
        json.dump(data, f, indent=2)


def get_all_positions(holdings: dict) -> pd.DataFrame:
    rows = []
    for source in ("manual", "fidelity", "tsp"):
        for pos in holdings.get(source, []):
            rows.append({
                "ticker": pos["ticker"].upper(),
                "shares": float(pos["shares"]),
                "cost_basis": float(pos.get("cost_basis", 0)),
                "source": source,
            })

    if not rows:
        return pd.DataFrame()

    df = pd.DataFrame(rows)

    tickers = df["ticker"].unique().tolist()
    prices = _fetch_prices(tickers)

    df["price"] = df["ticker"].map(prices)
    df["value"] = df["shares"] * df["price"]
    df["gain_loss"] = (df["price"] - df["cost_basis"]) * df["shares"]
    df["gain_loss_pct"] = ((df["price"] - df["cost_basis"]) / df["cost_basis"].replace(0, np.nan)) * 100

    return df


def _fetch_prices(tickers: list) -> dict:
    tsp_map = {
        "TSP-G": None, "TSP-F": "AGG", "TSP-C": "SPY",
        "TSP-S": "SPSM", "TSP-I": "EFA", "TSP-L2025": None,
        "TSP-L2030": None, "TSP-L2035": None, "TSP-L2040": None,
        "TSP-L2045": None, "TSP-L2050": None, "TSP-L2055": None,
        "TSP-L2060": None, "TSP-L2065": None,
    }

    prices = {}
    yf_tickers = []
    for t in tickers:
        if t in tsp_map:
            prices[t] = _get_tsp_price(t)
        else:
            yf_tickers.append(t)

    if yf_tickers:
        data = yf.download(yf_tickers, period="2d", auto_adjust=True, progress=False)
        close = data["Close"] if isinstance(data.columns, pd.MultiIndex) else data[["Close"]]
        latest = close.iloc[-1]
        for t in yf_tickers:
            try:
                prices[t] = float(latest[t]) if t in latest else None
            except Exception:
                prices[t] = None

    return prices


def _get_tsp_price(fund: str) -> Optional[float]:
    proxies = {
        "TSP-G": 100.0,
        "TSP-C": None,
        "TSP-S": None,
        "TSP-I": None,
        "TSP-F": None,
    }
    return proxies.get(fund)


def compute_metrics(holdings: dict, lookback_days: int = 252) -> dict:
    rows = []
    for source in ("manual", "fidelity", "tsp"):
        for pos in holdings.get(source, []):
            rows.append({"ticker": pos["ticker"].upper(), "shares": float(pos["shares"])})

    if not rows:
        return {}

    df = pd.DataFrame(rows)
    tickers = [t for t in df["ticker"].unique() if not t.startswith("TSP")]

    if not tickers:
        return {}

    end = datetime.today()
    start = end - timedelta(days=lookback_days + 10)
    raw = yf.download(tickers, start=start, end=end, auto_adjust=True, progress=False)
    if raw.empty:
        return {}

    hist = raw["Close"]
    if isinstance(hist, pd.Series):
        hist = hist.to_frame(name=tickers[0])

    # keep only tickers that actually downloaded
    valid_tickers = [t for t in tickers if t in hist.columns and hist[t].notna().any()]
    if not valid_tickers:
        return {}
    hist = hist[valid_tickers]

    returns = hist.pct_change().dropna()
    if returns.empty:
        return {}

    latest_prices = hist.iloc[-1]
    weights = {}
    total_val = 0
    for _, row in df[df["ticker"].isin(valid_tickers)].iterrows():
        val = row["shares"] * float(latest_prices.get(row["ticker"], 0) or 0)
        weights[row["ticker"]] = val
        total_val += val

    if total_val == 0:
        return {}

    w = np.array([weights.get(t, 0) / total_val for t in valid_tickers])
    port_returns = returns[valid_tickers].fillna(0).values @ w

    if len(port_returns) == 0:
        return {}

    sharpe = _sharpe(port_returns)
    beta = _beta(port_returns, valid_tickers, start, end)
    var_95 = float(np.percentile(port_returns, 5) * total_val)

    return {
        "total_value": total_val,
        "sharpe_ratio": sharpe,
        "beta": beta,
        "var_95_daily": var_95,
        "annualized_return": float(np.mean(port_returns) * 252),
        "annualized_volatility": float(np.std(port_returns) * np.sqrt(252)),
    }


def _sharpe(returns: np.ndarray, risk_free: float = 0.05) -> float:
    daily_rf = risk_free / 252
    excess = returns - daily_rf
    if np.std(excess) == 0:
        return 0.0
    return float(np.mean(excess) / np.std(excess) * np.sqrt(252))


def _beta(port_returns: np.ndarray, tickers: list, start, end) -> float:
    try:
        spy = yf.download("SPY", start=start, end=end, auto_adjust=True, progress=False)["Close"]
        spy_ret = spy.pct_change().dropna().values
        n = min(len(port_returns), len(spy_ret))
        cov = np.cov(port_returns[-n:], spy_ret[-n:])
        return float(cov[0, 1] / cov[1, 1])
    except Exception:
        return None
