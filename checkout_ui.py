"""LookGreat checkout with session-scoped LiveMinimal advice."""

from base64 import b64encode
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from html import escape
from pathlib import Path
from uuid import uuid4

import streamlit as st

from graph import Advice, evaluate_item
from ingestion import CATEGORIES

# Product inputs only. The evaluation cart and labels are never loaded here.
PRODUCTS = (
    ("Retro Matte Lipstick - Russian Red", "cosmetics", "BrandA", "Deep Blue-Red", "25.00"),
    ("Tailored Linen Blazer", "clothing", "BrandB", "Warm Beige", "112.00"),
    ("Liquid Silver Drop Earrings", "jewelry", "BrandC", "Polished Silver", "48.00"),
)
FIELDS = ("item_name", "category", "brand", "color_or_shade", "price")



def sample_cart():
    return {uuid4().hex: dict(zip(FIELDS, product)) for product in PRODUCTS}


def cart_advice(cart):
    store = st.session_state.store
    version = st.session_state.inventory_version
    # Share results only within this browser session and inventory revision.
    cache = st.session_state.setdefault("recommendations", {})
    keys = {k: (version, tuple(row[f] for f in FIELDS)) for k, row in cart.items()}
    pending = {key: cart[k] for k, key in keys.items() if key not in cache}
    with ThreadPoolExecutor(max_workers=3) as pool:
        work = {key: pool.submit(evaluate_item, store, row) for key, row in pending.items()}
        for key, future in work.items():
            try:
                cache[key] = future.result()["advice"]
            except Exception:
                # A failed retrieval must never turn into a 10/10 recommendation.
                cache[key] = Advice("Unavailable", None, "Unable to check your inventory.", None, "error")
    if version != store.version:
        st.rerun()
    st.session_state.recommendations = {key: cache[key] for key in keys.values()}
    return {k: cache[key] for k, key in keys.items()}


@st.dialog("Shopping bag")
def product_form(key=None):
    cart = st.session_state.cart
    row = cart.get(key, {})
    with st.form(f"product_{key}"):
        name = st.text_input("Item name", row.get("item_name", ""), max_chars=120)
        left, right = st.columns(2)
        cat = left.selectbox("Category", CATEGORIES, format_func=str.title,
                             index=CATEGORIES.index(row.get("category", "clothing")))
        price = right.number_input("Price ($)", min_value=0.0, step=.01, format="%.2f",
                                   value=float(row.get("price", 0)))
        brand = left.text_input("Brand", row.get("brand", ""), max_chars=60)
        shade = right.text_input("Color or shade", row.get("color_or_shade", ""), max_chars=80)
        if st.form_submit_button("Save changes" if key else "Add to bag", type="primary"):
            if not name.strip():
                st.error("Enter an item name.")
                return
            record = dict(zip(FIELDS, (name.strip(), cat, brand.strip(), shade.strip(), f"{price:.2f}")))
            if key:
                cart[key] = record
            else:
                st.session_state.cart = {uuid4().hex: record, **cart}
            st.rerun()


def remove(key):
    del st.session_state.cart[key]


def restore():
    st.session_state.cart = sample_cart()


def styles():
    assets = Path(__file__).resolve().parent / "assets"
    photos = b64encode((assets / "collection.jpg").read_bytes()).decode("ascii")
    css = (assets / "store.css").read_text()
    return css.replace("PRODUCT_PHOTOS", photos)


def score_band(score):
    if score is None:
        return "unavailable"
    if score == 10:
        return "high"
    return "low" if score <= 3 else "medium"


def product_card(key, item, advice):
    verdict, score, reason = advice.verdict, advice.score, advice.reason
    owned = advice.match.owned if advice.match else None
    badge = f"{score}/10" if score is not None else "Unavailable"
    image = next((f"photo{i}" for i, p in enumerate(PRODUCTS)
                  if (item["item_name"], item["category"], item["color_or_shade"]) == (p[0], p[1], p[3])), "")
    placeholder = "" if image else escape(item["item_name"][0].upper())
    label = " · ".join(filter(None, [item["brand"], item["category"].title()]))
    with st.container(key=f"bagrow_{key}", gap="small"):
        st.html(f"""
        <section class="product">
          <div class="thumb {image}">{placeholder}</div>
          <div class="copy"><small>{escape(label)}</small>
            <strong>{escape(item["item_name"])}</strong>{escape(item["color_or_shade"])}</div>
          <b>${Decimal(item["price"]):,.2f}</b>
        </section>""")
        details, edit, delete = st.columns([3.6, 1, 1.3], vertical_alignment="top")
        if edit.button("Edit", key=f"change_{key}", type="tertiary"):
            product_form(key)
        delete.button("Remove", key=f"remove_{key}", type="tertiary", on_click=remove, args=(key,))
        with details.expander(f"LiveMinimal　**{badge}**", key=f"match_{score_band(score)}_{key}"):
            if advice.mode == "error":
                st.text(reason)
                return
            st.html(f'<div class="explanation"><b>{verdict} · {score}/10</b><br>{escape(reason)}</div>')
            if owned:
                st.html(f'<b class="prior">Already spent ${Decimal(owned["price"]):,.2f}</b>')
                st.text(owned["item_name"])
                st.text(" · ".join(filter(None, (owned["brand"], owned["color_or_shade"], owned["category"]))))
                st.text(f"Fit: {owned['fit']}")
                if owned["notes"]:
                    st.text(owned["notes"])


def checkout():
    if "cart" not in st.session_state:
        restore()
    cart = st.session_state.cart
    st.html("""<header class="storebrand"><strong>LookGreat</strong>
        <span>CHECKOUT SIMULATOR</span></header>""")
    title, action = st.columns([3, 1], vertical_alignment="center")
    title.html(f'<div class="bagtitle">Shopping bag <span>({len(cart)})</span></div>')
    if action.button("Add item", icon=":material/add:", key="new_product", type="primary", width="stretch"):
        product_form()
    if not cart:
        st.session_state.recommendations = {}
        with st.container(key="empty"):
            st.write("Your bag is empty. Add an item or bring back the three samples.")
            st.button("Restore sample bag", on_click=restore)
        return

    with st.spinner("Checking your inventory…"):
        advice = cart_advice(cart)
    if any(a.mode == "error" for a in advice.values()):
        st.warning("Some scores are unavailable. Expand a score for details.")
        if st.button("Retry affected items"):
            cache = st.session_state.recommendations
            st.session_state.recommendations = {k: a for k, a in cache.items()
                                                if a.mode != "error"}
            st.rerun()
    total = sum(Decimal(row["price"]) for row in cart.values())
    savings = sum(Decimal(row["price"]) for k, row in cart.items() if advice[k].verdict == "Skip")
    products, summary = st.columns([1.95, 1], gap="medium")
    with summary:
        st.html(f"""
        <aside class="summary"><h3>Order summary</h3>
        <div>Items ({len(cart)}) <b>${total:,.2f}</b></div>
        <div>Delivery <b>Free</b></div>
        <div class="total">Subtotal <b>${total:,.2f}</b></div>
        <section class="savings"><strong>LiveMinimal</strong>
        <div>Potential savings <b>${savings:,.2f}</b></div>
        <div>After skips <b>${total - savings:,.2f}</b></div>
        <small>Before tax, if you remove all items marked Skip.</small></section></aside>""")
    with products:
        for key, item in cart.items():
            product_card(key, item, advice[key])


if __name__ == "__main__":
    st.html("<style>" + styles() + "</style>")
    checkout()
