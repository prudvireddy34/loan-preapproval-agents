import json
import os
from datetime import date, timedelta
from pathlib import Path

import requests

env = os.environ


def require(condition):
    if not condition:
        raise ValueError("Missing or invalid evidence")


def post(url, payload, headers=None):
    response = requests.post(url, json=payload, headers=headers, timeout=(4, 20),
                             allow_redirects=False)
    require(response.status_code == 200)
    data = response.json()
    require(not data.get("error"))
    return data


class Providers:
    def credit(self):
        url = env["EXPERIAN_URL"]
        from urllib.parse import urlparse
        parsed = urlparse(url)
        require(parsed.scheme == "https" and parsed.hostname.endswith(".experian.com"))
        data = post(url, json.loads(Path(env["EXPERIAN_REQUEST"]).read_text()),
                    {"Authorization": "Bearer " + env["EXPERIAN_TOKEN"]})
        report, = data["creditProfile"]
        score, = [m["score"] for m in report["riskModel"]
                  if m["modelIndicator"] == env["EXPERIAN_MODEL"]]
        return score

    def plaid(self, path, **params):
        host = {"sandbox": "sandbox", "production": "production"}[env.get("PLAID_ENV","sandbox")]
        return post(f"https://{host}.plaid.com/{path}", {
            "client_id": env["PLAID_CLIENT_ID"], "secret": env["PLAID_SECRET"], **params})

    def assets(self):
        accounts = self.plaid("accounts/balance/get", access_token=env["PLAID_ACCESS_TOKEN"])["accounts"]
        deposits = [a for a in accounts if a["type"] == "depository"
                    and a["subtype"] in ("checking", "savings")]
        require(deposits and len({a["account_id"] for a in deposits}) == len(deposits))
        require(all(a["balances"]["iso_currency_code"] == "USD" for a in deposits))
        return [a["balances"]["available"] for a in deposits]

    def income(self):
        item, = self.plaid("credit/payroll_income/get", user_token=env["PLAID_USER_TOKEN"])["items"]
        require(item["status"]["processing_status"] == "PROCESSING_COMPLETE")
        stream, = item["payroll_income"]
        stub = max(stream["pay_stubs"], key=lambda s: s["pay_period_details"]["pay_date"])
        period = stub["pay_period_details"]
        require(timedelta() <= date.today()-date.fromisoformat(period["pay_date"]) <= timedelta(days=45))
        total = stub["earnings"]["total"]
        require(total["iso_currency_code"] == "USD")
        return total["current_amount"], period["pay_frequency"]


class Demo:
    def credit(self):
        return 740

    def income(self):
        return 5000, "SEMI_MONTHLY"

    def assets(self):
        return [12000, 90000]
