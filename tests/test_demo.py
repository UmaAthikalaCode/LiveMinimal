"""Smoke test for the public demo, independent of the course dataset."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from streamlit.testing.v1 import AppTest

from demo_data import write_demo
from inventory_store import InventoryStore


class DemoTests(unittest.TestCase):
    def test_demo_pages(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            write_demo(root)
            with self.assertRaises(SystemExit):
                write_demo(root)
            store = InventoryStore(root / "chroma_db", root / "data/inventory")
            self.assertEqual(len(store.items), 3)
            ui = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"),
                                   default_timeout=30)
            ui.session_state.store = store
            ui.run()
            self.assertFalse(ui.exception)
            self.assertEqual(len(ui.expander), 3)
            ui.switch_page("checkout_ui.py").run()
            self.assertFalse(ui.exception)
            self.assertEqual([e.label.split("**")[1] for e in ui.expander],
                             ["2/10", "8/10", "10/10"])
