"""Streamlit GUI for the hire-purchase credit scoring agent."""

from __future__ import annotations

import datetime as dt

import streamlit as st

from credit_agent.coe import coe_status
from credit_agent.models import (
    Applicant,
    CBESRecord,
    EmploymentSector,
    RelationshipStatus,
    VehicleLoanApplication,
)
from credit_agent.myinfo import MockMyInfoClient
from credit_agent.scoring import AUTO_APPROVE_THRESHOLD, REFER_THRESHOLD, score_application
from credit_agent.valuation import (
    estimate_from_comparables,
    estimate_from_coe_remaining,
    estimate_from_depreciation,
)

st.set_page_config(page_title="Credit Scoring Agent", page_icon="🚗", layout="wide")

st.title("🚗 Hire-Purchase Credit Scoring Agent")
st.caption(
    "Assesses creditworthiness (1-100) for vehicle hire-purchase loan applications "
    "against DSR/LTV underwriting rules. Scores >= 80 with no policy breach are "
    "recommended for auto-approval."
)

with st.sidebar:
    st.header("Applicant & KYC")

    st.subheader("MyInfo / CPF KYC (mock)")
    nric = st.text_input("NRIC/FIN", value="S1234567D")
    consent = st.checkbox("Applicant has given MyInfo/CPF consent", value=True)

    st.subheader("Personal details")
    age = st.number_input("Age", min_value=16, max_value=100, value=35)
    gender = st.selectbox("Gender", ["Female", "Male", "Prefer not to say"])
    full_name = st.text_input("Full name", value="Tan Wei Ming")
    relationship_status = st.selectbox(
        "Relationship status", [s.value for s in RelationshipStatus]
    )

    st.subheader("Employment")
    employment_sector = st.selectbox(
        "Employment sector", [s.value for s in EmploymentSector]
    )
    employer_name = st.text_input("Employer name", value="Acme Pte Ltd")
    annual_income = st.number_input(
        "Annual income (SGD)", min_value=0.0, value=60000.0, step=1000.0
    )

    st.subheader("ACRA")
    has_acra_litigation = st.checkbox("Existing ACRA litigation record")

    st.subheader("CBES credit bureau record")
    on_time_pct = st.slider("On-time payment history (%)", 0, 100, 90)
    delinquencies = st.number_input(
        "Delinquencies (missed/late payments) in last 12 months",
        min_value=0, value=0
    )
    existing_secured = st.number_input(
        "Existing secured loan monthly repayment (SGD)", min_value=0.0, value=0.0
    )
    existing_unsecured = st.number_input(
        "Existing unsecured loan monthly repayment (SGD)", min_value=0.0, value=200.0
    )

if consent and st.sidebar.button("Run MyInfo/CPF KYC check"):
    myinfo = MockMyInfoClient().verify_kyc(
        nric_or_fin=nric,
        declared_full_name=full_name,
        declared_age=age,
        declared_employer=employer_name,
        declared_annual_income=annual_income,
        consent_given=consent,
    )
    st.session_state["myinfo_result"] = myinfo

if "myinfo_result" in st.session_state:
    myinfo = st.session_state["myinfo_result"]
    if myinfo.verified:
        badge = "⚠️ Income mismatch flagged" if myinfo.income_mismatch_flag else "✅ Verified"
        st.info(
            f"**MyInfo/CPF KYC:** {badge} — CPF-derived monthly income estimate: "
            f"SGD {myinfo.cpf_derived_monthly_income:,.2f}. _{myinfo.notes}_"
        )
    else:
        st.warning(myinfo.notes)

st.header("Vehicle & Loan Details")

col1, col2 = st.columns(2)
with col1:
    purchase_price = st.number_input("Vehicle purchase price (SGD)", min_value=0.0, value=90000.0, step=500.0)
    omv = st.number_input("OMV - Open Market Value (SGD)", min_value=0.0, value=25000.0, step=500.0)
    requested_loan_amount = st.number_input("Requested loan amount (SGD)", min_value=0.0, value=54000.0, step=500.0)
with col2:
    loan_tenure_years = st.number_input("Loan tenure (years)", min_value=1, max_value=10, value=5)
    annual_interest_rate_pct = st.number_input("Annual interest rate, flat (%)", min_value=0.0, value=2.6, step=0.1)

