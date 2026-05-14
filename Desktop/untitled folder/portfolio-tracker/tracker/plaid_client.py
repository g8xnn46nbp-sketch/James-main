import os
import json
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent.parent / ".env")

HOLDINGS_FILE = Path(__file__).parent.parent / "holdings.json"


def get_plaid_client():
    try:
        import plaid
        from plaid.api import plaid_api
        from plaid.model.products import Products
        from plaid.model.country_code import CountryCode

        env = os.getenv("PLAID_ENV", "sandbox")
        host = {
            "sandbox": plaid.Environment.Sandbox,
            "production": plaid.Environment.Production,
        }.get(env, plaid.Environment.Sandbox)

        config = plaid.Configuration(
            host=host,
            api_key={
                "clientId": os.getenv("PLAID_CLIENT_ID"),
                "secret": os.getenv("PLAID_SECRET"),
            },
        )
        api_client = plaid.ApiClient(config)
        return plaid_api.PlaidApi(api_client)
    except ImportError:
        raise RuntimeError("plaid-python not installed. Run: pip install plaid-python")


def create_link_token() -> str:
    client = get_plaid_client()
    from plaid.model.link_token_create_request import LinkTokenCreateRequest
    from plaid.model.link_token_create_request_user import LinkTokenCreateRequestUser
    from plaid.model.products import Products
    from plaid.model.country_code import CountryCode

    request = LinkTokenCreateRequest(
        products=[Products("investments")],
        client_name="Portfolio Tracker",
        country_codes=[CountryCode("US")],
        language="en",
        user=LinkTokenCreateRequestUser(client_user_id="james"),
    )
    response = client.link_token_create(request)
    return response["link_token"]


def exchange_public_token(public_token: str) -> str:
    client = get_plaid_client()
    from plaid.model.item_public_token_exchange_request import ItemPublicTokenExchangeRequest

    request = ItemPublicTokenExchangeRequest(public_token=public_token)
    response = client.item_public_token_exchange(request)
    access_token = response["access_token"]

    env_path = Path(__file__).parent.parent / ".env"
    lines = env_path.read_text().splitlines()
    new_lines = []
    for line in lines:
        if line.startswith("PLAID_ACCESS_TOKEN="):
            new_lines.append(f"PLAID_ACCESS_TOKEN={access_token}")
        else:
            new_lines.append(line)
    env_path.write_text("\n".join(new_lines))

    return access_token


def fetch_fidelity_holdings() -> tuple:
    access_token = os.getenv("PLAID_ACCESS_TOKEN")
    if not access_token:
        return [], "No PLAID_ACCESS_TOKEN set. Complete Fidelity link first."

    client = get_plaid_client()
    from plaid.model.investments_holdings_get_request import InvestmentsHoldingsGetRequest

    request = InvestmentsHoldingsGetRequest(access_token=access_token)
    response = client.investments_holdings_get(request)

    securities = {s["security_id"]: s for s in response["securities"]}
    positions = []

    for holding in response["holdings"]:
        sec = securities.get(holding["security_id"], {})
        ticker = sec.get("ticker_symbol") or sec.get("name", "UNKNOWN")
        positions.append({
            "ticker": ticker.upper(),
            "shares": float(holding.get("quantity", 0)),
            "cost_basis": float(holding.get("cost_basis", 0) or 0) / max(float(holding.get("quantity", 1)), 1),
            "value": float(holding.get("institution_value", 0)),
        })

    with open(HOLDINGS_FILE) as f:
        holdings = json.load(f)

    holdings["fidelity"] = positions

    with open(HOLDINGS_FILE, "w") as f:
        json.dump(holdings, f, indent=2)

    return positions, f"Imported {len(positions)} Fidelity holdings"
