"""
Runs daily via macOS LaunchAgent.
Refreshes Fidelity holdings, imports latest TSP CSV, and logs a summary.
"""
import json
import logging
from datetime import datetime
from pathlib import Path

LOG_FILE = Path(__file__).parent / "logs" / "refresh.log"
LOG_FILE.parent.mkdir(exist_ok=True)

logging.basicConfig(
    filename=LOG_FILE,
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)
log = logging.getLogger(__name__)


def run():
    log.info("=== Daily refresh started ===")

    # Fidelity
    try:
        from tracker.plaid_client import fetch_fidelity_holdings
        positions, msg = fetch_fidelity_holdings()
        log.info(f"Fidelity: {msg}")
    except Exception as e:
        log.warning(f"Fidelity skipped: {e}")

    # TSP
    try:
        from tracker.tsp_parser import import_latest_tsp
        positions, msg = import_latest_tsp()
        log.info(f"TSP: {msg}")
    except Exception as e:
        log.warning(f"TSP skipped: {e}")

    # Summary
    try:
        from tracker.portfolio import load_holdings, get_all_positions, compute_metrics
        holdings = load_holdings()
        df = get_all_positions(holdings)
        if not df.empty:
            total = df["value"].sum()
            metrics = compute_metrics(holdings)
            log.info(f"Total portfolio value: ${total:,.2f}")
            if metrics:
                log.info(f"Sharpe: {metrics.get('sharpe_ratio', 0):.2f} | Beta: {metrics.get('beta', 0):.2f}")
    except Exception as e:
        log.error(f"Summary failed: {e}")

    log.info("=== Daily refresh complete ===\n")


if __name__ == "__main__":
    run()
