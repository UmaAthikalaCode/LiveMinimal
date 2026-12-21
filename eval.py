"""Run the local checkout against a fresh, isolated copy of the supplied data."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from math import ceil
from graph import evaluate_item
from ingestion import receipt_rows, item_text
from inventory_store import InventoryStore

GOLDEN_CART = Path(__file__).resolve().parent / "data/evaluation/golden_test_cart-v3.json"
FAITHFULNESS_TARGET = 0.95
LATENCY_LIMIT_SECONDS = 5


def benchmark():
    if not GOLDEN_CART.is_file():
        raise SystemExit("The benchmark needs the course fixtures. See README.md for setup and demo tests.")
    with TemporaryDirectory() as tmp:
        store = InventoryStore(tmp)
        for bill in sorted((GOLDEN_CART.parents[1] / "bills").glob("*.txt")):
            store.add(receipt_rows(item_text(bill.read_text())), bill.name)
        assert len(store.items) == 160, "Expected 150 inventory items and 10 receipt items"
        cases = json.loads(GOLDEN_CART.read_text())
        assert len(cases) == 18
        for case in cases:
            result = evaluate_item(store, case["cart_item"])
            advice = result["advice"]
            hit = advice.match
            source = hit.source.replace("-v2.csv", ".csv") if hit else "None"
            bounds = list(map(int, case["expected_score_range"].split("-")))
            yield dict(case=case["test_id"], verdict=advice.verdict, score=advice.score,
                       match=hit.owned["item_name"] if hit else None,
                       verdict_ok=advice.verdict == case["expected_verdict"],
                       score_ok=min(bounds) <= advice.score <= max(bounds),
                       source_ok=source == case["expected_source"],
                       seconds=result["seconds"], calls=result["model_calls"])


if __name__ == "__main__":
    rows = list(benchmark())
    for row in rows:
        row["passed"] = all(row[k] for k in ("verdict_ok", "score_ok", "source_ok"))
    times = sorted(r["seconds"] for r in rows)
    print(json.dumps(dict(results=rows, passed=sum(r["passed"] for r in rows),
                          p95_seconds=times[ceil(.95 * len(times)) - 1],
                          over_limit=sum(t >= LATENCY_LIMIT_SECONDS for t in times)), indent=2))