st.subheader("Vehicle valuation")
valuation_method = st.radio(
    "Valuation source",
    [
        "Enter valuation directly",
        "Paste comparable listing prices (sgcarmart/Carro)",
        "Search sgcarmart via Selenium (make/model/year + COE expiry)",
        "Estimate via depreciation heuristic (manual age)",
    ],
    horizontal=False,
)

vehicle_valuation = purchase_price
if valuation_method == "Enter valuation directly":
    vehicle_valuation = st.number_input("Vehicle valuation (SGD)", min_value=0.0, value=purchase_price, step=500.0)

elif valuation_method == "Paste comparable listing prices (sgcarmart/Carro)":
    st.caption(
        "Paste asking prices of comparable listings you've found on sgcarmart.com "
        "or Carro."
    )
    raw_prices = st.text_input("Comparable prices, comma-separated (SGD)", value="88000, 91000, 89500")
    try:
        prices = [float(p.strip()) for p in raw_prices.split(",") if p.strip()]
        estimate = estimate_from_comparables(prices)
        vehicle_valuation = estimate.suggested_valuation
        st.success(
            f"Suggested valuation: SGD {estimate.suggested_valuation:,.2f} "
            f"(range SGD {estimate.low:,.2f} - {estimate.high:,.2f}, {estimate.method})"
        )
    except ValueError as exc:
        st.error(str(exc))

elif valuation_method == "Search sgcarmart via Selenium (make/model/year + COE expiry)":
    st.caption(
        "Runs a single, on-demand headless-browser search against sgcarmart.com for "
        "comparable listings, and computes remaining COE life from the registration "
        "date (10-year standard term, or supply the actual COE expiry if renewed). "
        "Requires `selenium` + a Chrome/Chromium browser reachable from wherever this "
        "app runs, and outbound network access to sgcarmart.com - see the README for "
        "the ToS/robots.txt caveats before using this against the live site."
    )
    make = st.text_input("Make", value="Toyota")
    model = st.text_input("Model", value="Corolla Altis")
    year_of_manufacture = st.number_input(
        "Year of manufacture / registration", min_value=1990, max_value=dt.date.today().year, value=2019
    )
    coe_col1, coe_col2 = st.columns(2)
    with coe_col1:
        registration_date = st.date_input(
            "Registration date", value=dt.date(int(year_of_manufacture), 1, 1)
        )
    with coe_col2:
        coe_renewed = st.checkbox("COE has been renewed (enter actual expiry instead)")
        coe_expiry_input = (
            st.date_input("Actual COE expiry date", value=dt.date.today())
            if coe_renewed
            else None
        )

    status = coe_status(
        registration_date=None if coe_renewed else registration_date,
        coe_expiry_date=coe_expiry_input if coe_renewed else None,
    )
    if status.expired:
        st.error(f"COE expired on {status.expiry_date} - vehicle must be deregistered/renewed.")
    else:
        st.info(f"COE expiry: {status.expiry_date} ({status.remaining_years:.1f} years remaining)")

    if st.button("Run sgcarmart comparable search"):
        try:
            from credit_agent.scraper import fetch_comparables_via_selenium

            prices = fetch_comparables_via_selenium(
                make=make,
                model=model,
                year_from=int(year_of_manufacture),
            )
            estimate = estimate_from_comparables(prices)
            st.session_state["scraper_estimate"] = estimate
            st.success(
                f"Found {len(prices)} comparable(s). Suggested valuation: "
                f"SGD {estimate.suggested_valuation:,.2f} "
                f"(range SGD {estimate.low:,.2f} - {estimate.high:,.2f})"
            )
        except RuntimeError as exc:
            st.error(str(exc))
            st.caption(
                "Falling back to the COE-remaining depreciation estimate below."
            )

    if "scraper_estimate" in st.session_state:
        vehicle_valuation = st.session_state["scraper_estimate"].suggested_valuation
    else:
        annual_mileage_km = st.number_input(
            "Annual mileage (km)", min_value=0.0, value=15000.0, step=500.0, key="coe_mileage"
        )
        estimate = estimate_from_coe_remaining(omv, status.remaining_years, annual_mileage_km=annual_mileage_km)
        vehicle_valuation = estimate.suggested_valuation
        st.info(
            f"Fallback (COE-remaining depreciation) valuation: SGD {estimate.suggested_valuation:,.2f} "
            f"(range SGD {estimate.low:,.2f} - {estimate.high:,.2f})"
        )

