"""Asset definitions: which Yahoo symbol to forecast and which drivers to use."""

from dataclasses import dataclass, field
from typing import Dict


@dataclass(frozen=True)
class Driver:
    symbol: str
    label: str
    # "yield" series are differenced (percentage points); "price" series use log changes.
    kind: str = "price"


DRIVERS: Dict[str, Driver] = {
    "dxy": Driver("DX-Y.NYB", "US Dollar Index"),
    "us10y": Driver("^TNX", "US 10Y Treasury Yield", kind="yield"),
    "vix": Driver("^VIX", "VIX (equity volatility)"),
    "spx": Driver("^GSPC", "S&P 500"),
    "gold": Driver("GC=F", "Gold futures"),
    "silver": Driver("SI=F", "Silver futures"),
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

EQUITY_DRIVERS = ("spx", "vix", "us10y")


def equity_spec(ticker: str, name: str = "") -> AssetSpec:
    return AssetSpec(
        key=ticker.lower(), symbol=ticker.upper(), name=name or ticker.upper(),
        unit="USD", drivers=EQUITY_DRIVERS,
    )
