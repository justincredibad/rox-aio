"""Mock MyInfo / CPF KYC verification stub.

Real MyInfo integration requires registering as a MyInfo relying party with
GovTech/SingPass, a signed client assertion (private_key_jwt), and the
applicant's SingPass login + consent to release specific data fields. CPF
contribution history is likewise pulled via CPF Board's API with consent.

This module simulates that flow's *shape* so the GUI can demonstrate a KYC
step end-to-end without live credentials. Swap ``MockMyInfoClient`` for a
real client implementing the same interface in production.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class MyInfoProfile:
    verified: bool
    full_name: str
    date_of_birth_age: int
    employer_name: str
    cpf_derived_monthly_income: float
    income_mismatch_flag: bool
    notes: str


class MockMyInfoClient:
    """Deterministic mock: derives a plausible CPF income from declared income
    so the demo is reproducible, then flags a mismatch if declared income
    deviates from it by more than 20%.
    """

    MISMATCH_TOLERANCE_PCT = 0.20

    def verify_kyc(
        self,
        nric_or_fin: str,
        declared_full_name: str,
        declared_age: int,
        declared_employer: str,
        declared_annual_income: float,
        consent_given: bool,
    ) -> MyInfoProfile:
        if not consent_given:
            return MyInfoProfile(
                verified=False,
                full_name=declared_full_name,
                date_of_birth_age=declared_age,
                employer_name=declared_employer,
                cpf_derived_monthly_income=0.0,
                income_mismatch_flag=False,
                notes="MyInfo/CPF consent not given - KYC not performed.",
            )

        # Simulated CPF-derived monthly income: assumes declared income is
        # broadly accurate but nudges it to mimic real-world CBES variance.
        simulated_cpf_monthly_income = round((declared_annual_income / 12) * 0.97, 2)
        declared_monthly = declared_annual_income / 12
        deviation = (
            abs(simulated_cpf_monthly_income - declared_monthly) / declared_monthly
            if declared_monthly
            else 0
        )
        mismatch = deviation > self.MISMATCH_TOLERANCE_PCT

        return MyInfoProfile(
            verified=True,
            full_name=declared_full_name,
            date_of_birth_age=declared_age,
            employer_name=declared_employer,
            cpf_derived_monthly_income=simulated_cpf_monthly_income,
            income_mismatch_flag=mismatch,
            notes=(
                "MOCK verification only - not connected to live MyInfo/CPF APIs. "
                "Replace MockMyInfoClient with a real MyInfo relying-party client "
                "for production use."
            ),
        )
