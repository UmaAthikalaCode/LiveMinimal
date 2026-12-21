import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from inventory_store import InventoryStore

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]


class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.ui = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30)
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.ui.session_state.store = InventoryStore(directory.name)
        self.ui.run()
        self.assertFalse(self.ui.exception)

    def click(self, label):
        next(b for b in self.ui.button if b.label == label).click().run()
        self.assertFalse(self.ui.exception)

    def test_search_and_preview(self):
        ui = self.ui
        ui.text_input[0].set_value("Tailored Linen Blazer").run()
        self.assertEqual(sum(b.label == "Edit" for b in ui.button), 1)
        self.assertIn("50 items", ui.expander[0].label)
        self.click("Upload")
        sample = next((ROOT / "data/inventory").glob("*clothing*.csv"))
        ui.get("file_uploader")[0].upload(sample.name, sample.read_bytes(), "text/csv").run()
        self.assertFalse(ui.exception)
        self.assertTrue(any("50 potential duplicates" in m.value for m in ui.markdown))
        self.assertEqual(len(ui.session_state.inventory), 150)

    def test_receipt_preview(self):
        ui = self.ui
        self.click("Upload")
        ui.radio[0].set_value("Purchase bill").run()
        ui.get("file_uploader")[0].upload("receipt.txt", b"Example receipt", "text/plain").run()
        self.assertEqual(ui.code[0].value, "Example receipt")
        self.assertEqual(len(ui.session_state.inventory), 150)

    def test_session_changes(self):
        ui = self.ui
        self.assertFalse(ui.metric)
        initial = [e.label for e in ui.expander]
        self.assertEqual(initial, [f"{name}　·　50 items" for name in ("Clothing", "Jewelry", "Cosmetics")])
        self.click("Quick Add")
        next(t for t in ui.text_input if t.label == "Item name").set_value("Test scarf")
        ui.number_input[0].set_value(12.50)
        self.click("Add item")
        self.assertIn("51 items", ui.expander[0].label)
        self.click("Edit")
        ui.number_input[0].set_value(20.0)
        self.click("Save changes")
        self.assertEqual(next(iter(ui.session_state.inventory.values()))["price"], "20.00")
        self.click("Delete")
        self.assertEqual(len(ui.session_state.inventory), 151)
        self.click("Delete item")
        self.assertEqual([e.label for e in ui.expander], initial)

    def test_import_updates_checkout(self):
        ui = self.ui
        checkout = AppTest.from_file(str(ROOT / "app.py"), default_timeout=15)
        checkout.session_state.store = ui.session_state.store
        checkout.run().switch_page("checkout_ui.py").run()
        self.assertIn("10/10", checkout.expander[2].label)
        self.click("Upload")
        data = (b"item_name,category,brand,color_or_shade,fit,price,notes\n"
                b"Liquid Silver Drop Earrings,jewelry,,Polished Silver,n/a,49.00,\n")
        ui.get("file_uploader")[0].upload("new.csv", data, "text/csv").run()
        self.click("Import 1 items")
        self.assertEqual(len(ui.session_state.inventory), 151)
        checkout.run()
        self.assertIn("2/10", checkout.expander[2].label)

    def test_sample_bill_import(self):
        self.click("Upload")
        self.ui.radio[0].set_value("Purchase bill").run()
        path = next((ROOT / "data/bills").glob("*store1*.txt"))
        self.ui.get("file_uploader")[0].upload(path.name, path.read_bytes(), "text/plain").run()
        self.click("Import 5 items")
        self.assertEqual(len(self.ui.session_state.inventory), 155)
