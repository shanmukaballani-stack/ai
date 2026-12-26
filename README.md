# Pharmacy Medicine Expiry Tracker

Tracks medicine batches, warns about expired and near-expiry stock, and blocks the sale of expired batches.

**Stack:** Python, Streamlit, FastAPI, SQLite (`pharmacy.db`), pytest, Git.

## Features
1. Medicine inventory: add, view, edit, delete (with input validation)
2. Expiry alerts with an adjustable near-expiry window
3. Search by name, batch or manufacturer; filter by category and status
4. Dashboard: batch and unit counts, value expired and at risk
5. Dispensing with history; expired batches and over-selling are refused

## Setup
```bash
python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate     # macOS / Linux
pip install -r requirements.txt
```

## Run (two terminals, both with the venv active)
```bash
uvicorn backend.main:app --reload          # API: http://127.0.0.1:8000/docs
streamlit run frontend/app.py              # UI:  http://localhost:8501
```
Optional sample data (API must be running): `python seed.py`

## Test
```bash
python -m pytest --cov=backend --cov=frontend
```

## API
| Method | Path | Purpose | Success | Errors |
|---|---|---|---|---|
| GET | /health | Health check | 200 | |
| POST | /medicines | Add a batch | 201 | 409, 422 |
| GET | /medicines | List, search, filter | 200 | 422 |
| GET | /medicines/{id} | Read one | 200 | 404 |
| PUT | /medicines/{id} | Update | 200 | 404, 409, 422 |
| DELETE | /medicines/{id} | Delete | 204 | 404, 409 |
| GET | /alerts | Expired and near-expiry stock | 200 | 422 |
| GET | /summary | Dashboard figures | 200 | 422 |
| POST | /medicines/{id}/dispense | Sell units | 201 | 404, 409, 422 |
| GET | /dispensings | Sales history | 200 | |

A batch is sellable up to and including its expiry date.
