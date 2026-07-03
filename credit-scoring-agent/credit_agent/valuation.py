"""Vehicle collateral valuation estimator.

This module intentionally does NOT scrape sgcarmart.com or Carro directly:
neither site publishes a public API and automated scraping may violate their
terms of service. Instead it offers two estimation strategies an approver
can use today, plus a documented extension point for a licensed data feed.

1. ``estimate_from_comparables`` - the approver pastes in a handful of asking
   prices for comparable listings found manually on sgcarmart/Carro, and the
   estimator returns the median/mean/min/max as a market valuation range.
2. ``estimate_from_depreciation`` - a straight-line COE depreciation heuristic
   over the vehicle's 10-year COE life, used when no comparables are at hand.

For a production system, replace ``ComparablesProvider`` with a client for a
licensed valuation data provider (e.g. a commercial sgcarmart/Carro data
partnership or a paid API), rather than scraping.
"""

from __future__ import annotations

from dataclasses import dataclass
from statistics import mean, median


@dataclass
class ValuationEstimate:
    suggested_valuation: float
    low: float
    high: float
    method: str
    sample_size: int = 0


def estimate_from_comparables(comparable_prices: list[float]) -> ValuationEstimate:
    """Estimate valuation from manually-collected comparable listing prices."""
    if not comparable_prices:
        raise ValueError("At least one comparable price is required")
    prices = sorted(comparable_prices)
    return ValuationEstimate(
        suggested_valuation=round(median(prices), 2),
        low=round(min(prices), 2),
        high=round(max(prices), 2),
        method=f"comparables (median of {len(prices)}, mean {mean(prices):,.0f})",
        sample_size=len(prices),
    )


def estimate_from_coe_remaining(
    omv_or_price: float,
    remaining_coe_years: float,
    coe_cycle_years: float = 10,
    annual_mileage_km: float = 15_000,
) -> ValuationEstimate:
    """Straight-line depreciation against the vehicle's *actual* remaining
    COE life (see ``credit_agent.coe``), rather than a guessed age. A car
    with a lapsed/near-expiry COE and no renewal is worth close to scrap
    value regardless of how "new" it otherwise looks.
    """
    remaining_life_ratio = max(0.0, min(1.0, remaining_coe_years / coe_cycle_years))
    base_value = omv_or_price * remaining_life_ratio

    mileage_excess = max(0.0, annual_mileage_km - 15_000)
    mileage_penalty_pct = min(0.20, (mileage_excess / 15_000) * 0.10)
    adjusted_value = base_value * (1 - mileage_penalty_pct)

    return ValuationEstimate(
        suggested_valuation=round(adjusted_value, 2),
        low=round(adjusted_value * 0.9, 2),
        high=round(adjusted_value * 1.1, 2),
        method="straight-line depreciation against remaining COE life",
        sample_size=0,
    )


def estimate_from_depreciation(
    omv_or_price: float,
    vehicle_age_years: float,
    annual_mileage_km: float = 15_000,
    coe_life_years: float = 10,
) -> ValuationEstimate:
    """Straight-line COE depreciation heuristic fallback, keyed off vehicle
    age. Prefer ``estimate_from_coe_remaining`` when the actual COE expiry
    date is known, since renewed COEs break the age-based assumption.
    """
    remaining_coe_years = max(0.0, coe_life_years - vehicle_age_years)
    estimate = estimate_from_coe_remaining(
        omv_or_price, remaining_coe_years, coe_life_years, annual_mileage_km
    )
    estimate.method = "straight-line COE depreciation heuristic (age-based)"
    return estimate
