"""Validated, probabilistic price forecasting for the Nexus terminal.

The package is deliberately independent of Streamlit so it can be tested and
run from the command line (see ``scripts/backtest.py``).

Pipeline
--------
1. ``data``      - download daily history for the target asset and its drivers.
2. ``features``  - build strictly causal features (only data up to day t).
3. ``engine``    - walk-forward backtest with purged training windows, a
                   gradient-boosting model vs. random-walk baselines,
                   conformal prediction intervals, and a significance test.
                   The live forecast is only attributed to the model when the
                   backtest shows a statistically significant edge.
"""

from .assets import ASSETS, EQUITY_DRIVERS, INDIA_ASSETS, AssetSpec, equity_spec, is_indian_symbol
from .data import DataUnavailable, fetch_history, load_asset, load_panel
from .engine import ForecastResult, run_forecast

__all__ = [
    "ASSETS",
    "EQUITY_DRIVERS",
    "INDIA_ASSETS",
    "is_indian_symbol",
    "load_asset",
    "AssetSpec",
    "equity_spec",
    "DataUnavailable",
    "fetch_history",
    "load_panel",
    "ForecastResult",
    "run_forecast",
]
