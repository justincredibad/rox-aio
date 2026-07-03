"""Data models for the credit scoring agent."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class RelationshipStatus(str, Enum):
    SINGLE = "Single"
    MARRIED = "Married"
    DIVORCED = "Divorced"
    WIDOWED = "Widowed"


class EmploymentSector(str, Enum):
    GOVERNMENT = "Government / Statutory Board"
    LISTED_MNC = "Public Listed Company / MNC"
    SME = "Private Limited (SME)"
    SELF_EMPLOYED = "Self-Employed / Business Owner"
    GIG = "Gig / Freelance"
    UNEMPLOYED = "Unemployed / No Income"


@dataclass
class CBESRecord:
    """Credit Bureau (Singapore) style record summary.

    In production this is populated by a real CBES/DP Credit Bureau API pull
    (with the applicant's consent) instead of manual entry.
    """

    on_time_payment_pct: float  # 0-100, punctuality across secured + unsecured facilities
    delinquencies_12m: int  # number of missed/late payments in the last 12 months
    existing_secured_monthly_repayment: float  # e.g. existing mortgage/car loan installments
    existing_unsecured_monthly_repayment: float  # e.g. credit cards, personal loans installments


@dataclass
class Applicant:
    age: int
    gender: str  # captured for KYC/MyInfo demographic record only; not used for scoring
    relationship_status: RelationshipStatus
    employment_sector: EmploymentSector
    annual_income: float
    has_acra_litigation: bool
    cbes: CBESRecord


@dataclass
class VehicleLoanApplication:
    purchase_price: float
    omv: float  # Open Market Value
    vehicle_valuation: float  # appraised/market valuation of the vehicle
    requested_loan_amount: float
    loan_tenure_years: int = 5
    annual_interest_rate_pct: float = 2.6  # flat rate, typical SG hire-purchase quote

    def monthly_installment(self) -> float:
        """Flat-rate hire-purchase amortization estimate."""
        total_interest = self.requested_loan_amount * (self.annual_interest_rate_pct / 100) * self.loan_tenure_years
        return (self.requested_loan_amount + total_interest) / (self.loan_tenure_years * 12)


@dataclass
class ScoreBreakdown:
    dsr_score: float
    cbes_punctuality_score: float
    ltv_score: float
    employment_score: float
    age_score: float
    acra_score: float
    relationship_score: float


@dataclass
class ScoreResult:
    total_score: float
    breakdown: ScoreBreakdown
    dsr: float
    dsr_cap: float
    dsr_pass: bool
    ltv: float
    ltv_cap: float
    ltv_pass: bool
    age_eligible: bool
    hard_fail: bool
    hard_fail_reasons: list[str] = field(default_factory=list)
    decision: str = ""
