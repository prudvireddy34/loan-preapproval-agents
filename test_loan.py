import json
import unittest
from datetime import date
from unittest.mock import Mock, patch

from loan import ROOT, Demo, Providers, assess


class Screening(unittest.TestCase):
    def setUp(self):
        self.app = json.loads((ROOT / "example.json").read_text())

    def test_demo(self):
        result = assess(self.app, Demo())
        self.assertEqual(result["recommendation"], "conditional_preapproval")
        self.assertEqual((result["ltv_pct"], result["dti_pct"]), (80, 31))
        self.assertEqual(result["required_assets"], 92500)

    def test_consent(self):
        source = Mock()
        self.assertEqual(assess({}, source)["recommendation"], "blocked")
        self.assertFalse(source.mock_calls)

    def test_limits(self):
        source = Demo()
        source.credit = lambda: 679
        source.assets = lambda: [92499]
        self.app.update(appraisal=399999, monthly_other_debt=1800.01)
        result = assess(self.app, source)
        self.assertEqual(result["recommendation"], "review")
        self.assertEqual(len(result["reasons"]), 4)

    def test_error(self):
        source = Demo()
        source.income = Mock(side_effect=TimeoutError("private"))
        result = assess(self.app, source)
        self.assertEqual(result["agents"]["risk"], "skipped")
        self.assertNotIn("private", str(result))

    @patch.dict("os.environ", EXPERIAN_URL="https://sandbox.experian.com/report",
                EXPERIAN_REQUEST=str(ROOT/"example.json"), EXPERIAN_TOKEN="test",
                EXPERIAN_MODEL="X", PLAID_CLIENT_ID="test", PLAID_SECRET="test",
                PLAID_ACCESS_TOKEN="test", PLAID_USER_TOKEN="test", PLAID_ENV="sandbox")
    @patch("providers.requests.post")
    def test_provider_shapes(self, post):
        period = {"pay_frequency":"BIWEEKLY", "pay_date":date.today().isoformat()}
        stub = {"pay_period_details":period, "earnings":{"total":{
            "current_amount":4800, "iso_currency_code":"USD"}}}
        item = {"status":{"processing_status":"PROCESSING_COMPLETE"},
                "payroll_income":[{"pay_stubs":[stub]}]}
        account = {"account_id":"a","type":"depository","subtype":"checking",
                   "balances":{"available":95000,"iso_currency_code":"USD"}}
        data = [{"creditProfile":[{"riskModel":[{"modelIndicator":"X","score":"0750"}]}]},
                {"items":[item]}, {"accounts":[account]}]
        post.return_value.status_code = 200
        post.return_value.json.side_effect = data * 2
        result = assess(self.app, Providers())
        self.assertEqual(result["recommendation"], "conditional_preapproval")
        self.assertEqual(result["monthly_income"], 10400)
        period["pay_date"] = "2000-01-01"
        self.assertEqual(assess(self.app, Providers())["reasons"], ["income_check_failed"])

    @patch.dict("os.environ", AGENTOPS_API_KEY="test")
    @patch("agentops.init")
    @patch("agentops.start_trace")
    @patch("agentops.end_trace")
    @patch("opentelemetry.trace.get_tracer")
    def test_trace(self, tracer, end, start, init):
        assess(self.app, Demo(), True)
        self.assertEqual(tracer.return_value.start_span.call_count, 5)
        end.assert_called_once_with(start.return_value, end_state="Success")
