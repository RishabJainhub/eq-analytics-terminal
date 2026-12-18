"""Asset definitions: which Yahoo symbol to forecast and which drivers to use."""

from dataclasses import dataclass, field
from typing import Dict

TROY_OZ_GRAMS = 31.1034768


@dataclass(frozen=True)
class Driver:
    symbol: str
    label: str
    # "price": log changes; "yield": differences (percentage points);
    # "vol": log changes plus the log level (volatility indices).
    kind: str = "price"
    # Market whose daily close the series reflects. Used to lag drivers that close
    # *after* the target's market (e.g. the S&P 500 for an Indian stock).
    session: str = "us"


DRIVERS: Dict[str, Driver] = {
    "dxy": Driver("DX-Y.NYB", "US Dollar Index"),
    "us10y": Driver("^TNX", "US 10Y Treasury Yield", kind="yield"),
    "vix": Driver("^VIX", "VIX (US equity volatility)", kind="vol"),
    "spx": Driver("^GSPC", "S&P 500"),
    "gold": Driver("GC=F", "Gold futures"),
    "silver": Driver("SI=F", "Silver futures"),
    "nifty": Driver("^NSEI", "NIFTY 50", session="india"),
    "indiavix": Driver("^INDIAVIX", "India VIX", kind="vol", session="india"),
    # Yahoo's daily USD/INR bar closes after the Indian equity session.
    "usdinr": Driver("INR=X", "USD / INR"),
}


@dataclass(frozen=True)
class AssetSpec:
    key: str
    symbol: str
    name: str
    unit: str
    drivers: tuple = field(default_factory=tuple)
    # Driver key whose price ratio to the target is used as a mean-reversion feature.
    ratio_peer: str = ""
    currency: str = "USD"
    # Session the target closes in; drivers from later-closing sessions are lagged a day.
    session: str = "us"
    # Optional conversion: target = price(symbol) * price(fx_symbol) * unit_factor.
    fx_symbol: str = ""
    unit_factor: float = 1.0


ASSETS: Dict[str, AssetSpec] = {
    "gold": AssetSpec(
        key="gold", symbol="GC=F", name="Gold", unit="USD / troy oz",
        drivers=("dxy", "us10y", "vix", "spx", "silver"), ratio_peer="silver",
    ),
    "silver": AssetSpec(
        key="silver", symbol="SI=F", name="Silver", unit="USD / troy oz",
        drivers=("dxy", "us10y", "vix", "spx", "gold"), ratio_peer="gold",
    ),
}

# Indian market assets. Gold and silver are COMEX prices converted at USD/INR
# (international parity: excludes Indian import duty and 3% GST).
INDIA_ASSETS: Dict[str, AssetSpec] = {
    "nifty": AssetSpec(
        key="nifty", symbol="^NSEI", name="NIFTY 50", unit="index points", currency="INR",
        session="india", drivers=("indiavix", "usdinr", "spx", "vix", "us10y"),
    ),
    "sensex": AssetSpec(
        key="sensex", symbol="^BSESN", name="SENSEX", unit="index points", currency="INR",
        session="india", drivers=("nifty", "indiavix", "usdinr", "spx", "vix", "us10y"),
    ),
    "banknifty": AssetSpec(
        key="banknifty", symbol="^NSEBANK", name="NIFTY Bank", unit="index points", currency="INR",
        session="india", drivers=("nifty", "indiavix", "usdinr", "spx", "vix", "us10y"),
    ),
    "usdinr": AssetSpec(
        key="usdinr", symbol="INR=X", name="USD / INR", unit="INR per USD", currency="INR",
        drivers=("dxy", "us10y", "vix", "spx", "nifty"),
    ),
    "gold_inr": AssetSpec(
        key="gold_inr", symbol="GC=F", name="Gold (INR)", unit="INR / 10 g", currency="INR",
        drivers=("dxy", "us10y", "vix", "spx", "silver", "usdinr"), ratio_peer="silver",
        fx_symbol="INR=X", unit_factor=10 / TROY_OZ_GRAMS,
    ),
    "silver_inr": AssetSpec(
        key="silver_inr", symbol="SI=F", name="Silver (INR)", unit="INR / kg", currency="INR",
        drivers=("dxy", "us10y", "vix", "spx", "gold", "usdinr"), ratio_peer="gold",
        fx_symbol="INR=X", unit_factor=1000 / TROY_OZ_GRAMS,
    ),
}

EQUITY_DRIVERS = ("spx", "vix", "us10y")
INDIA_EQUITY_DRIVERS = ("nifty", "indiavix", "usdinr", "spx", "vix")


def is_indian_symbol(ticker: str) -> bool:
    t = ticker.upper()
    return t.endswith((".NS", ".BO")) or t in {"^NSEI", "^BSESN", "^NSEBANK", "^INDIAVIX"}


def equity_spec(ticker: str, name: str = "", currency: str = "") -> AssetSpec:
    """Spec for any Yahoo ticker; Indian listings get Indian drivers and INR."""
    if is_indian_symbol(ticker):
        return AssetSpec(
            key=ticker.lower(), symbol=ticker.upper(), name=name or ticker.upper(),
            unit="INR", currency="INR", session="india", drivers=INDIA_EQUITY_DRIVERS,
        )
    cur = (currency or "USD").upper()
    return AssetSpec(
        key=ticker.lower(), symbol=ticker.upper(), name=name or ticker.upper(),
        unit=cur, currency=cur, drivers=EQUITY_DRIVERS,
    )
