"""LiveMinimal · Inventory Manager."""

from base64 import b64encode
import csv
from decimal import Decimal
import os
from pathlib import Path
from dotenv import dotenv_values

import streamlit as st

from ingestion import (
    CATEGORIES, FIT_VALUES, INVENTORY_FIELDS, csv_rows, digest, extract_with_model,
    item_text, read_upload, receipt_rows,
)

ICONS = ("checkroom", "diamond", "brush")
PAGE_SIZE = 6


def finish(message):
    st.session_state.notice = message
    st.rerun()


def item_form(item_id=None):
    items = st.session_state.inventory
    row = items.get(item_id, {})
    st.caption("Changes are saved on this device.")
    with st.form(f"item_{item_id}"):
        name = st.text_input("Item name", row.get("item_name", ""), max_chars=120)
        left, right = st.columns(2)
        category = left.selectbox("Category", CATEGORIES, format_func=str.title,
                                  index=CATEGORIES.index(row.get("category", "clothing")))
        price = right.number_input("Price ($)", min_value=0.0, step=0.01,
                                   value=float(row.get("price", 0)), format="%.2f")
        brand = left.text_input("Brand", row.get("brand", ""))
        shade = right.text_input("Color or shade", row.get("color_or_shade", ""))
        fit = st.radio("Fit", FIT_VALUES, horizontal=True,
                       index=FIT_VALUES.index(row.get("fit", "n/a")))
        notes = st.text_area("Notes", row.get("notes", ""), height=85)
        if st.form_submit_button("Save changes" if item_id else "Add item", type="primary"):
            if not name.strip():
                st.error("Enter an item name.")
                return
            record = dict(item_name=name.strip(), category=category, brand=brand.strip(),
                          color_or_shade=shade.strip(), fit=fit, price=f"{price:.2f}",
                          notes=notes.strip())
            store = st.session_state.store
            try:
                if item_id:
                    store.edit(item_id, record, row)
                elif not store.add([record], "Quick Add"):
                    st.warning("This exact item is already in your inventory.")
                    return
            except ValueError as error:
                st.error(str(error))
                return
            finish("Changes saved." if item_id else f"Item added to {category}.")


@st.dialog("Quick Add")
def quick_add():
    item_form()


@st.dialog("Edit item")
def edit(item_id):
    item_form(item_id)


@st.dialog("Remove item?")
def confirm_delete(item_id):
    items = st.session_state.inventory
    st.text(items[item_id]["item_name"])
    st.caption("This permanently removes the item from your local inventory.")
    left, right = st.columns(2)
    if left.button("Cancel", width="stretch"):
        st.rerun()
    if right.button("Delete item", type="primary", width="stretch"):
        try:
            st.session_state.store.delete(item_id, items[item_id])
        except ValueError as error:
            st.error(str(error))
            return
        finish("Item removed.")


def review_import(rows, source, token, errors):
    store = st.session_state.store
    if errors:
        st.error("Fix the invalid rows in your file before importing.")
        for error in errors[:5]:
            st.text(error)
    if not rows:
        st.info("No valid items to import.")
        return
    st.caption("Review each record before saving. Verify fit and price. Identical records are skipped.")
    edited = st.data_editor(
        rows, hide_index=True, key=f"review_{token}",
        column_config={
            "category": st.column_config.SelectboxColumn(options=list(CATEGORIES), required=True),
            "fit": st.column_config.SelectboxColumn(options=list(FIT_VALUES), required=True),
        },
    )
    count = len(store.pending(edited))
    st.write(f"{len(rows)} rows · {len(rows)-count} potential duplicates · {len(errors)} invalid")
    if st.button(f"Import {count} items", disabled=bool(errors) or count == 0,
                 type="primary", key="commit_" + token):
        with st.spinner("Saving and indexing locally…"):
            saved = store.add(edited, source)
        finish(f"Imported {saved} items.")


