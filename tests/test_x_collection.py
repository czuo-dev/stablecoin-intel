import os
import unittest
from unittest.mock import Mock, patch

from src.collectors.twitter_api_io import TwitterAPIioCollector


@patch.dict(os.environ, {"BLIPBIRD_API_KEY": "new", "TWITTERAPI_IO_KEY": "legacy"}, clear=True)
@patch("requests.get")
class ReadTests(unittest.TestCase):
    def test_raw_page_costs_and_budget(self, get):
        search = Mock(status_code=200)
        search.json.return_value = {"tweets": [{"id": "1"}, {"id": "2"}]}
        timeline = Mock(status_code=200)
        timeline.json.return_value = {"data": {"tweets": [{"id": "3"}]}}
        get.side_effect = [search, timeline]
        reader = TwitterAPIioCollector(daily_budget=0.0007)
        self.assertEqual(len(reader.search_tweets("usdc", max_results=1)), 1)
        self.assertEqual(len(reader.get_user_tweets("issuer")), 1)
        self.assertAlmostEqual(reader.estimated_cost, 0.00080)
        self.assertEqual(reader.search_tweets("usdt"), [])
        self.assertEqual(get.call_count, 2)
        for call in get.call_args_list:
            self.assertTrue(call.args[0].startswith("https://api.blipbird.com/twitter/"))
            self.assertEqual(call.kwargs["headers"]["X-API-Key"], "new")
            self.assertFalse(call.kwargs["allow_redirects"])

    def test_empty_pages_spend_budget_without_adding_tweets(self, get):
        response = Mock(status_code=200)
        response.json.return_value = {"tweets": []}
        get.return_value = response
        reader = TwitterAPIioCollector(daily_budget=0.00050)
        reader.search_tweets("usdc")
        reader.get_user_tweets("issuer")
        self.assertEqual(reader.tweet_count, 0)
        self.assertAlmostEqual(reader.estimated_cost, 0.00050)
        reader.search_tweets("dai")
        self.assertEqual(get.call_count, 2)

    def test_failed_requests_do_not_trigger_the_minimum(self, get):
        response = Mock(status_code=200)
        response.json.return_value = {"status": "error", "tweets": []}
        get.side_effect = [response, Mock(status_code=429)]
        reader = TwitterAPIioCollector()
        reader.search_tweets("usdc")
        reader.get_user_tweets("issuer")
        self.assertEqual(reader.estimated_cost, 0)

    def test_zero_budget_prevents_requests(self, get):
        reader = TwitterAPIioCollector(daily_budget=0)
        self.assertEqual(reader.search_tweets("usd"), [])
        self.assertEqual(reader.get_user_tweets("issuer"), [])
        get.assert_not_called()

    def test_explicit_key_is_legacy_and_gone_is_not_retried(self, get):
        get.return_value.status_code = 410
        reader = TwitterAPIioCollector(api_key="explicit")
        self.assertEqual(reader.search_tweets("usd"), [])
        get.assert_called_once()
        self.assertTrue(get.call_args.args[0].startswith("https://api.twitterapi.io/"))
        self.assertEqual(get.call_args.kwargs["headers"]["X-API-Key"], "explicit")
        self.assertEqual(reader.estimated_cost, 0)
