from credit_agent.models import (
    Applicant,
    CBESRecord,
    EmploymentSector,
    RelationshipStatus,
    VehicleLoanApplication,
)
from credit_agent.scoring import (
    compute_dsr,
    compute_ltv,
    dsr_cap,
    ltv_cap,
    score_application,
)


def make_applicant(**overrides):
    defaults = dict(
        age=35,
        gender="Female",
        relationship_status=RelationshipStatus.MARRIED,
        employment_sector=EmploymentSector.LISTED_MNC,
        annual_income=60000.0,
        has_acra_litigation=False,
        cbes=CBESRecord(
            on_time_payment_pct=95,
            delinquencies_12m=0,
            existing_secured_monthly_repayment=0.0,
            existing_unsecured_monthly_repayment=100.0,
        ),
    )
    defaults.update(overrides)
    return Applicant(**defaults)


def make_loan(**overrides):
    defaults = dict(
        purchase_price=90000.0,
        omv=25000.0,
        vehicle_valuation=90000.0,
        requested_loan_amount=50000.0,
        loan_tenure_years=5,
        annual_interest_rate_pct=2.6,
    )
    defaults.update(overrides)
    return VehicleLoanApplication(**defaults)


def test_dsr_cap_standard_vs_high_income():
    assert dsr_cap(50000) == 0.60
    assert dsr_cap(72000) == 0.60  # exactly at threshold does not qualify
    assert dsr_cap(72001) == 0.80


def test_ltv_cap_by_omv_threshold():
    assert ltv_cap(19999) == 0.70
    assert ltv_cap(20000) == 0.60  # exactly at threshold uses the stricter cap
    assert ltv_cap(50000) == 0.60


def test_ltv_uses_lower_of_price_or_valuation():
    loan = make_loan(purchase_price=90000, vehicle_valuation=80000, requested_loan_amount=56000)
    assert compute_ltv(loan) == 56000 / 80000


def test_high_score_applicant_is_auto_approved():
    applicant = make_applicant(annual_income=100000)
    loan = make_loan(requested_loan_amount=30000)
    result = score_application(applicant, loan)
    assert result.dsr_pass
    assert result.ltv_pass
    assert result.total_score >= 80
    assert result.decision == "AUTO-APPROVED"


def test_dsr_breach_forces_manual_review_even_with_high_score():
    applicant = make_applicant(annual_income=40000)
    loan = make_loan(requested_loan_amount=85000, loan_tenure_years=1)  # huge installment
    result = score_application(applicant, loan)
    assert not result.dsr_pass
    assert result.hard_fail
    assert result.total_score <= 55
    assert result.decision != "AUTO-APPROVED"


def test_ltv_breach_on_high_omv_uses_60pct_cap():
    loan = make_loan(omv=25000, purchase_price=100000, vehicle_valuation=100000, requested_loan_amount=65000)
    applicant = make_applicant(annual_income=100000)
    result = score_application(applicant, loan)
    assert compute_ltv(loan) == 0.65
    assert not result.ltv_pass  # 65% > 60% cap since OMV >= 20000
    assert result.hard_fail


def test_acra_litigation_reduces_score():
    applicant_clean = make_applicant(has_acra_litigation=False)
    applicant_litigated = make_applicant(has_acra_litigation=True)
    loan = make_loan()
    clean_result = score_application(applicant_clean, loan)
    litigated_result = score_application(applicant_litigated, loan)
    assert litigated_result.total_score < clean_result.total_score


def test_delinquencies_reduce_punctuality_score():
    applicant = make_applicant(
        cbes=CBESRecord(
            on_time_payment_pct=95,
            delinquencies_12m=5,
            existing_secured_monthly_repayment=0.0,
            existing_unsecured_monthly_repayment=100.0,
        )
    )
    result = score_application(applicant, make_loan())
    assert result.breakdown.cbes_punctuality_score < 25


def test_age_outside_eligible_range_is_hard_fail():
    applicant = make_applicant(age=17)
    result = score_application(applicant, make_loan())
    assert not result.age_eligible
    assert result.hard_fail
    assert result.total_score <= 55


def test_compute_dsr_includes_existing_and_new_debt():
    applicant = make_applicant(annual_income=60000)
    loan = make_loan(requested_loan_amount=50000)
    dsr = compute_dsr(applicant, loan)
    monthly_income = 60000 / 12
    expected = (100.0 + loan.monthly_installment()) / monthly_income
    assert abs(dsr - expected) < 1e-9
