# LiveMinimal

Buy less. Live more.

Compare each proposed purchase with clothing, jewelry and cosmetics you already own. The checkout simulator will show a Buy or Skip verdict, a score out of 10, a fit explanation and prior spend with its inventory source.

![Inventory Manager with the full course inventory](docs/inventory.jpg)

## Run locally

Use a clean Python 3.12 environment. For the 150-item demo, run these commands from the root of a fresh clone before the first launch. No API key is required.

    python3.12 -m venv .venv
    .venv/bin/python -m pip install .
    cp -R sample_data data
    .venv/bin/python run.py

The three CSVs provide 50 items each for clothing, jewelry and cosmetics. To try the two sanitized receipts, choose **Upload → Purchase bill** and select each text file in [sample_data/bills](sample_data/bills). Review and import the five items on each bill for a total of 160. If you already have a personal inventory, use a separate clone to avoid mixing datasets.

For a smaller example, run `.venv/bin/python demo_data.py` instead of the copy command in a fresh clone.

The first use downloads Chroma’s all-MiniLM-L6-v2 model into its local cache. The tokenizers pin keeps Chroma’s ONNX tokenizer compatible. One local server opens Inventory Manager and LookGreat in separate browser tabs. Stop the launcher with Ctrl+C before starting a second instance against the same database.

## Inventory Manager

In the full dataset, the three baseline CSVs seed a persistent Chroma collection once. Receipts are imported separately through Upload. Quick Add, edits and confirmed deletes persist in chroma_db/ and never change the original files. A browser refresh resets the shopping bag but leaves saved inventory intact. This is a single-user local app. Both tabs use one shared inventory in the server process. The checkout watches for a new inventory version every 0.8 seconds while active.

- Each owned item is a single document containing its seven fields. Its source and record number stay in metadata.
- Duplicate checks compare all seven normalized fields, ignoring case. Identical rows count once even if they come from different files. Give distinct purchases different notes. Edits retain the original ID. Deleting a row allows a later manual reimport.
- Chroma embeds only new or updated items. The small per-category BM25 indexes refresh from the current inventory on each successful write.
- Upload a UTF-8 CSV, TXT receipt or PDF with a text layer (up to 2 MB and 25 PDF pages). Check the editable preview before importing. Fix invalid CSV rows in the file. Scanned PDFs require text extraction outside this app.
- Both supplied receipt layouts parse on-device. Confirm fit for ambiguous descriptions such as “Relaxed”. The app uses listed line prices before discounts and taxes.

### Optional OpenRouter extraction

For an unfamiliar receipt, put OPENROUTER_API_KEY in the local ignored .env file. Review the cleaned text carefully and remove identifying information. Only pressing the explicit send button calls openai/gpt-4o-mini through OpenRouter, which may use credits. Extraction is separate from saving. Check every extracted line against the receipt before importing.

## LookGreat checkout

![LookGreat showing the matching lipstick and prior price](docs/checkout.jpg)

Try adding **Liquid Silver Drop Earrings** in Inventory Manager under Jewelry, with **Polished Silver** as the color or shade, a price of $39 and fit set to n/a. Watch the $48 earrings in LookGreat change from 10/10 to 2/10. Expand the score to inspect the match.

### Architecture

![Ingestion and hybrid retrieval diagram](docs/architecture.jpg)


Expand a LiveMinimal score to see the decision, matched item, fit and original price. Potential savings use the proposed prices of products marked Skip. The store is a simulator and cannot place orders.

- The checkout runs a LangGraph workflow for each changed item. It filters both indexes by category, gets up to three Chroma and three positive BM25 hits, then combines ranks with equal-weight reciprocal rank fusion (k=60) by inventory ID.
- The gate prioritizes exact token matches on name and shade. Otherwise it requires dense evidence and additional overlap at moderate similarities. MiniLM's normalized vectors use cosine similarity derived from squared L2 distance. Initial cutoffs of 0.62 and 0.74 are heuristics from development examples. They can miss paraphrases or accept lookalikes.
- A failed gate skips generation and returns Buy 10/10. A search failure shows Unavailable and can be retried. Exact duplicates score Skip 1–2, similar items Skip 2–3, and tight or loose replacements Buy 7–8. Local mode uses the upper end of each range.
- Checkout always scores locally, even when an OpenRouter key is configured for receipt extraction. Unchanged products reuse their scores until inventory changes. The graph still supports explicit model evaluation outside the storefront.
- graph.evaluate_item returns the ranked candidates, evidence, decision, scoring mode, call count and timing for evaluation. Automated tests use temporary indexes and simulated model responses. The 18-case benchmark is separate.

## Run checks

The public smoke test creates a temporary inventory, checks both pages and verifies all three scores. It works without the course files.

    .venv/bin/python -m unittest discover -s tests -p test_demo.py

For the full suite and the 18-case evaluation, restore the local fixtures listed below in a separate clean copy and run

    .venv/bin/python -m unittest discover -s tests -v
    .venv/bin/python eval.py

The full test suite and benchmark require the course fixtures. The evaluation creates a temporary index with both receipts included and compares verdict, score range and source filename. A reference run passed 15/18. T05 and T06 missed paraphrases and T12 returned a different bracelet. Fixture tests check benchmark inputs. Tests use temporary databases for inventory writes and mock the optional API call. No API key is needed.

## Local files

The [sample data](sample_data) contains anonymized inventory and two sanitized bills. The golden evaluation cart is separate and is required only for the full test suite and benchmark. Keep personal data and local changes in the ignored `data/` folder.

| Folder | Contents |
| --- | --- |
| data/inventory/ | Three liveminimal_*_inventory-v2.csv files |
| data/bills/ | sample_purchase_bill_store1-v2.txt and sample_purchase_bill_online_order-v3.txt |
| data/evaluation/ | golden_test_cart-v3.json |
| chroma_db/ | Persistent local inventory and vector index |
| reports/ | Local reports and videos |

## Privacy

Keep personal files, local indexes, reports and secrets outside Git. The blank .env.example documents the optional key name. Never paste a key into source code or chat. Before publishing, inspect staged files, diffs and outgoing commits for credentials, personal data and receipt details. Git ignore rules alone cannot protect tracked files.
