"""Certificate of Entitlement (COE) date math for Singapore vehicles.

A Singapore-registered vehicle's COE is valid for a fixed term (standard
10 years) from its date of first registration. When the COE lapses the
vehicle must be deregistered (scrapped/exported) unless the owner pays the
Prevailing Quota Premium (PQP) to renew it for a further 5 or 10 years. COE
expiry is therefore a first-order driver of resale value: a car nearing
COE expiry with no renewal is worth close to scrap/PARF-rebate value, not a
simple straight-line depreciation of its price.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

STANDARD_COE_TERM_YEARS = 10


@dataclass
class CoeStatus:
    expiry_date: date
    remaining_years: float
    expired: bool


def _add_years(d: date, years: float) -> date:
    total_days = years * 365.25
    return d + __import__("datetime").timedelta(days=total_days)


def coe_expiry_from_registration(
    registration_date: date, term_years: float = STANDARD_COE_TERM_YEARS
) -> date:
    """Registration date -> COE expiry date, assuming no renewal."""
    return _add_years(registration_date, term_years)


def coe_status(
    registration_date: date | None = None,
    coe_expiry_date: date | None = None,
    as_of: date | None = None,
) -> CoeStatus:
    """Compute remaining COE life, in years, as of a given date.

    Pass ``coe_expiry_date`` directly if known (e.g. the COE has been
    renewed), otherwise pass ``registration_date`` to assume a standard
    10-year term with no renewal.
    """
    if coe_expiry_date is None:
        if registration_date is None:
            raise ValueError("Provide either registration_date or coe_expiry_date")
        coe_expiry_date = coe_expiry_from_registration(registration_date)

    as_of = as_of or date.today()
    remaining_days = (coe_expiry_date - as_of).days
    remaining_years = max(0.0, remaining_days / 365.25)
    return CoeStatus(
        expiry_date=coe_expiry_date,
        remaining_years=round(remaining_years, 2),
        expired=remaining_days <= 0,
    )
