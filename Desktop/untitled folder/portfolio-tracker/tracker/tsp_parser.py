import pandas as pd
from pathlib import Path
import json

TSP_IMPORTS_DIR = Path(__file__).parent.parent / "tsp_imports"
HOLDINGS_FILE = Path(__file__).parent.parent / "holdings.json"

FUND_MAP = {
    "G Fund": "TSP-G",
    "F Fund": "TSP-F",
    "C Fund": "TSP-C",
    "S Fund": "TSP-S",
    "I Fund": "TSP-I",
    "L 2025": "TSP-L2025",
    "L 2030": "TSP-L2030",
    "L 2035": "TSP-L2035",
    "L 2040": "TSP-L2040",
    "L 2045": "TSP-L2045",
    "L 2050": "TSP-L2050",
    "L 2055": "TSP-L2055",
    "L 2060": "TSP-L2060",
    "L 2065": "TSP-L2065",
    "L Income": "TSP-LINCOME",
}


def parse_tsp_csv(filepath: str) -> list:
    df = pd.read_csv(filepath, skiprows=_detect_header_row(filepath))
    df.columns = [c.strip() for c in df.columns]

    positions = []
    for _, row in df.iterrows():
        fund_name = str(row.get("Fund", "")).strip()
        ticker = FUND_MAP.get(fund_name, fund_name)

        shares_col = next((c for c in df.columns if "share" in c.lower()), None)
        value_col = next((c for c in df.columns if "value" in c.lower() or "balance" in c.lower()), None)
        price_col = next((c for c in df.columns if "price" in c.lower() or "unit" in c.lower()), None)

        shares = _parse_num(row.get(shares_col, 0)) if shares_col else 0
        value = _parse_num(row.get(value_col, 0)) if value_col else 0
        price = _parse_num(row.get(price_col, 0)) if price_col else 0

        if value and price and not shares:
            shares = value / price if price else 0

        if ticker and (shares or value):
            positions.append({
                "ticker": ticker,
                "shares": round(shares, 4),
                "cost_basis": 0,
                "value": round(value, 2),
            })

    return positions


def _detect_header_row(filepath: str) -> int:
    with open(filepath) as f:
        for i, line in enumerate(f):
            if "fund" in line.lower() or "balance" in line.lower():
                return i
    return 0


def _parse_num(val) -> float:
    try:
        return float(str(val).replace("$", "").replace(",", "").strip())
    except Exception:
        return 0.0


def import_latest_tsp():
    files = sorted(TSP_IMPORTS_DIR.glob("*.csv"), key=lambda f: f.stat().st_mtime, reverse=True)
    if not files:
        return None, "No CSV files found in tsp_imports/"

    latest = files[0]
    positions = parse_tsp_csv(str(latest))

    if not positions:
        return None, f"Could not parse any positions from {latest.name}"

    with open(HOLDINGS_FILE) as f:
        holdings = json.load(f)

    holdings["tsp"] = positions

    with open(HOLDINGS_FILE, "w") as f:
        json.dump(holdings, f, indent=2)

    return positions, f"Imported {len(positions)} TSP positions from {latest.name}"
