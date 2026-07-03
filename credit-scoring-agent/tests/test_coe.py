from datetime import date

import pytest

from credit_agent.coe import coe_expiry_from_registration, coe_status


def test_coe_expiry_is_ten_years_after_registration():
    expiry = coe_expiry_from_registration(date(2019, 3, 15))
    assert expiry.year == 2029
    assert expiry.month == 3


def test_coe_status_from_registration_date_not_expired():
    status = coe_status(registration_date=date(2020, 1, 1), as_of=date(2026, 7, 3))
    assert not status.expired
    assert 3.0 < status.remaining_years < 4.0


def test_coe_status_from_registration_date_expired():
    status = coe_status(registration_date=date(2010, 1, 1), as_of=date(2026, 7, 3))
    assert status.expired
    assert status.remaining_years == 0.0


def test_coe_status_prefers_explicit_expiry_over_registration():
    status = coe_status(
        registration_date=date(2010, 1, 1),
        coe_expiry_date=date(2030, 1, 1),
        as_of=date(2026, 7, 3),
    )
    assert not status.expired
    assert status.expiry_date == date(2030, 1, 1)


def test_coe_status_requires_some_input():
    with pytest.raises(ValueError):
        coe_status()
