"""Creates random but VALID invoice data (the 'correct answers')."""
import random, string, datetime
from schema import Invoice

CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"   # alphabet used by the GSTIN checksum

def gstin_check_char(first14: str) -> str:
    """Compute the 15th GSTIN character from the first 14 (official algorithm)."""
    total = 0
    for i, ch in enumerate(first14):
        factor = 1 if i % 2 == 0 else 2           # weights alternate 1,2,1,2...
        prod = CHARS.index(ch) * factor
        total += prod // 36 + prod % 36           # add both "digits" of the base-36 product
    return CHARS[(36 - total % 36) % 36]

def make_gstin(rng, state_code: str) -> str:
    L = string.ascii_uppercase
    # PAN = 3 letters + 1 holder-type letter + 1 letter + 4 digits + 1 letter
    pan = "".join(rng.choices(L, k=3)) + rng.choice("CPFH") + rng.choice(L) \
          + "".join(rng.choices(string.digits, k=4)) + rng.choice(L)
    first14 = state_code + pan + rng.choice("123") + "Z"   # entity digit, then fixed 'Z'
    return first14 + gstin_check_char(first14)

# state code -> (state name, some cities)
STATES = {
    "29": ("Karnataka", ["Bengaluru", "Mysuru", "Hubballi"]),
    "27": ("Maharashtra", ["Mumbai", "Pune", "Nagpur"]),
    "07": ("Delhi", ["New Delhi"]),
    "33": ("Tamil Nadu", ["Chennai", "Coimbatore"]),
    "24": ("Gujarat", ["Ahmedabad", "Surat"]),
    "36": ("Telangana", ["Hyderabad"]),
    "09": ("Uttar Pradesh", ["Lucknow", "Noida", "Kanpur"]),
    "19": ("West Bengal", ["Kolkata"]),
    "08": ("Rajasthan", ["Jaipur", "Jodhpur"]),
    "32": ("Kerala", ["Kochi", "Thiruvananthapuram"]),
}

FIRST = ["Sharma", "Rao", "Patel", "Iyer", "Gupta", "Khan", "Reddy", "Singh", "Nair",
         "Mehta", "Joshi", "Das", "Verma", "Kulkarni", "Agarwal", "Bose"]
SECOND = ["Traders", "Enterprises", "Industries", "Agencies", "Distributors",
          "Electricals", "Hardware", "Pharma", "Foods", "Stores", "& Sons", "Pvt Ltd"]

# (description, HSN, unit, (min rate, max rate), GST %)  4 items per GST slab
ITEMS = [
    ("Basmati Rice", "1006", "kg", (60, 140), 5), ("Wheat Flour", "1101", "kg", (30, 60), 5),
    ("Tea Powder", "0902", "kg", (250, 600), 5), ("Cotton Fabric", "5208", "mtr", (80, 250), 5),
    ("Butter", "0405", "kg", (400, 600), 12), ("Mobile Phone Cover", "3926", "pcs", (100, 400), 12),
    ("Umbrella", "6601", "pcs", (200, 500), 12), ("Ayurvedic Medicine", "3004", "box", (80, 400), 12),
    ("Steel Bolts", "7318", "box", (300, 900), 18), ("LED Bulb 9W", "8539", "pcs", (60, 150), 18),
    ("Copper Wire", "7408", "kg", (600, 900), 18), ("Laptop Bag", "4202", "pcs", (500, 1500), 18),
    ("Air Conditioner", "8415", "nos", (28000, 45000), 28), ("Motorcycle Tyre", "4011", "pcs", (1500, 3500), 28),
    ("Refrigerator", "8418", "nos", (18000, 35000), 28), ("Cement Bag", "2523", "bag", (320, 450), 28),
]

def make_truth(seed: int) -> dict:
    """Same seed -> same invoice, so runs are reproducible."""
    rng = random.Random(seed)
    s_code = rng.choice(list(STATES))
    same_state = rng.random() < 0.55                         # 55% intra-state sales
    b_code = s_code if same_state else rng.choice([c for c in STATES if c != s_code])

    def party(code, with_gstin):
        state, cities = STATES[code]
        return {"name": f"{rng.choice(FIRST)} {rng.choice(SECOND)}",
                "gstin": make_gstin(rng, code) if with_gstin else None,
                "address": f"{rng.randint(1, 250)}, {rng.choice(['MG Road', 'Gandhi Nagar', 'Market Street', 'Industrial Area'])}, {rng.choice(cities)}, {state}"}

    gst_rate = rng.choice([5, 12, 18, 28])                   # one GST slab per invoice
    pool = [it for it in ITEMS if it[4] == gst_rate]
    lines = []
    for desc, hsn, unit, (lo, hi), _ in rng.sample(pool, rng.randint(1, 4)):
        qty = float(rng.randint(1, 50))
        rate = round(rng.uniform(lo, hi), 2)
        lines.append({"description": desc, "hsn": hsn, "quantity": qty, "unit": unit,
                      "rate": rate, "amount": round(qty * rate, 2)})

    subtotal = round(sum(l["amount"] for l in lines), 2)
    if same_state:                                           # same state -> CGST + SGST
        cgst = sgst = round(subtotal * gst_rate / 200, 2); igst = 0.0
    else:                                                    # different state -> IGST only
        cgst = sgst = 0.0; igst = round(subtotal * gst_rate / 100, 2)

    # Dates stop at Aug 2025 so the GST slabs above were all valid
    date = datetime.date(2023, 1, 1) + datetime.timedelta(days=rng.randint(0, 972))
    yy = date.year % 100
    number = rng.choice([f"INV/{yy}-{yy+1}/{rng.randint(1, 9999):04d}",
                         f"INV-{date.year}-{rng.randint(1, 999):04d}",
                         f"{rng.choice(['GST', 'TI', 'BL'])}{rng.randint(100, 99999)}"])

    inv = Invoice(invoice_number=number, invoice_date=date.isoformat(),
                  seller=party(s_code, True), buyer=party(b_code, rng.random() < 0.85),
                  line_items=lines, subtotal=subtotal, cgst=cgst, sgst=sgst, igst=igst,
                  total=round(subtotal + cgst + sgst + igst, 2))   # Pydantic validates it
    return inv.model_dump()

if __name__ == "__main__":
    import json
    print(json.dumps(make_truth(1), indent=2, ensure_ascii=False))