def bill_preview(text, token):
    cleaned = item_text(text)
    try:
        rows = receipt_rows(cleaned)
    except ValueError:
        rows = []
    if rows:
        st.caption("Recognized receipt format · Parsed locally")
        return rows, token

    st.info("Unrecognized receipt. Review the item text below and remove any personal details.")
    reviewed = st.text_area("Only this text would be sent to OpenRouter", cleaned,
                            height=180, key="outbound_" + token)
    key = os.getenv("OPENROUTER_API_KEY") or dotenv_values(
        Path(__file__).with_name(".env")).get("OPENROUTER_API_KEY")
    if not key:
        st.caption("Optional AI extraction needs OPENROUTER_API_KEY in the local .env file.")
        return [], token
    request_id = digest(token + reviewed)
    if st.button("Send reviewed text to OpenRouter for extraction", disabled=not reviewed.strip()):
        with st.spinner("Extracting items…"):
            st.session_state.extraction = (request_id, extract_with_model(reviewed, key))
    previous, result = st.session_state.get("extraction", (None, []))
    return (result if request_id == previous else []), request_id


@st.dialog("Import inventory", width="large")
def upload():
    kind = st.radio("File type", ["Inventory CSV", "Purchase bill"], horizontal=True)
    is_csv = kind == "Inventory CSV"
    if is_csv:
        st.caption("Required columns · " + ", ".join(INVENTORY_FIELDS))
    file = st.file_uploader("Single or mixed categories" if is_csv else "Receipt or online order",
                            type=["csv"] if is_csv else ["txt", "pdf"])
    if file is None:
        return
    try:
        text = read_upload(file)
        token = digest(kind + text)
        errors = []
        if is_csv:
            rows, errors = csv_rows(text)
        else:
            st.code(text[:3000], language=None)
            rows, token = bill_preview(text, token)
            if not rows:
                return
        review_import(rows, Path(file.name).name, token, errors)
    except (UnicodeDecodeError, csv.Error):
        st.error("Check the file format and save text as UTF-8.")
    except ValueError as exc:
        st.error(str(exc))


def drawer(category, icon, rows, owned, filtered):
    count = f"{owned} item" if owned == 1 else f"{owned} items"
    label = f"{category.title()}　·　{count}"
    with st.expander(label, icon=f":material/{icon}:",
                     expanded=filtered and bool(rows),
                     key=f"group_{category}_{filtered}_{bool(rows)}"):
        if filtered and rows:
            st.caption(f"Showing {len(rows)} of {owned}")
        if not rows:
            st.caption("No items here.")
            return
        pages = (len(rows) + PAGE_SIZE - 1) // PAGE_SIZE
        page = 1
        if pages > 1:
            page = st.selectbox("Page", range(1, pages + 1), key=f"page_{category}_{pages}",
                                format_func=lambda n: f"Page {n} of {pages}", width=165,
                                label_visibility="collapsed")
        start = (page - 1) * PAGE_SIZE
        for item_id, row in list(rows.items())[start:start + PAGE_SIZE]:
            info, fit, price, change, remove = st.columns(
                [4, 1.6, 1.6, 1, 1], vertical_alignment="center")
            info.text(row["item_name"], help=row["notes"] or None)
            info.text(" · ".join(filter(None, (row["brand"], row["color_or_shade"]))))
            status = row["fit"]
            color = {"tight": "orange", "loose": "orange", "fits well": "green"}.get(status, "gray")
            fit.badge(status, color=color)
            price.text(f"${Decimal(row['price']):,.2f}")
            if change.button("Edit", help="Edit item", key="edit_"+item_id, type="tertiary"):
                edit(item_id)
            if remove.button("Delete", help="Delete item", key="delete_"+item_id, type="tertiary"):
                confirm_delete(item_id)


@st.cache_data
def background():
    image = Path(__file__).resolve().parent / "assets" / "garden.jpg"
    return b64encode(image.read_bytes()).decode("ascii")