else:
    vehicle_age_years = st.number_input("Vehicle age (years)", min_value=0.0, value=2.0, step=0.5)
    annual_mileage_km = st.number_input("Annual mileage (km)", min_value=0.0, value=15000.0, step=500.0)
    estimate = estimate_from_depreciation(omv, vehicle_age_years, annual_mileage_km)
    vehicle_valuation = estimate.suggested_valuation
    st.success(
        f"Suggested valuation: SGD {estimate.suggested_valuation:,.2f} "
        f"(range SGD {estimate.low:,.2f} - {estimate.high:,.2f}, {estimate.method})"
    )

st.divider()

if st.button("Assess creditworthiness", type="primary"):
    applicant = Applicant(
        age=int(age),
        gender=gender,
        relationship_status=RelationshipStatus(relationship_status),
        employment_sector=EmploymentSector(employment_sector),
        annual_income=annual_income,
        has_acra_litigation=has_acra_litigation,
        cbes=CBESRecord(
            on_time_payment_pct=on_time_pct,
            delinquencies_12m=int(delinquencies),
            existing_secured_monthly_repayment=existing_secured,
            existing_unsecured_monthly_repayment=existing_unsecured,
        ),
    )
    loan = VehicleLoanApplication(
        purchase_price=purchase_price,
        omv=omv,
        vehicle_valuation=vehicle_valuation,
        requested_loan_amount=requested_loan_amount,
        loan_tenure_years=int(loan_tenure_years),
        annual_interest_rate_pct=annual_interest_rate_pct,
    )
    result = score_application(applicant, loan)

    st.header("Result")
    score_col, decision_col = st.columns([1, 2])
    with score_col:
        st.metric("Creditworthiness score", f"{result.total_score:.1f} / 100")
    with decision_col:
        if result.decision == "AUTO-APPROVED":
            st.success(f"✅ {result.decision} (score >= {AUTO_APPROVE_THRESHOLD}, no policy breach)")
        elif result.decision.startswith("REFER"):
            st.warning(f"🟡 {result.decision} (score {REFER_THRESHOLD}-{AUTO_APPROVE_THRESHOLD - 1}, or a policy breach)")
        else:
            st.error(f"🔴 {result.decision}")

    if result.hard_fail_reasons:
        st.error("Policy breaches:\n" + "\n".join(f"- {r}" for r in result.hard_fail_reasons))

    st.subheader("Underwriting rule checks")
    rule_col1, rule_col2 = st.columns(2)
    with rule_col1:
        st.metric(
            "DSR (Debt Servicing Ratio)",
            f"{result.dsr:.1%}",
            delta=f"cap {result.dsr_cap:.0%}",
            delta_color="off",
        )
        st.write("✅ Within cap" if result.dsr_pass else "❌ Exceeds cap")
    with rule_col2:
        st.metric(
            "LTV (Loan-to-Value)",
            f"{result.ltv:.1%}",
            delta=f"cap {result.ltv_cap:.0%}",
            delta_color="off",
        )
        st.write("✅ Within cap" if result.ltv_pass else "❌ Exceeds cap")

    st.subheader("Score breakdown")
    b = result.breakdown
    st.table(
        {
            "Component": [
                "DSR headroom (30)",
                "CBES payment punctuality (25)",
                "LTV headroom (15)",
                "Employment sector (10)",
                "ACRA litigation (10)",
                "Age (5)",
                "Relationship status (5)",
            ],
            "Points awarded": [
                round(b.dsr_score, 1),
                round(b.cbes_punctuality_score, 1),
                round(b.ltv_score, 1),
                round(b.employment_score, 1),
                round(b.acra_score, 1),
                round(b.age_score, 1),
                round(b.relationship_score, 1),
            ],
        }
    )

st.divider()
st.caption(
    "⚠️ Demo/decision-support tool only. MyInfo/CPF and vehicle valuation "
    "integrations are mocked/heuristic — see README before any production use. "
    "A human credit approver must review and authorize every decision."
)
