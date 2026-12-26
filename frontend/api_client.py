"""HTTP client for the backend. The frontend never opens the database itself."""
import os

import requests

API_URL = os.environ.get("API_URL", "http://127.0.0.1:8000")


class ApiError(Exception):
    pass


def call(method: str, path: str, **kwargs):
    try:
        response = requests.request(method, API_URL + path, timeout=10, **kwargs)
    except requests.RequestException as exc:
        raise ApiError(f"Cannot reach the API at {API_URL}. Is the backend running?") from exc
    if response.ok:
        return response.json() if response.content else None
    try:
        detail = response.json()["detail"]
    except (ValueError, KeyError):
        detail = response.text
    if isinstance(detail, list):  # FastAPI validation errors
        detail = "; ".join(f"{e['loc'][-1]}: {e['msg']}" for e in detail)
    raise ApiError(detail)
