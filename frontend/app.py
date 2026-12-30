"""Streamlit user interface for the Pharmacy Medicine Expiry Tracker."""
from datetime import date, timedelta

import pandas as pd
import streamlit as st

from api_client import ApiError, call

CATEGORIES = ["Tablet", "Capsule", "Syrup", "Injection", "Ointment", "Drops", "Other"]
STATUS_LABELS = {"expired": "Expired", "near_expiry": "Near expiry", "ok": "OK"}
COLOURS = {"Expired": "#f8d7da", "Near expiry": "#fff3cd", "OK": "#d4edda"}

st.set_page_config(page_title="Pharmacy Expiry Tracker", page_icon="💊", layout="wide")


def show_table(medicines: list[dict]):
    if not medicines:
        st.info("No medicines to show.")
        return
    frame = pd.DataFrame(medicines)
    frame["status"] = frame["status"].map(STATUS_LABELS)
    frame = frame[["name", "batch_no", "category", "manufacturer", "expiry_date",
                   "days_left", "quantity", "unit_price", "status"]]
    frame.columns = ["Medicine", "Batch", "Category", "Manufacturer", "Expiry date",
                     "Days left", "Quantity", "Unit price (₹)", "Status"]
    styled = frame.style.apply(
        lambda row: [f"background-color: {COLOURS[row['Status']]}; color: #111"] * len(row),
        axis=1,
    ).format({"Unit price (₹)": "{:.2f}"})
    st.dataframe(styled, hide_index=True, width="stretch")


def label(m: dict) -> str:
    return f"{m['name']} | batch {m['batch_no']} | exp {m['expiry_date']} | qty {m['quantity']}"


def pick(title: str, items: dict[int, dict], state_key: str) -> int:
    """Batch selector that keeps the choice and never shows an outdated label."""
    ids = list(items)
    labels = {i: label(items[i]) for i in ids}
    previous = st.session_state.get(state_key)
    # The widget key follows the labels, so changed stock or names redraw the list.
    chosen = st.selectbox(title, ids, format_func=labels.get,
                          index=ids.index(previous) if previous in ids else 0,
                          key=f"{state_key}-{hash(tuple(labels.values()))}")
    st.session_state[state_key] = chosen
    return chosen


def finish(message: str):
    """Show a success message after the page refreshes."""
    st.session_state.flash = message
    st.rerun()


def medicine_form(key: str, current: dict | None = None) -> dict | None:
    current = current or {}
    with st.form(key, clear_on_submit=False):
        left, right = st.columns(2)
        name = left.text_input("Medicine name *", current.get("name", ""), max_chars=100, key=f"{key}-name")
        batch = right.text_input("Batch number *", current.get("batch_no", ""), max_chars=40,
                                 key=f"{key}-batch")
        options = CATEGORIES.copy()
        if current.get("category") and current["category"] not in options:
            options.append(current["category"])
        category = left.selectbox("Category *", options,
                                  index=options.index(current.get("category", "Tablet")),
                                  key=f"{key}-category")
        maker = right.text_input("Manufacturer", current.get("manufacturer", ""), max_chars=100,
                                 key=f"{key}-maker")
        expiry = left.date_input(
            "Expiry date *",
            date.fromisoformat(current["expiry_date"]) if current
            else date.today() + timedelta(days=365),
            min_value=date(2000, 1, 1), max_value=date(2100, 12, 31), format="YYYY-MM-DD",
            key=f"{key}-expiry")
        quantity = right.number_input("Quantity (units) *", 0, 1_000_000,
                                      current.get("quantity", 0), key=f"{key}-quantity")
        price = left.number_input("Unit price (₹) *", 0.0, 1_000_000.0,
                                  float(current.get("unit_price", 1.0)), format="%.2f",
                                  key=f"{key}-price")
        if st.form_submit_button("Save", type="primary"):
            return {"name": name, "batch_no": batch, "category": category,
                    "manufacturer": maker, "expiry_date": expiry.isoformat(),
                    "quantity": int(quantity), "unit_price": price}
    return None


