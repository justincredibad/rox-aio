# Credit Scoring Agent (Hire-Purchase / Vehicle Loans)

A decision-support tool for credit approvers assessing hire-purchase (vehicle)
loan applications in Singapore. It scores applicant creditworthiness from
**1-100** against DSR/LTV underwriting rules and recommends auto-approval,
manual review, or decline.

> ⚠️ **Not a production underwriting system.** MyInfo/CPF KYC and vehicle
> valuation are mocked/heuristic (see [Integration notes](#integration-notes)
> below). A human credit approver must review and authorize every decision.
> This tool does not constitute credit or legal advice.

## Underwriting rules implemented

- **DSR (Debt Servicing Ratio):** total monthly debt obligations (existing
  secured + unsecured repayments, plus the new loan's installment) must be
  within **60%** of gross monthly income, or **80%** if annual income exceeds
  **SGD 72,000**.
- **LTV (Loan-to-Value):** the loan amount must be within **70%** of the lower
  of purchase price or vehicle valuation, if the vehicle's **OMV is below
  SGD 20,000**. If OMV is **SGD 20,000 or above**, LTV must be within **60%**.

Both are hard policy caps: breaching either one forces the application out of
the auto-approval band regardless of the composite score.

## Scoring rubric (100 points)

| Component                        | Points | Basis |
|-----------------------------------|-------:|-------|
| DSR headroom                      | 30 | Full points below 50% utilization of the DSR cap, scaling to 0 at the cap |
| CBES payment punctuality          | 25 | On-time payment % minus a penalty per delinquency in the last 12 months |
| LTV headroom                      | 15 | Same headroom curve as DSR, against the LTV cap |
| Employment sector                 | 10 | Government/Statutory Board > Listed/MNC > SME > Self-employed > Gig > Unemployed |
| ACRA litigation                   | 10 | Full points if no litigation on record, 0 if there is |
| Age                                | 5  | Full points for prime working age (30-55), tapering at the edges |
| Relationship status               | 5  | Minor stability signal |

**Score >= 80 with no policy breach → recommended for auto-approval.**
60-79, or any policy breach → refer for manual review. Below 60 → decline
recommended.

Applicants outside the 21-70 age eligibility band are also treated as a hard
fail (capped below the auto-approval threshold).

> **Fairness note:** relationship status is included at a deliberately small
> weight because it was specified as a rating criterion, but marital status
> can act as a proxy for protected characteristics. Compliance/legal should
> review this before any live use (see MAS fair lending guidance). Gender is
> collected only for KYC/demographic records and is never used as a scoring
> input.

## Vehicle valuation

`credit_agent/valuation.py` estimates collateral value two ways, without
scraping sgcarmart.com or Carro (neither offers a public API, and automated
scraping may violate their terms of service):

1. **Comparables:** paste asking prices for similar listings you found
   manually on sgcarmart/Carro; the tool returns the median as a suggested
   valuation.
2. **Depreciation heuristic:** a straight-line COE depreciation estimate from
   OMV, vehicle age, and mileage, when no comparables are available.

For production use, replace this with a licensed valuation data feed or an
official data partnership with these providers.

## MyInfo / CPF KYC

`credit_agent/myinfo.py` simulates a MyInfo + CPF contribution-history KYC
check (identity + employment verification, and a sanity check of declared
income against CPF-derived income). It is a mock — real integration requires
registering as a MyInfo relying party with GovTech/SingPass and pulling CPF
contribution data with the applicant's consent. Swap `MockMyInfoClient` for a
real client implementing the same interface.

## Running the GUI

```bash
cd credit-scoring-agent
pip install -r requirements.txt
streamlit run app.py
```

Then open the local URL Streamlit prints (defaults to http://localhost:8501).

## Running tests

```bash
cd credit-scoring-agent
pip install -r requirements.txt
pytest
```

## Project layout

```
credit-scoring-agent/
├── app.py                     # Streamlit GUI
├── credit_agent/
│   ├── models.py               # Applicant / loan / score data models
│   ├── scoring.py               # DSR/LTV rules + 1-100 scoring engine
│   ├── valuation.py             # Vehicle valuation estimator
│   └── myinfo.py                 # Mock MyInfo/CPF KYC client
├── tests/
│   ├── test_scoring.py
│   └── test_valuation.py
└── requirements.txt
```

## Integration notes

To move from demo to production:

- Replace `MockMyInfoClient` with a real MyInfo relying-party integration
  (SingPass auth, signed client assertion, consented data retrieval) and a
  CPF Board API client for contribution history.
- Replace the valuation estimator with a licensed vehicle valuation data
  feed, or a formal data-sharing agreement with sgcarmart/Carro.
- Wire `credit_agent.scoring` to a real CBES/credit bureau API pull instead
  of manual entry.
- Have compliance/legal review the scoring weights, in particular the use of
  relationship status, before deploying against real applicants.