def inventory_styles():
    st.html("""<style>
    [data-testid="stApp"] {
        background: #c9d0b1 url("data:image/jpeg;base64,IMAGE") center / cover no-repeat;
    }
    [data-testid="stHeader"] {background:transparent}
    .stMainBlockContainer {
        --surface:#fffef7;
        --ink:#102219;
        color:var(--ink);
        width:min(88%, 54rem);
        margin:clamp(4.5rem, 12vh, 10rem) auto 4rem 6vw;
        padding:clamp(2rem, 3.8vw, 3.5rem);
        background:transparent;
    }
    /* Keep controls legible over the photograph in either theme. */
    .stMainBlockContainer :is([data-testid="stTextInput"], [data-testid="stSelectbox"],
                              button[kind="secondary"], .stExpander details) {
        -webkit-backdrop-filter:blur(10px);
        backdrop-filter:blur(10px);
    }
    .stMainBlockContainer :is(p, summary, input, button, [data-testid="stText"],
        [data-testid="stText"] *, [data-testid="stIconMaterial"], [data-baseweb="select"] *,
        [data-testid="stBadge"], [data-testid="stBadge"] *) {
        color:var(--ink) !important;
    }
    .stMainBlockContainer input {
        -webkit-text-fill-color:var(--ink); caret-color:var(--ink);
    }
    .stMainBlockContainer input::placeholder {
        color:#354438 !important; -webkit-text-fill-color:#354438; opacity:1;
    }
    .stMainBlockContainer button[kind="primary"],
    .stMainBlockContainer button[kind="primary"] * {color:#fff !important}
    .stMainBlockContainer :is(summary,button[kind="tertiary"]):hover {
        background:rgba(255,255,255,.34);
    }
    .stMainBlockContainer h1 {
        color:#06472c !important;
        text-shadow:0 1px 3px #fffdec, 0 0 16px #fffdeccc;
        font:400 clamp(3rem, 5.2vw, 4.35rem)/1.12 Georgia,serif;
        letter-spacing:-.05em; padding:0;
    }
    .stMainBlockContainer .brand-tagline {
        color:#073c27; font:italic 500 1.3rem/1.4 Georgia,serif;
        text-shadow:0 1px 3px #fffdec,0 0 10px #fffdec;
        margin-top:-.65rem;
    }
    .stMainBlockContainer [data-testid="stHorizontalBlock"]:has(h1) {
        margin-bottom:1.25rem;
    }
    .stMainBlockContainer :is([data-testid="stTextInput"], [data-testid="stSelectbox"]) {
        background:rgba(255,254,247,.65) !important;
        border-radius:12px;
    }
    .stMainBlockContainer :is([data-testid="stTextInput"], [data-testid="stSelectbox"]) :is(div,input,span) {
        background-color:transparent !important;
        color:var(--ink) !important;
        border-radius:12px;
    }
    .stMainBlockContainer button[kind="secondary"] {
        background:color-mix(in srgb, var(--surface) 65%, transparent);
        border:1px solid #ffffff65; border-radius:14px; min-height:3rem;
    }
    button[kind="primary"] {background:#245642;border-color:#245642;color:white;
        border-radius:14px;min-height:3rem}
    button[kind="primary"]:hover {background:#193f31;border-color:#193f31}
    .stExpander details {
        border:1px solid #ffffff55; border-radius:16px;
        margin-top:.4rem;
        background:color-mix(in srgb, var(--surface) 45%, transparent);
    }
    .stExpander details[open] {background:color-mix(in srgb, var(--surface) 75%, transparent)}
    .stExpander summary {min-height:4.4rem;padding-inline:1.35rem}
    .stExpander summary p {font-size:1.1rem;font-weight:500}
    @media (max-width:850px) {
        .stMainBlockContainer {margin:12vh auto 3rem;width:92%;padding:1.4rem}
        .stMainBlockContainer h1 {font-size:clamp(2.6rem,9vw,3rem)}
        .stExpander summary {min-height:3.8rem;padding-inline:.8rem}
        [data-testid="stApp"] {background-position:65% center}
    }
    </style>""".replace("IMAGE", background()))


def inventory_manager():
    items = st.session_state.inventory
    title, add, file = st.columns([4, 1.4, 1.3], vertical_alignment="center")
    title.title("LiveMinimal", anchor=False)
    title.html('<div class="brand-tagline">Buy less. Live more.</div>')
    if add.button("Quick Add", type="primary", icon=":material/add:", width="stretch"):
        quick_add()
    if file.button("Upload", icon=":material/upload:", width="stretch"):
        upload()
    search, filters = st.columns([3, 1])
    query = search.text_input("Search inventory", icon=":material/search:",
                              placeholder="Search item, brand, color or notes…",
                              label_visibility="collapsed").strip().casefold()
    fit = filters.selectbox("Fit", ["All fits", *FIT_VALUES], label_visibility="collapsed")
    visible = {k: r for k, r in items.items() if (fit == "All fits" or r["fit"] == fit)
               and query in " ".join(r.values()).casefold()}
    for category, icon in zip(CATEGORIES, ICONS):
        owned = sum(row["category"] == category for row in items.values())
        matches = {k: r for k, r in visible.items() if r["category"] == category}
        drawer(category, icon, matches, owned, bool(query) or fit != "All fits")


if __name__ == "__main__":
    inventory_styles()
    inventory_manager()
