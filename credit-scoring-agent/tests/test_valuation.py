import pytest

from credit_agent.valuation import estimate_from_comparables, estimate_from_depreciation


def test_estimate_from_comparables_uses_median():
    estimate = estimate_from_comparables([88000, 91000, 89500])
    assert estimate.suggested_valuation == 89500
    assert estimate.low == 88000
    assert estimate.high == 91000
    assert estimate.sample_size == 3


def test_estimate_from_comparables_requires_input():
    with pytest.raises(ValueError):
        estimate_from_comparables([])


def test_estimate_from_depreciation_declines_with_age():
    fresh = estimate_from_depreciation(omv_or_price=30000, vehicle_age_years=0)
    older = estimate_from_depreciation(omv_or_price=30000, vehicle_age_years=8)
    assert older.suggested_valuation < fresh.suggested_valuation


def test_estimate_from_depreciation_penalizes_high_mileage():
    normal_mileage = estimate_from_depreciation(omv_or_price=30000, vehicle_age_years=3, annual_mileage_km=15000)
    high_mileage = estimate_from_depreciation(omv_or_price=30000, vehicle_age_years=3, annual_mileage_km=30000)
    assert high_mileage.suggested_valuation < normal_mileage.suggested_valuation
