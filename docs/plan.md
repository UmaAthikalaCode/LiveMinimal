# LiveMinimal implementation outline

> This is the original design outline. See the README for the implemented behavior. LookGreat scores locally, and the inventory shows category counts.

## Phase boundaries

| Phase | Deliverable | Check before moving on |
| --- | --- | --- |
| 1 · Foundation | Five module boundaries, private fixture copies and offline checks | Validate 150 rows, two five-item receipts and 18 cases |
| 2 · Inventory UI | Streamlit Inventory Manager with session-only sample state | Counts and spend reflect edits, deletion requires confirmation, upload previews cannot persist records |
| 3 · Checkout UI | Editable preloaded cart with clearly labeled simulated scores | Add, edit and remove rows, refresh affected cards, expand source details and handle an empty cart |
| 4 · Inventory backend | CSV, Quick Add, receipt parsing and persistent CRUD | Reimport safely, verify edits and deletes in both indexes, measure freshness |
| 5 · Checkout backend | Hybrid retrieval, LangGraph gate and grounded scoring | Check duplicate, replacement, no-match and category isolation behavior |
| 6 · Evaluation and delivery | Run eval.py, review failures, document iterations and prepare the demo | Report measured results separately from targets and review Git history before publishing |

Pause at each phase for review. Announce new packages and external connections before use. Streamlit is the first planned dependency. UI phases use local examples only. Later phases need ChromaDB and its local all-MiniLM-L6-v2 model download, rank-bm25, PDF extraction, LangChain and LangGraph. OpenRouter gpt-4o-mini needs OPENROUTER_API_KEY only for receipt extraction and scoring relevant matches.

## Mode 1 · Inventory Manager

In app.py, put the inventory count and total spend above expandable Clothing, Jewelry and Cosmetics sections. Include Quick Add, single or mixed CSV upload, PDF or text receipt upload, editing and deletion. Preview imports with row errors and duplicate counts before applying changes.

In ingestion.py, treat each row or form entry as one record. Keep item_name, category, brand, color_or_shade, fit, price and notes together. Use cents for money. Preserve source and row or receipt line references separately. Derive deterministic import IDs and retain identity through edits. Distinguish reimports from distinct purchase lines.

Strip receipt headers, payment details, contact information, tax and totals locally before sending item text for extraction. Split by purchase line with overlapping recursive splitting only for long blocks. Review missing or ambiguous attributes before saving. Store1 uses “Relaxed” as a cut description. Preserve it in notes and request fit confirmation instead of inferring loose. Use listed line prices for the sample benchmark.

Upsert or delete affected Chroma records and refresh category BM25 indexes. Measure index visibility separately from receipt parsing and initial model download. Target under one second for incremental updates.

## Mode 2 · Checkout Cart

Use item name, category, brand, shade and proposed price as inputs. Keep test labels out of the UI and scoring context. Show each verdict, score, one or two sentences of reasoning, the matched owned price and an expandable source record. Distinguish proposed price from prior spend.

In retrieval.py, filter both searches by category first. Retrieve three candidates each from Chroma and BM25, fuse ranks with reciprocal rank fusion and deduplicate by item_id. Keep actual match evidence for gating because rank alone cannot establish similarity.

In graph.py, route retrieve → relevance gate → score_item or deterministic fallback. Calibrate the gate using separate development examples. A failed search should surface an error, never a confident no-match recommendation.

| Evidence | Decision | Explanation |
| --- | --- | --- |
| Strong duplicate, fits well or n/a | Skip 1–3 | Cite the owned item, fit and price |
| Strong match marked tight or loose | Buy 7–8 | Explain the replacement and cite the record |
| No qualifying same-category match | Buy 10 | Skip OpenRouter and display “No similar item found in your closet.” |

Use the best supported owned record for prior spend in the first version. Validate prices and citations against stored evidence, never model arithmetic.

## Evaluation contract

Load both receipts as well as the three CSVs into an isolated benchmark index. In eval.py send only cart_item through checkout. Compare outputs afterward. Resolve unversioned expected CSV names to the supplied -v2.csv files and interpret the literal string “None” as no source. Keep original fixtures intact.

| Cases | Expected behavior |
| --- | --- |
| T01–T04 | Exact duplicate, Skip 1–2 |
| T05–T08 | Semantic match, Skip 2–3 |
| T09–T12 | Fit replacement, Buy 7–8 |
| T13–T16 | Novel item, Buy 10 with no scoring call |
| T17–T18 | Cross-category trap, Buy 10 with no scoring call |

Check expected source, actual item identity, fit and prior price separately from verdict and score range. Report supported factual claims divided by all checked factual claims, targeting at least 95%. Record per-item end-to-end time, P95 and cases exceeding the under-five-second target. Log scoring call counts for gated cases. These figures are targets until a live run is complete.