def dashboard(days: int):
    st.header("Dashboard")
    summary = call("GET", "/summary", params={"days": days})
    cols = st.columns(4)
    cols[0].metric("Batches in stock", summary["total_batches"])
    cols[1].metric("Expired", summary["expired"])
    cols[2].metric(f"Expiring in {days} days", summary["near_expiry"])
    cols[3].metric("Safe", summary["ok"])
    cols = st.columns(4)
    cols[0].metric("Units in stock", summary["total_units"])
    cols[1].metric("Value expired (₹)", f"{summary['expired_value']:,.2f}")
    cols[2].metric("Value at risk (₹)", f"{summary['near_expiry_value']:,.2f}")
    st.subheader("Safe stock")
    safe_stock = [
        medicine for medicine in call(
            "GET", "/medicines", params={"days": days, "status": "ok"}
        )
        if medicine["quantity"] > 0
    ]
    show_table(safe_stock)
    st.subheader("Expiry alerts")
    alerts = call("GET", "/alerts", params={"days": days})
    if any(a["status"] == "expired" for a in alerts):
        st.error("Expired stock is on the shelf. Remove it from sale.")
    show_table(alerts)


def inventory(days: int):
    st.header("Inventory")
    a, b, c = st.columns(3)
    search = a.text_input("Search name, batch or manufacturer")
    category = b.selectbox("Category", ["All", *CATEGORIES])
    status = c.selectbox("Status", ["All", *STATUS_LABELS],
                         format_func=lambda s: STATUS_LABELS.get(s, s))
    params = {"days": days, "search": search}
    if category != "All":
        params["category"] = category
    if status != "All":
        params["status"] = status
    medicines = call("GET", "/medicines", params=params)
    st.caption(f"{len(medicines)} batch(es)")
    show_table(medicines)


def add_medicine(days: int):
    st.header("Add medicine")
    # A new key after each successful save gives an empty form; errors keep the input.
    version = st.session_state.get("add_version", 0)
    data = medicine_form(f"add-{version}")
    if data:
        created = call("POST", "/medicines", json=data)
        st.session_state.add_version = version + 1
        finish(f"Added {created['name']} (batch {created['batch_no']}).")


def edit_medicine(days: int):
    st.header("Edit or delete")
    medicines = {m["id"]: m for m in call("GET", "/medicines")}
    if not medicines:
        st.info("Add a medicine first.")
        return
    chosen = pick("Batch", medicines, "edit_batch")
    data = medicine_form(f"edit-{chosen}", medicines[chosen])
    if data:
        call("PUT", f"/medicines/{chosen}", json=data)
        finish("Changes saved.")
    st.divider()
    sure = st.checkbox("I want to delete this batch", key=f"sure-{chosen}")
    if st.button("Delete batch", disabled=not sure):
        call("DELETE", f"/medicines/{chosen}")
        finish("Batch deleted.")


def dispense(days: int):
    st.header("Dispense / sell")
    stock = {m["id"]: m for m in call("GET", "/medicines") if m["quantity"] > 0}
    if not stock:
        st.info("No stock available.")
    else:
        chosen = pick("Batch (earliest expiry first)", stock, "dispense_batch")
        expired = stock[chosen]["status"] == "expired"
        if expired:
            st.error("This batch has expired and cannot be sold.")
        quantity = st.number_input("Units to dispense", 1, 1_000_000, 1)
        if st.button("Dispense", type="primary", disabled=expired):
            call("POST", f"/medicines/{chosen}/dispense", json={"quantity": int(quantity)})
            finish(f"Dispensed {int(quantity)} unit(s) of {stock[chosen]['name']}.")
    st.subheader("Dispensing history")
    history = call("GET", "/dispensings")
    if history:
        frame = pd.DataFrame(history)[["dispensed_at", "name", "batch_no", "quantity"]]
        frame.columns = ["Date and time", "Medicine", "Batch", "Units"]
        st.dataframe(frame, hide_index=True, width="stretch")
    else:
        st.info("Nothing dispensed yet.")


PAGES = {"Dashboard": dashboard, "Inventory": inventory, "Add medicine": add_medicine,
         "Edit or delete": edit_medicine, "Dispense / sell": dispense}

st.sidebar.title("💊 Expiry Tracker")
page = st.sidebar.radio("Go to", list(PAGES))
window = st.sidebar.slider("Near-expiry window (days)", 7, 180, 30)

if "flash" in st.session_state:
    st.success(st.session_state.pop("flash"))
try:
    PAGES[page](window)
except ApiError as error:
    st.error(str(error))
