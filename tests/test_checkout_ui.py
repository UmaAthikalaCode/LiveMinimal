import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from inventory_store import InventoryStore

from streamlit.testing.v1 import AppTest


class CheckoutTests(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).resolve().parents[1] / "app.py"
        self.ui = AppTest.from_file(str(path), default_timeout=30)
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.ui.session_state.store = InventoryStore(directory.name)
        self.ui.run()
        self.switch("Checkout Cart")

    def switch(self, page):
        checkout = page == "Checkout Cart"
        self.ui.switch_page("checkout_ui.py" if checkout else "inventory_ui.py").run()
        self.assertFalse(self.ui.tabs)
        self.assertFalse(self.ui.get("page_link"))
        self.assertEqual(bool(self.ui.title), not checkout)
        self.assertEqual("Shopping bag" in self.markup(), checkout)
        self.assertFalse(self.ui.exception)

    def click(self, label):
        next(b for b in self.ui.button if b.label == label).click().run()
        self.assertFalse(self.ui.exception)

    def markup(self):
        return " ".join(el.proto.body for el in self.ui.get("html") if "<style>" not in el.proto.body)

    def test_local_scores_and_totals(self):
        self.assertEqual([e.label for e in self.ui.expander],
                         [f"LiveMinimal　**{score}/10**" for score in (2, 8, 10)])
        self.assertIn('class="savings"', self.markup())
        for text in ("Skip · 2/10", "Buy · 8/10", "Buy · 10/10", "$185.00", "$160.00", "$23.00"):
            self.assertIn(text, self.markup())
        details = " ".join(el.value for el in self.ui.text)
        self.assertIn("Tailored Linen Blazer", details)
        self.assertNotIn("Source:", details)
        self.assertNotIn(".csv", details)
        self.click("Remove")
        self.assertIn("$0.00", self.markup())
        self.assertNotIn("Skip ·", self.markup())

    def test_add_edit_and_switch(self):
        self.click("Add item")
        self.click("Add to bag")
        self.assertTrue(self.ui.error)
        self.ui.text_input[0].set_value("Tailored Linen Blazer")
        self.ui.text_input[2].set_value("Warm Beige")
        self.ui.number_input[0].set_value(10.15)
        self.click("Add to bag")
        self.assertIn("$195.15", self.markup())
        self.assertEqual(self.markup().count("Buy · 8/10"), 2)
        self.click("Edit")
        self.ui.selectbox[0].set_value("jewelry")
        self.click("Save changes")
        self.assertEqual(self.markup().count("Buy · 8/10"), 1)
        self.switch("Inventory Manager")
        self.assertEqual(len(self.ui.session_state.inventory), 150)
        self.switch("Checkout Cart")
        self.assertEqual(len(self.ui.expander), 4)

    def test_empty_and_restore(self):
        for _ in range(3):
            self.click("Remove")
        self.assertFalse(self.ui.session_state.cart)
        self.click("Restore sample bag")
        self.assertEqual(len(self.ui.session_state.cart), 3)

    def test_only_score_affected_items(self):
        from unittest.mock import patch
        with patch.dict("os.environ", {"OPENROUTER_API_KEY": "fake"}), \
                patch("graph.request_score") as request:
            self.ui.run()
            self.assertFalse(self.ui.toggle)
            self.assertNotIn("OpenRouter", self.markup())
            original = self.ui.session_state.recommendations.copy()
            self.click("Edit")
            self.ui.number_input[0].set_value(33.00)
            self.click("Save changes")
            current = self.ui.session_state.recommendations
            self.assertEqual(len(original.keys() & current.keys()), 2)
            self.click("Remove")
            self.assertEqual(len(self.ui.session_state.recommendations), 2)
            request.assert_not_called()
