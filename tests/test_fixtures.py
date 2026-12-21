"""Offline checks for the supplied v2/v3 benchmark, independent of the app."""

import csv
import json
import re
import unittest
from decimal import Decimal

from eval import GOLDEN_CART
from ingestion import CATEGORIES, FIT_VALUES, INVENTORY_FIELDS

DATA = GOLDEN_CART.parents[1]


class FixtureTests(unittest.TestCase):
    def test_baseline(self):
        for category in CATEGORIES:
            path = DATA / "inventory" / f"liveminimal_{category}_inventory-v2.csv"
            with path.open(encoding="utf-8-sig", newline="") as stream:
                reader = csv.DictReader(stream)
                self.assertEqual(tuple(reader.fieldnames), INVENTORY_FIELDS)
                rows = list(reader)
            self.assertEqual(len(rows), 50)
            for row in rows:
                self.assertEqual(row["category"], category)
                self.assertTrue(row["item_name"].strip())
                self.assertIn(row["fit"], FIT_VALUES)
                self.assertGreaterEqual(Decimal(row["price"]), 0)

    def test_receipt_examples(self):
        patterns = {
            "store1-v2": r"^(\d+)\. ",
            "online_order-v3": r"^\[Item (\d+)\]",
        }
        for name, pattern in patterns.items():
            path = DATA / "bills" / f"sample_purchase_bill_{name}.txt"
            items = re.findall(pattern, path.read_text(encoding="utf-8"), re.M)
            self.assertEqual(items, list("12345"))

    def test_golden_cart(self):
        cases = json.loads(GOLDEN_CART.read_text(encoding="utf-8"))
        self.assertEqual([c["test_id"] for c in cases],
                         [f"T{i:02}" for i in range(1, 19)])
        groups = [
            ("exact_duplicate", 4, "Skip", "1-2"),
            ("semantic_paraphrase", 4, "Skip", "2-3"),
            ("fit_replacement", 4, "Buy", "7-8"),
            ("no_match_gate", 4, "Buy", "10"),
            ("category_filter_trap", 2, "Buy", "10"),
        ]
        for prefix, count, verdict, score in groups:
            bucket = [c for c in cases if c["test_type"].startswith(prefix)]
            self.assertEqual(len(bucket), count, prefix)
            for case in bucket:
                self.assertEqual(case["expected_verdict"], verdict)
                self.assertEqual(case["expected_score_range"], score)
                self.assertEqual(case["expected_source"] == "None", score == "10")
        sources = {p.name.replace("-v2.csv", ".csv")
                   for p in (DATA / "inventory").glob("*.csv")}
        sources.update(p.name for p in (DATA / "bills").glob("*.txt"))
        for case in cases:
            self.assertIn(case["cart_item"]["category"], CATEGORIES)
            self.assertIn(case["expected_source"], sources | {"None"})
            self.assertIn(case["expected_verdict"], ("Buy", "Skip"))
