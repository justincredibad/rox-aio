"""Credit worthiness scoring engine for hire-purchase (vehicle) loans.

Product assessment rules (as supplied by underwriting policy):
  - DSR (Debt Servicing Ratio) must be within 60%, or 80% if annual income
    exceeds SGD 72,000.
  - LTV (Loan-to-Value) must be within 70% of the lower of purchase price or
    vehicle valuation, if OMV < SGD 20,000. If OMV >= SGD 20,000, LTV must be
    within 60%.

These are hard regulatory/policy caps, not soft scoring inputs: breaching
either one forces the application out of the auto-approval band regardless
of how well the applicant scores elsewhere.

The 1-100 creditworthiness score is a weighted composite:
  - DSR headroom            30 pts
  - CBES payment punctuality 25 pts
  - LTV headroom             15 pts
  - Employment sector        10 pts
  - ACRA litigation          10 pts
  - Age                       5 pts
  - Relationship status       5 pts
                            -------
                             100 pts

Auto-approval requires score >= 80 AND both DSR and LTV within policy caps.

Note on fairness: relationship status is included at a deliberately small
(5 pt) weight because it was specified as a rating criterion. Marital status
can act as a proxy for protected characteristics; compliance/legal should
sign off before using it in a live underwriting model (see MAS fair lending
guidance). Gender is collected for KYC/demographic purposes only and is
never used as a scoring input.
"""

from __future__ import annotations

from .models import (
    Applicant,
    CBESRecord,
    EmploymentSector,
    RelationshipStatus,
    ScoreBreakdown,
    ScoreResult,
    VehicleLoanApplication,
)

AUTO_APPROVE_THRESHOLD = 80
REFER_THRESHOLD = 60
MIN_ELIGIBLE_AGE = 21
MAX_ELIGIBLE_AGE = 70
HIGH_INCOME_DSR_THRESHOLD = 72_000
OMV_LTV_THRESHOLD = 20_000

SECTOR_TIER_SCORE = {
    EmploymentSector.GOVERNMENT: 10,
    EmploymentSector.LISTED_MNC: 9,
    EmploymentSector.SME: 7,
    EmploymentSector.SELF_EMPLOYED: 5,
    EmploymentSector.GIG: 3,
    EmploymentSector.UNEMPLOYED: 0,
}

RELATIONSHIP_SCORE = {
    RelationshipStatus.MARRIED: 5,
    RelationshipStatus.WIDOWED: 4,
    RelationshipStatus.DIVORCED: 3,
    RelationshipStatus.SINGLE: 3,
}


def dsr_cap(annual_income: float) -> float:
    return 0.80 if annual_income > HIGH_INCOME_DSR_THRESHOLD else 0.60


def ltv_cap(omv: float) -> float:
    return 0.70 if omv < OMV_LTV_THRESHOLD else 0.60


def compute_dsr(applicant: Applicant, loan: VehicleLoanApplication) -> float:
    monthly_income = applicant.annual_income / 12
    if monthly_income <= 0:
        return float("inf")
    existing_debt = (
        applicant.cbes.existing_secured_monthly_repayment
        + applicant.cbes.existing_unsecured_monthly_repayment
    )
    new_installment = loan.monthly_installment()
    return (existing_debt + new_installment) / monthly_income


def compute_ltv(loan: VehicleLoanApplication) -> float:
    base_value = min(loan.purchase_price, loan.vehicle_valuation)
    if base_value <= 0:
        return float("inf")
    return loan.requested_loan_amount / base_value


def _headroom_score(utilization: float, max_points: float) -> float:
    """Full points below 50% utilization of the cap, linearly to 0 at the cap."""
    if utilization <= 0.5:
        return max_points
    if utilization >= 1.0:
        return 0.0
    return max_points * (1.0 - utilization) / 0.5


def _cbes_punctuality_score(cbes: CBESRecord, max_points: float = 25) -> float:
    base = (max(0.0, min(cbes.on_time_payment_pct, 100.0)) / 100.0) * max_points
    penalty = min(cbes.delinquencies_12m * 3, max_points)
    return max(0.0, base - penalty)


def _age_score(age: int, max_points: float = 5) -> float:
    if 30 <= age <= 55:
        return max_points
    if 25 <= age <= 62:
        return max_points * 0.8
    if MIN_ELIGIBLE_AGE <= age <= MAX_ELIGIBLE_AGE:
        return max_points * 0.4
    return 0.0


def score_application(applicant: Applicant, loan: VehicleLoanApplication) -> ScoreResult:
    dsr_cap_value = dsr_cap(applicant.annual_income)
    ltv_cap_value = ltv_cap(loan.omv)
    dsr = compute_dsr(applicant, loan)
    ltv = compute_ltv(loan)

    dsr_pass = dsr <= dsr_cap_value
    ltv_pass = ltv <= ltv_cap_value
    age_eligible = MIN_ELIGIBLE_AGE <= applicant.age <= MAX_ELIGIBLE_AGE

    dsr_utilization = dsr / dsr_cap_value if dsr_cap_value else float("inf")
    ltv_utilization = ltv / ltv_cap_value if ltv_cap_value else float("inf")

    breakdown = ScoreBreakdown(
        dsr_score=_headroom_score(dsr_utilization, 30),
        cbes_punctuality_score=_cbes_punctuality_score(applicant.cbes, 25),
        ltv_score=_headroom_score(ltv_utilization, 15),
        employment_score=SECTOR_TIER_SCORE[applicant.employment_sector],
        age_score=_age_score(applicant.age, 5),
        acra_score=0 if applicant.has_acra_litigation else 10,
        relationship_score=RELATIONSHIP_SCORE[applicant.relationship_status],
    )

    total_score = (
        breakdown.dsr_score
        + breakdown.cbes_punctuality_score
        + breakdown.ltv_score
        + breakdown.employment_score
        + breakdown.age_score
        + breakdown.acra_score
        + breakdown.relationship_score
    )

    hard_fail_reasons: list[str] = []
    if not dsr_pass:
        hard_fail_reasons.append(
            f"DSR {dsr:.1%} exceeds policy cap of {dsr_cap_value:.0%}"
        )
    if not ltv_pass:
        hard_fail_reasons.append(
            f"LTV {ltv:.1%} exceeds policy cap of {ltv_cap_value:.0%}"
        )
    if not age_eligible:
        hard_fail_reasons.append(
            f"Applicant age {applicant.age} is outside eligible range "
            f"({MIN_ELIGIBLE_AGE}-{MAX_ELIGIBLE_AGE})"
        )

    hard_fail = bool(hard_fail_reasons)
    final_score = min(total_score, 55) if hard_fail else total_score
    final_score = max(0.0, min(100.0, final_score))

    if not hard_fail and final_score >= AUTO_APPROVE_THRESHOLD:
        decision = "AUTO-APPROVED"
    elif final_score >= REFER_THRESHOLD:
        decision = "REFER FOR MANUAL REVIEW"
    else:
        decision = "DECLINE (recommended)"

    return ScoreResult(
        total_score=round(final_score, 1),
        breakdown=breakdown,
        dsr=dsr,
        dsr_cap=dsr_cap_value,
        dsr_pass=dsr_pass,
        ltv=ltv,
        ltv_cap=ltv_cap_value,
        ltv_pass=ltv_pass,
        age_eligible=age_eligible,
        hard_fail=hard_fail,
        hard_fail_reasons=hard_fail_reasons,
        decision=decision,
    )
