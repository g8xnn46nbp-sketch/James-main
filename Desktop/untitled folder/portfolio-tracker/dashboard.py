import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import json
from pathlib import Path
from tracker.portfolio import load_holdings, get_all_positions, compute_metrics, save_holdings
from tracker.tsp_parser import import_latest_tsp

st.set_page_config(page_title="Portfolio Tracker", layout="wide", page_icon="📈")
st.title("📈 Portfolio Tracker")

holdings = load_holdings()

# ── Sidebar ────────────────────────────────────────────────────────────────────
with st.sidebar:
    st.header("Accounts")

    # Fidelity status
    plaid_token = Path(".env").read_text() if Path(".env").exists() else ""
    fidelity_linked = "PLAID_ACCESS_TOKEN=" in plaid_token and \
                      plaid_token.split("PLAID_ACCESS_TOKEN=")[-1].strip().split("\n")[0]

    if fidelity_linked:
        st.success("Fidelity linked")
        if st.button("Refresh Fidelity"):
            from tracker.plaid_client import fetch_fidelity_holdings
            positions, msg = fetch_fidelity_holdings()
            st.info(msg)
            st.rerun()
    else:
        st.warning("Fidelity not linked")
        if st.button("Link Fidelity Account"):
            st.session_state["show_plaid"] = True

    st.divider()

    # TSP import
    st.subheader("TSP Account")
    st.caption("Drop a CSV export from tsp.gov into the `tsp_imports/` folder, then click below.")
    if st.button("Import TSP CSV"):
        positions, msg = import_latest_tsp()
        if positions:
            st.success(msg)
            holdings = load_holdings()
            st.rerun()
        else:
            st.error(msg)

    st.divider()

    # Manual entry
    st.subheader("Add Manual Position")
    with st.form("add_position"):
        ticker = st.text_input("Ticker", placeholder="AAPL").upper()
        shares = st.number_input("Shares", min_value=0.0001, step=0.01)
        cost = st.number_input("Cost Basis / Share", min_value=0.0, step=0.01)
        submitted = st.form_submit_button("Add")
        if submitted and ticker:
            holdings["manual"].append({"ticker": ticker, "shares": shares, "cost_basis": cost})
            save_holdings(holdings)
            st.success(f"Added {shares} shares of {ticker}")
            st.rerun()

# ── Plaid Link UI ──────────────────────────────────────────────────────────────
if st.session_state.get("show_plaid"):
    st.info("""
**To link Fidelity:**
1. Add your Plaid `PLAID_CLIENT_ID` and `PLAID_SECRET` to the `.env` file
2. Run `python link_fidelity.py` in your terminal — it will open a Plaid Link window
3. Log in to Fidelity through Plaid's secure interface
4. Your access token will be saved automatically
5. Come back here and click **Refresh Fidelity**
""")

# ── Main Dashboard ─────────────────────────────────────────────────────────────
df = get_all_positions(holdings)

if df.empty:
    st.info("No positions yet. Add a stock in the sidebar or link your accounts.")
    st.stop()

total_value = df["value"].sum()
total_gain = df["gain_loss"].sum()

# Top metrics
col1, col2, col3, col4, col5 = st.columns(5)
col1.metric("Total Value", f"${total_value:,.2f}")
col2.metric("Total Gain/Loss", f"${total_gain:,.2f}", delta=f"{(total_gain / (total_value - total_gain) * 100):.1f}%" if total_value != total_gain else "0%")

metrics = compute_metrics(holdings)
if metrics:
    col3.metric("Sharpe Ratio", f"{metrics.get('sharpe_ratio', 0):.2f}")
    col4.metric("Beta", f"{metrics.get('beta', 0):.2f}" if metrics.get('beta') else "N/A")
    col5.metric("Daily VaR (95%)", f"${metrics.get('var_95_daily', 0):,.0f}")

st.divider()

# Charts
col_left, col_right = st.columns([1, 1])

with col_left:
    st.subheader("Allocation")
    fig = px.pie(df, values="value", names="ticker", hole=0.4)
    fig.update_traces(textposition="inside", textinfo="percent+label")
    fig.update_layout(margin=dict(t=0, b=0, l=0, r=0), height=320)
    st.plotly_chart(fig, use_container_width=True)

with col_right:
    st.subheader("By Account")
    source_df = df.groupby("source")["value"].sum().reset_index()
    fig2 = px.bar(source_df, x="source", y="value", color="source",
                  labels={"value": "Value ($)", "source": "Account"},
                  color_discrete_map={"manual": "#636efa", "fidelity": "#00cc96", "tsp": "#ef553b"})
    fig2.update_layout(showlegend=False, height=320, margin=dict(t=0, b=0))
    st.plotly_chart(fig2, use_container_width=True)

# Holdings table
st.subheader("Holdings")
display = df[["ticker", "source", "shares", "price", "value", "cost_basis", "gain_loss", "gain_loss_pct"]].copy()
display.columns = ["Ticker", "Account", "Shares", "Price", "Value", "Cost Basis", "Gain/Loss $", "Gain/Loss %"]

def color_gain(val):
    color = "color: #00cc96" if val > 0 else "color: #ef553b" if val < 0 else ""
    return color

styled = display.style \
    .format({
        "Price": "${:,.2f}",
        "Value": "${:,.2f}",
        "Cost Basis": "${:,.2f}",
        "Gain/Loss $": "${:,.2f}",
        "Gain/Loss %": "{:.1f}%",
        "Shares": "{:,.4f}",
    }) \
    .applymap(color_gain, subset=["Gain/Loss $", "Gain/Loss %"])

st.dataframe(styled, use_container_width=True, hide_index=True)

# Risk metrics detail
if metrics:
    st.divider()
    st.subheader("Risk Metrics")
    r1, r2, r3, r4 = st.columns(4)
    r1.metric("Annualized Return", f"{metrics.get('annualized_return', 0)*100:.1f}%")
    r2.metric("Annualized Volatility", f"{metrics.get('annualized_volatility', 0)*100:.1f}%")
    r3.metric("Sharpe Ratio", f"{metrics.get('sharpe_ratio', 0):.2f}")
    r4.metric("Beta vs SPY", f"{metrics.get('beta', 0):.2f}" if metrics.get('beta') else "N/A")
