# Mortgage pre-approval with five agents

I built this prototype to show how a mortgage application moves from financial verification to a pre-approval recommendation. I wanted each result to be easy to explain, so I split the work across five agents and kept the lending rules in [policy.json](policy.json).

I used AgentStack to define the agents and their tasks, wrote Python adapters for Experian credit reports and Plaid payroll and balances, and added optional AgentOps tracing. I tested the integrations with mocked responses. Live provider access requires lender credentials.

## Try the demos

- **[Borrower website](https://prudvireddy34.github.io/loan-preapproval-agents/apply/)** — Select **Check estimate** with the sample figures to see **Conditional pre-approval**. Change the loan amount or purchase price and check again.
- **[Interactive slider demo](https://prudvireddy34.github.io/loan-preapproval-agents/)** — Lower the appraisal from $410,000 to $390,000. With the loan fixed at $320,000, the loan-to-value ratio rises from 80% to 82.05%. The result changes instantly to **Manual review** because the example limit is 80%.

Use sample figures only. Both demos calculate results in your browser without submitting your entries, running a credit check, or issuing a loan offer.

## Run the Python workflow

Use Python 3.12 from the extracted directory.

    python -m venv .venv
    source .venv/bin/activate
    python -m pip install -r requirements.txt
    python loan.py
    python -m unittest -v

The default run uses synthetic provider data even when given a different application.
AgentStack loads the agent roster and task sequence from src/config. A custom Python runner dispatches five deterministic agents, checks task outputs and skips risk evaluation on missing evidence. No language model receives financial records.

|Agent|Evidence and calculation|
|---|---|
|Credit|One Experian creditProfile with one matching riskModel score on a 300–850 scale|
|Income|Latest pay stub from one completed Plaid payroll stream, at most 45 days old. Annualize gross earnings using pay frequency and divide by 12|
|Assets|Sum available USD checking and savings balances from one Plaid Item|
|Property|Use the lower of purchase price and supplied appraisal for loan-to-value|
|Risk|Divide proposed housing plus other monthly debt by gross monthly income. Require down payment, closing costs and housing reserves|

Use example.json as the application schema. Amounts are USD. Supply full monthly housing including taxes, insurance and dues. Exclude proposed housing from other debt. The appraisal and monthly obligations are trusted inputs requiring independent verification. No automated valuation or debt retrieval is included. Calculations compare unrounded values against illustrative policy.json limits. Only the displayed figures are rounded.

## Provider setup

Use test credentials and synthetic identities first. Keep credentials outside source control. Run one isolated process per application. Bind every token, report request and appraisal to the same applicant and transaction upstream. Obtain documented authorization and permissible purpose before setting consent true. The flag is only a gate. Credit requests may incur charges or create inquiries.

    python loan.py private/application.json --providers

Configure these environment variables via your secret manager.

* EXPERIAN_URL is the HTTPS report endpoint under experian.com for your subscribed product. EXPERIAN_TOKEN is a current OAuth bearer token. EXPERIAN_REQUEST is a local path to the complete lender-approved JSON request including the score option. EXPERIAN_MODEL selects riskModel.modelIndicator. Validate the adapter against your contract before use. Token exchange and refresh are external.
* PLAID_ENV defaults to sandbox. Set production explicitly for production Plaid calls. This setting does **not** control Experian. Supply PLAID_CLIENT_ID, PLAID_SECRET, PLAID_ACCESS_TOKEN for Balance and PLAID_USER_TOKEN for Payroll Income. Complete Plaid Link and payroll processing upstream. Balance is requested on demand. Payroll retrieval returns previously collected evidence.
* Optional AGENTOPS_API_KEY with --trace enables AgentOps tracing. The runner adds stage names and completion status only. Review SDK telemetry and retention before enabling on sensitive workloads. Standard output contains financial data and must be protected.

The demo recommendation is nonbinding. Missing consent blocks the workflow. Failed checks and threshold exceptions require review. Do not issue offers or denials from this prototype. Before operational use validate source freshness, ownership, debt completeness, recurring income, property evidence, lender rules, fair lending outcomes and applicable legal requirements. Require an authorized underwriter to sign off. Tests mock HTTP and telemetry and do not establish live compatibility.

## GitHub Pages

GitHub Pages publishes from the root of `main`. The slider demo and borrower form share `docs/index.html` through Jekyll. When changing the Python policy, update the JavaScript rules in that file too.
