"""Category-filtered MiniLM and BM25 search with equal-weight rank fusion."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from ingestion import CATEGORIES
from inventory_store import tokens

TOP_K_PER_RETRIEVER = 3
RRF_K = 60


@dataclass(frozen=True)
class Candidate:
    item_id: str
    owned: dict
    source: str
    line: int
    dense_rank: int | None
    keyword_rank: int | None
    similarity: float | None
    rrf: float


def reciprocal_rank(*ranks):
    return sum(1 / (RRF_K + rank) for rank in ranks if rank is not None)


def retrieve(store, item):
    category = item["category"]
    if category not in CATEGORIES or not item["item_name"].strip():
        raise ValueError("Provide an item name and a supported category.")
    query = " ".join(item.get(k, "") for k in ("item_name", "color_or_shade", "brand")).strip()
    # Read both indexes under one version. No model requests occur under this lock.
    with store.lock:
        if category not in store.keywords:
            return []
        ids, index = store.keywords[category]
        limit = min(TOP_K_PER_RETRIEVER, len(ids))
        with ThreadPoolExecutor(max_workers=1) as pool:
            dense = pool.submit(store.collection.query, query_texts=[query], n_results=limit,
                                where={"category": category}, include=["distances"])
            scores = index.get_scores(tokens(query))
            top = sorted(range(len(ids)), key=lambda i: -scores[i])[:limit]
            keywords = [ids[i] for i in top if scores[i] > 0]
            results = dense.result()
        vectors = results["ids"][0]
        if not vectors:
            raise RuntimeError("The inventory indexes are out of sync.")
        # Chroma uses squared L2 on our normalized MiniLM vectors.
        similarities = {key: 1 - distance / 2
                        for key, distance in zip(vectors, results["distances"][0])}
        candidates = []
        for key in dict.fromkeys(vectors + keywords):
            row = store.items[key]
            if row["category"] != category:
                raise RuntimeError("Invalid category in search results.")
            meta = store.metadata[key]
            dr = vectors.index(key) + 1 if key in vectors else None
            kr = keywords.index(key) + 1 if key in keywords else None
            candidates.append(Candidate(key, row.copy(), meta["source"], meta["line"], dr, kr,
                                        similarities.get(key), reciprocal_rank(dr, kr)))
        return sorted(candidates, key=lambda c: (-c.rrf, -c.similarity if c.similarity is not None else 2.0))


# Starting cutoffs from development queries, not probabilities or golden labels.
MIN_SIMILARITY = 0.62
STRONG_SIMILARITY = 0.74


def words(value):
    return set(tokens(value))


def exact(item, owned):
    return all(tokens(item.get(k, "")) == tokens(owned[k]) for k in ("item_name", "color_or_shade"))


def select_match(item, candidates):
    """Prefer an exact record, then gate in RRF order using independent evidence."""
    for c in candidates:
        if exact(item, c.owned):
            return c
    name = words(item["item_name"])
    shade = words(item.get("color_or_shade", ""))
    for c in candidates:
        other = words(c.owned["item_name"])
        color = words(c.owned["color_or_shade"])
        if c.similarity is None or c.similarity < MIN_SIMILARITY:
            continue
        # Shared material/color alone must not turn different products into duplicates.
        if shade and color and not shade & color and c.similarity < STRONG_SIMILARITY:
            continue
        if c.similarity >= STRONG_SIMILARITY:
            return c
        same_shade = bool(shade and color) and (shade <= color or color <= shade)
        if (same_shade and (c.keyword_rank or c.dense_rank == 1)) or (
            len(name & other) >= 2 and len(name & other) / max(len(name), len(other)) >= .70
        ):
            return c
    return None
