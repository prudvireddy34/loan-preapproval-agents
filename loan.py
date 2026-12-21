import argparse
import json
import os
from decimal import Decimal as D
from pathlib import Path

import agentstack
from providers import Demo, Providers, require

ROOT = Path(__file__).resolve().parent
agentstack.conf.PATH = ROOT


def amount(value, minimum=0):
    require(type(value) in (int, float, D))
    number = D(str(value))
    require(number.is_finite() and minimum <= number <= 10**10 and number == number.quantize(D(".01")))
    return number


@agentstack.agent
def credit(source, app, evidence, policy):
    score = D(str(source.credit()))
    require(300 <= score <= 850 and score == int(score))
    return {"score": int(score)}


@agentstack.agent
def income(source, app, evidence, policy):
    gross, frequency = source.income()
    periods = {"WEEKLY":52, "BIWEEKLY":26, "SEMI_MONTHLY":24, "MONTHLY":12}
    annual = amount(gross, D(".01")) * periods[frequency]
    return {"monthly_income": annual / 12, "annual_income": annual}


@agentstack.agent
def assets(source, app, evidence, policy):
    balances = source.assets()
    require(balances)
    return {"liquid_assets": sum(amount(x, -10**10) for x in balances)}


@agentstack.agent
def property_check(source, app, evidence, policy):
    loan, price, appraisal = [amount(app[k], 1) for k in ("loan","price","appraisal")]
    require(loan <= price)
    value = min(price, appraisal)
    return {"collateral_value": value, "ltv_pct": 100 * loan / value,
            "cash_to_close": price - loan + amount(app["closing_costs"])}


@agentstack.agent
def risk(source, app, evidence, policy):
    housing = amount(app["monthly_housing"], 1)
    debt = housing + amount(app["monthly_other_debt"])
    cash = evidence["cash_to_close"] + housing * amount(policy["reserve_months"])
    checks = {
        "credit_below_minimum": evidence["score"] < amount(policy["min_score"]),
        "dti_above_limit": debt * 1200 > amount(policy["max_dti_pct"]) * evidence["annual_income"],
        "ltv_above_limit": amount(app["loan"]) * 100 > amount(policy["max_ltv_pct"]) * evidence["collateral_value"],
        "insufficient_cash": evidence["liquid_assets"] < cash,
    }
    reasons = [key for key, failed in checks.items() if failed]
    return {"dti_pct": debt * 1200 / evidence["annual_income"], "required_assets": cash,
            "reasons": reasons, "recommendation": "review" if reasons else "conditional_preapproval"}


AGENTS = dict(credit=credit, income=income, assets=assets, property=property_check, risk=risk)


def assess(app, source, trace=False):
    if app.get("consent") is not True:
        return {"recommendation":"blocked", "reasons":["consent_required"]}
    policy = json.loads((ROOT/"policy.json").read_text(), parse_float=D)
    tasks = agentstack.get_all_tasks()
    require([t.agent for t in tasks] == list(AGENTS))
    require(set(agentstack.get_all_agent_names()) == set(AGENTS))
    result = {"recommendation":"review", "reasons":[], "agents":{}}
    if trace:
        import agentops
        agentops.init(api_key=os.environ["AGENTOPS_API_KEY"], auto_start_session=False,
                      instrument_llm_calls=False, env_data_opt_out=True)
        context = agentops.start_trace(trace_name="mortgage_screen")
        from opentelemetry import trace as otel
        tracer = otel.get_tracer("mortgage")
    for task in tasks:
        name = task.agent
        if name == "risk" and result["reasons"]:
            result["agents"][name] = "skipped"
            break
        span = tracer.start_span(name) if trace else None
        try:
            output = AGENTS[name](source, app, result, policy)
            require(task.expected_output in output)
            result.update(output)
            result["agents"][name] = "complete"
        except Exception:
            # Provider errors can contain borrower data. Keep the report redacted.
            result["agents"][name] = "incomplete"
            result["reasons"].append(name + "_check_failed")
        finally:
            if span:
                span.set_attribute("check.status", result["agents"][name])
                span.end()
    if trace:
        agentops.end_trace(context, end_state="Error" if "incomplete" in result["agents"].values() else "Success")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("application", type=Path, nargs="?", default=ROOT/"example.json")
    parser.add_argument("--providers", action="store_true")
    parser.add_argument("--trace", action="store_true")
    args = parser.parse_args()
    application = json.loads(args.application.read_text(), parse_float=D)
    report = assess(application, Providers() if args.providers else Demo(), args.trace)
    report["mode"] = "provider_requests" if args.providers else "synthetic_demo"
    print(json.dumps(report, indent=2, default=lambda x: float(round(x, 2))))
