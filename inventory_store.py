"""One persistent inventory and synchronized per-category keyword indexes."""
import re
import time
from pathlib import Path
from threading import RLock

import chromadb
from chromadb.config import Settings
from rank_bm25 import BM25Okapi

from ingestion import CATEGORIES, INVENTORY_FIELDS, csv_rows, identity, normalize

BASE = Path(__file__).resolve().parent


def tokens(text):
    return re.findall(r"\w+", text.casefold())


def document(item):
    return " | ".join(f"{k}: {item[k]}" for k in INVENTORY_FIELDS)


class InventoryStore:
    def __init__(self, directory, baseline=BASE / "data/inventory"):
        self.lock = RLock()
        self.version = 0
        self.client = chromadb.PersistentClient(
            path=str(directory), settings=Settings(anonymized_telemetry=False)
        )
        self.collection = self.client.get_or_create_collection(name="liveminimal_inventory")
        self._refresh()
        # Seed exactly once. A user who deletes all items must keep an empty inventory.
        if not (self.collection.metadata or {}).get("seeded"):
            for path in sorted(baseline.glob("liveminimal_*_inventory-v2.csv")):
                rows, errors = csv_rows(path.read_text(encoding="utf-8-sig"))
                if errors:
                    raise ValueError(f"Invalid baseline {path.name}: {errors[0]}")
                self.add(rows, path.name, newest=False)
            self.collection.modify(metadata={"seeded": True})

    def _refresh(self):
        records = self.collection.get(include=["metadatas"])
        pairs = sorted(zip(records["ids"], records["metadatas"]),
                       key=lambda pair: pair[1]["position"], reverse=True)
        self.items = {key: {f: meta[f] for f in INVENTORY_FIELDS} for key, meta in pairs}
        self.metadata = dict(pairs)
        self.keywords = {}
        for category in CATEGORIES:
            ids = [k for k, row in self.items.items() if row["category"] == category]
            if ids:
                self.keywords[category] = (ids, BM25Okapi([tokens(document(self.items[k])) for k in ids]))
        self.version += 1

    def snapshot(self):
        with self.lock:
            return self.version, {key: row.copy() for key, row in self.items.items()}

    def pending(self, rows):
        """Check both original identities and current edited values."""
        with self.lock:
            seen = set(self.items) | {identity(r) for r in self.items.values()}
            additions = {}
            for index, row in enumerate(rows, 1):
                item = normalize(row)
                key = identity(item)
                if key not in seen:
                    additions[key] = (index, item)
                    seen.add(key)
            return additions

    def add(self, rows, source, newest=True):
        with self.lock:
            new = self.pending(rows)
            if not new:
                return 0
            start = time.time_ns() if newest else -len(self.items)
            metadata = [dict(row, source=source, line=line, position=start-i)
                        for i, (line, row) in enumerate(new.values())]
            self.collection.add(ids=list(new), metadatas=metadata,
                                documents=[document(m) for m in metadata])
            self._refresh()
            return len(new)

    def edit(self, key, row, original):
        with self.lock:
            self._check(key, original)
            item = normalize(row)
            if identity(item) == identity(original) and item == original:
                return
            if any(k != key and identity(item) in (k, identity(other)) for k, other in self.items.items()):
                raise ValueError("An identical item already exists.")
            metadata = {**self.metadata[key], **item}
            self.collection.update(ids=[key], documents=[document(item)], metadatas=[metadata])
            self._refresh()

    def delete(self, key, original):
        with self.lock:
            self._check(key, original)
            self.collection.delete(ids=[key])
            self._refresh()

    def _check(self, key, original):
        if self.items.get(key) != original:
            raise ValueError("This record changed elsewhere. Refresh the page and try again.")
