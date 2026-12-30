"""Load sample medicines through the API. Start the backend first."""
from datetime import date, timedelta

from frontend.api_client import ApiError, call

# name, batch, category, manufacturer, days to expiry, quantity, price
SAMPLES = [
    ("Paracetamol 500mg", "PCM-2401", "Tablet", "Cipla", 420, 200, 1.50),
    ("Long-expiry Demo Tablet", "DEMO-2099-01", "Tablet", "Demo Pharma",
     (date(2099, 12, 31) - date.today()).days, 1, 1.00),
    ("Amoxicillin 250mg", "AMX-1187", "Capsule", "Sun Pharma", 18, 60, 6.00),
    ("Cough Syrup 100ml", "CS-0932", "Syrup", "Dabur", -12, 14, 95.00),
    ("Insulin Glargine", "INS-5520", "Injection", "Biocon", 9, 8, 480.00),
    ("Cetirizine 10mg", "CTZ-3310", "Tablet", "Dr. Reddy's", 210, 150, 2.00),
    ("Ciprofloxacin Eye Drops", "CIP-7741", "Drops", "Cipla", -3, 6, 32.00),
    ("Diclofenac Gel 30g", "DCL-2209", "Ointment", "Novartis", 75, 25, 68.00),
    ("ORS Sachet", "ORS-4415", "Other", "FDC", 27, 120, 21.00),
]

if __name__ == "__main__":
    for name, batch, category, maker, days, quantity, price in SAMPLES:
        try:
            call("POST", "/medicines", json={
                "name": name, "batch_no": batch, "category": category,
                "manufacturer": maker, "quantity": quantity, "unit_price": price,
                "expiry_date": (date.today() + timedelta(days=days)).isoformat()})
            print("added", name)
        except ApiError as error:
            print("skipped", name, "-", error)
