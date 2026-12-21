import json
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from ingestion import (csv_rows, extract_with_model, identity, item_text,
                       normalize, read_upload, receipt_rows)
from inventory_store import InventoryStore

DATA = Path(__file__).resolve().parents[1] / "data"
BILLS = sorted((DATA / "bills").glob("*.txt"))
SAMPLE = dict(item_name="Cotton scarf", category="Clothing", brand="", color_or_shade="Blue",
              fit="fits well", price="12.30", notes="")


class ImportTests(unittest.TestCase):
    def test_mixed_and_invalid_csv(self):
        raw = ("item_name,category,brand,color_or_shade,fit,price,notes\n"
               "Scarf, Clothing ,A,Blue, Fits Well ,12.5,\n"
               "Ring,jewelry,,Red,loose,19.95,\n"
               "Blush,cosmetics,,,n/a,NaN,\n")
        rows, errors = csv_rows(raw)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["price"], "12.50")
        self.assertEqual(rows[0]["category"], "clothing")
        self.assertEqual(len(errors), 1)
        with self.assertRaises(ValueError):
            normalize(dict(SAMPLE, price="-1"))

    def test_local_bills(self):
        self.assertEqual(len(BILLS), 2)
        for file in BILLS:
            clean = item_text(file.read_text())
            self.assertNotRegex(clean, r"Market Street|Customer|Cashier|Transaction|VISA|TOTAL|Subtotal|@|Promo Code")
            rows = receipt_rows(clean)
            self.assertEqual(len(rows), 5)
            self.assertEqual({x["category"] for x in rows}, {"clothing","jewelry","cosmetics"})
            if "store1" in file.name:
                self.assertEqual(rows[3]["fit"], "tight")
                self.assertEqual(rows[0]["price"], "64.50")
                self.assertIn("relaxed", rows[0]["notes"])
            else:
                self.assertEqual(rows[3]["fit"], "loose")
                self.assertEqual(rows[1]["price"], "75.00")

    def test_pdf_text_layer(self):
        pdf = PdfWriter()
        page = pdf.add_blank_page(width=600, height=800)
        font = DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                                 NameObject("/Subtype"): NameObject("/Type1"),
                                 NameObject("/BaseFont"): NameObject("/Helvetica")})
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})})
        stream = DecodedStreamObject()
        stream.set_data(b"BT /F1 12 Tf 10 760 Td (1. Scarf $15.00) Tj 0 -20 Td (Category: Clothing) Tj ET")
        page[NameObject("/Contents")] = stream
        file = BytesIO()
        pdf.write(file)
        file.name, file.size = "sample.pdf", file.tell()
        self.assertEqual(receipt_rows(item_text(read_upload(file)))[0]["item_name"], "Scarf")

    @patch("ingestion.urlopen")
    def test_optional_model(self, send):
        response = {"choices": [{"message": {"content": json.dumps({"items": [SAMPLE]})}}]}
        send.return_value = BytesIO(json.dumps(response).encode())
        self.assertEqual(extract_with_model("Cotton scarf 12.30", "fake")[0]["price"], "12.30")
        self.assertEqual(send.call_count, 1)
        with self.assertRaises(ValueError):
            extract_with_model("Cotton scarf", "")
        self.assertEqual(send.call_count, 1)


class StoreTests(unittest.TestCase):
    def test_reopen_and_synchronize(self):
        with TemporaryDirectory() as directory:
            store = InventoryStore(directory)
            self.assertEqual(store.collection.count(), 150)
            for f in BILLS:
                rows = receipt_rows(item_text(f.read_text()))
                self.assertEqual(store.add(rows, f.name), 5)
                self.assertEqual(store.add(rows, f.name), 0)
            self.assertEqual(store.collection.count(), 160)
            original = normalize(SAMPLE)
            key = identity(original)
            self.assertEqual(store.add([original, original], "Quick Add"), 1)
            self.assertIn(key, store.keywords["clothing"][0])
            changed = dict(original, category="jewelry", item_name="Cloudstone beads")
            store.edit(key, changed, original)
            self.assertNotIn(key, store.keywords["clothing"][0])
            ids, index = store.keywords["jewelry"]
            self.assertEqual(ids[index.get_scores(["cloudstone"]).argmax()], key)
            self.assertEqual(store.add([original, changed], "repeat"), 0)
            with self.assertRaises(ValueError):
                store.delete(key, original)
            store = InventoryStore(directory)
            self.assertEqual(store.items[key], changed)
            vector = store.collection.get(ids=[key], include=["embeddings","documents"])
            self.assertEqual(len(vector["embeddings"][0]), 384)
            self.assertIn("Cloudstone", vector["documents"][0])
            store.delete(key, changed)
            self.assertNotIn(key, store.keywords["jewelry"][0])
            self.assertEqual(store.collection.get(ids=[key])["ids"], [])
            baseline_key = next(k for k, m in store.metadata.items() if m["source"].endswith(".csv"))
            store.delete(baseline_key, store.items[baseline_key])
            self.assertNotIn(baseline_key, InventoryStore(directory).items)
