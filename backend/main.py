"""FastAPI backend. The only part of the application that touches the database."""
import sqlite3
from contextlib import asynccontextmanager
from datetime import date

from fastapi import FastAPI, HTTPException, Query, Response

from .database import get_connection, init_db
from .schemas import DispenseIn, Dispensing, Medicine, MedicineIn, Status, Summary

DEFAULT_WINDOW = 30
FIELDS = ("name", "batch_no", "category", "manufacturer",
          "expiry_date", "quantity", "unit_price")


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="Pharmacy Medicine Expiry Tracker API", version="1.0.0",
              lifespan=lifespan)


def to_medicine(row: sqlite3.Row, window: int = DEFAULT_WINDOW) -> Medicine:
    """Add the derived days_left and status. Stock is sellable on its expiry date."""
    days_left = (date.fromisoformat(row["expiry_date"]) - date.today()).days
    if days_left < 0:
        status = "expired"
    elif days_left <= window:
        status = "near_expiry"
    else:
        status = "ok"
    return Medicine(**dict(row), days_left=days_left, status=status)


def find_row(conn: sqlite3.Connection, medicine_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM medicines WHERE id = ?", (medicine_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Medicine not found")
    return row


def values_of(item: MedicineIn) -> list:
    data = item.model_dump(mode="json")
    return [data[field] for field in FIELDS]


def all_medicines(window: int) -> list[Medicine]:
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM medicines ORDER BY expiry_date, name").fetchall()
    return [to_medicine(row, window) for row in rows]


Window = Query(DEFAULT_WINDOW, ge=1, le=365, description="Near-expiry window in days")
MedicineId = int


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/medicines", response_model=Medicine, status_code=201)
def create_medicine(item: MedicineIn):
    sql = (f"INSERT INTO medicines ({', '.join(FIELDS)}) "
           f"VALUES ({', '.join('?' * len(FIELDS))})")
    try:
        with get_connection() as conn:
            new_id = conn.execute(sql, values_of(item)).lastrowid
            return to_medicine(find_row(conn, new_id))
    except sqlite3.IntegrityError:
        raise HTTPException(409, "This medicine and batch number already exist")


@app.get("/medicines", response_model=list[Medicine])
def list_medicines(search: str = "", category: str = "",
                   status: Status | None = None, days: int = Window):
    term = search.strip().lower()
    return [
        m for m in all_medicines(days)
        if (not term or term in m.name.lower() or term in m.batch_no.lower()
            or term in m.manufacturer.lower())
        and (not category or m.category.lower() == category.lower())
        and (status is None or m.status == status)
    ]


@app.get("/medicines/{medicine_id}", response_model=Medicine)
def get_medicine(medicine_id: MedicineId):
    with get_connection() as conn:
        return to_medicine(find_row(conn, medicine_id))


@app.put("/medicines/{medicine_id}", response_model=Medicine)
def update_medicine(medicine_id: MedicineId, item: MedicineIn):
    sql = f"UPDATE medicines SET {', '.join(f + ' = ?' for f in FIELDS)} WHERE id = ?"
    try:
        with get_connection() as conn:
            find_row(conn, medicine_id)
            conn.execute(sql, [*values_of(item), medicine_id])
            return to_medicine(find_row(conn, medicine_id))
    except sqlite3.IntegrityError:
        raise HTTPException(409, "This medicine and batch number already exist")


@app.delete("/medicines/{medicine_id}", status_code=204)
def delete_medicine(medicine_id: MedicineId):
    try:
        with get_connection() as conn:
            find_row(conn, medicine_id)
            conn.execute("DELETE FROM medicines WHERE id = ?", (medicine_id,))
    except sqlite3.IntegrityError:
        raise HTTPException(409, "Cannot delete: this batch has dispensing history")
    return Response(status_code=204)


@app.get("/alerts", response_model=list[Medicine])
def expiry_alerts(days: int = Window):
    """Batches still in stock that are expired or expire within the window."""
    return [m for m in all_medicines(days) if m.status != "ok" and m.quantity > 0]


@app.get("/summary", response_model=Summary)
def summary(days: int = Window):
    stock = [m for m in all_medicines(days) if m.quantity > 0]
    groups = {s: [m for m in stock if m.status == s]
              for s in ("expired", "near_expiry", "ok")}

    def value(items):
        return round(sum(m.quantity * m.unit_price for m in items), 2)

    return Summary(
        total_batches=len(stock),
        total_units=sum(m.quantity for m in stock),
        expired=len(groups["expired"]),
        near_expiry=len(groups["near_expiry"]),
        ok=len(groups["ok"]),
        expired_value=value(groups["expired"]),
        near_expiry_value=value(groups["near_expiry"]),
    )


@app.post("/medicines/{medicine_id}/dispense", response_model=Dispensing, status_code=201)
def dispense(medicine_id: MedicineId, sale: DispenseIn):
    with get_connection() as conn:
        row = find_row(conn, medicine_id)
        if to_medicine(row).status == "expired":
            raise HTTPException(409, "Sale blocked: this batch has expired")
        # One conditional UPDATE, so two sales cannot both take the last units.
        updated = conn.execute(
            "UPDATE medicines SET quantity = quantity - ? WHERE id = ? AND quantity >= ?",
            (sale.quantity, medicine_id, sale.quantity),
        ).rowcount
        if not updated:
            raise HTTPException(409, "Not enough stock")
        new_id = conn.execute(
            "INSERT INTO dispensings (medicine_id, quantity) VALUES (?, ?)",
            (medicine_id, sale.quantity),
        ).lastrowid
        record = conn.execute(
            "SELECT d.*, m.name, m.batch_no FROM dispensings d "
            "JOIN medicines m ON m.id = d.medicine_id WHERE d.id = ?", (new_id,)
        ).fetchone()
        return Dispensing(**dict(record))


@app.get("/dispensings", response_model=list[Dispensing])
def list_dispensings():
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT d.*, m.name, m.batch_no FROM dispensings d "
            "JOIN medicines m ON m.id = d.medicine_id ORDER BY d.id DESC"
        ).fetchall()
    return [Dispensing(**dict(row)) for row in rows]
