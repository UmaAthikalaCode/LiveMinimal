"""LiveMinimal navigation and shared session state."""

from pathlib import Path

import streamlit as st

from inventory_store import InventoryStore


@st.cache_resource(show_spinner="Preparing your local inventory…")
def shared_store():
    return InventoryStore(Path(__file__).resolve().parent / "chroma_db")


@st.fragment(run_every=0.8)
def watch_inventory():
    if st.session_state.store.version != st.session_state.inventory_version:
        st.rerun()


def main():
    st.set_page_config(layout="wide")
    home = st.Page("inventory_ui.py", title="Inventory Manager", icon=":material/spa:", default=True)
    cart = st.Page("checkout_ui.py", title="Checkout Cart", icon=":material/shopping_bag:",
                   url_path="checkout")
    current = st.navigation([home, cart], position="hidden")
    if "store" not in st.session_state:
        st.session_state.store = shared_store()
    version, inventory = st.session_state.store.snapshot()
    st.session_state.inventory = inventory
    st.session_state.inventory_version = version
    if current.url_path == cart.url_path:
        watch_inventory()
    if "notice" in st.session_state:
        st.toast(st.session_state.pop("notice"), icon=":material/check_circle:")

    current.run()


if __name__ == "__main__":
    main()
