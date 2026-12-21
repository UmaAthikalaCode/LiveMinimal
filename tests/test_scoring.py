"""Phase 5 development checks. No golden cases, credentials or external calls."""
from io import BytesIO
import json
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from checkout_ui import sample_cart
from graph import NO_MATCH_MESSAGE, evaluate_item, fit_issue
from inventory_store import InventoryStore
from retrieval import reciprocal_rank


def reply(**values):
    return BytesIO(json.dumps({"choices": [{"message": {"content": json.dumps(values)}}]}).encode())


class ScoringTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = TemporaryDirectory()
        cls.addClassCleanup(directory.cleanup)
        cls.store = InventoryStore(directory.name)
        cls.lip, cls.blazer, cls.earrings = sample_cart().values()

    def test_hybrid_and_provenance(self):
        result = evaluate_item(self.store, dict(self.blazer, item_name="Beige tailored summer jacket in linen",
                                               brand=""))
        self.assertEqual(result["match"].owned["item_name"], "Tailored Linen Blazer")
        self.assertTrue(result["match"].source.endswith(".csv"))
        self.assertEqual(result["advice"].verdict, "Buy")
        self.assertEqual(result["model_calls"], 0)
        hits = result["candidates"]
        self.assertLessEqual(len(hits), 6)
        self.assertEqual(len(hits), len({c.item_id for c in hits}))
        self.assertEqual([h.rrf for h in hits], sorted((h.rrf for h in hits), reverse=True))
        self.assertGreater(reciprocal_rank(2, 2), reciprocal_rank(1, None))

    @patch("graph.urlopen")
    def test_no_match_and_category(self, send):
        for item in (self.earrings, dict(self.blazer, category="cosmetics")):
            result = evaluate_item(self.store, item, "fake")
            self.assertTrue(all(c.owned["category"] == item["category"] for c in result["candidates"]))
            self.assertEqual(result["advice"].reason, NO_MATCH_MESSAGE)
            self.assertEqual(result["advice"].score, 10)
            self.assertEqual(result["model_calls"], 0)
        send.assert_not_called()

    @patch("graph.urlopen")
    def test_model_payload_and_evidence(self, send):
        send.return_value = reply(verdict="Skip", score=1, reason="You already own this shade.")
        result = evaluate_item(self.store, dict(self.lip, expected_verdict="SECRET"), "fake")
        payload = json.loads(send.call_args.args[0].data)
        content = payload["messages"][1]["content"]
        self.assertNotIn("SECRET", content)
        self.assertNotIn("notes", content)
        self.assertNotIn(".csv", content)
        self.assertEqual(result["advice"].mode, "ai")
        self.assertEqual(result["advice"].match.owned["price"], "23.00")

    @patch("graph.urlopen")
    def test_unsupported_or_failed_scoring(self, send):
        send.side_effect = [TimeoutError(), reply(verdict="Buy", score=8, reason="Wrong."),
                            reply(verdict="Skip", score=1, reason="It cost $999."),
                            reply(verdict="Skip", score=2, reason="It is tight.")]
        for _ in range(4):
            result = evaluate_item(self.store, self.lip, "fake")
            self.assertEqual(result["advice"].mode, "fallback")
            self.assertEqual(result["advice"].verdict, "Skip")
            self.assertEqual(result["model_calls"], 1)

    def test_notes(self):
        self.assertEqual(fit_issue({"fit": "n/a", "notes": "Sleeves feel too tight."}), "tight")
        self.assertIsNone(fit_issue({"fit": "fits well", "notes": "No longer feels tight."}))

    @patch("graph.urlopen")
    def test_search_failure_is_not_no_match(self, send):
        with patch("graph.retrieve", side_effect=RuntimeError("offline")):
            with self.assertRaises(RuntimeError):
                evaluate_item(self.store, self.lip, "fake")
        send.assert_not_called()
