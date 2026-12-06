"""Schema for Indian GST invoice extraction. Every other step uses this file."""
import re                                   # regular expressions, for pattern checks
from pydantic import BaseModel, Field, field_validator

# GSTIN pattern: 2 digits, 5 letters, 4 digits, 1 letter, 1 alphanumeric, 'Z', 1 alphanumeric
GSTIN_PATTERN = re.compile(r"^\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")


class Party(BaseModel):
    """A seller or buyer."""
    name: str                               # company or person name (required)
    gstin: str | None = None                # buyer may be unregistered, so optional
    address: str | None = None              # free-text address, optional

    @field_validator("gstin")
    @classmethod
    def check_gstin_format(cls, v):
        # Only check the SHAPE here. The checksum test comes in Step 4.
        if v is not None and not GSTIN_PATTERN.match(v):
            raise ValueError(f"Bad GSTIN format: {v}")
        return v


class LineItem(BaseModel):
    """One row of the invoice table."""
    description: str                        # product or service name
    hsn: str | None = None                  # HSN/SAC code kept as text (leading zeros matter)
    quantity: float                         # how many units
    unit: str | None = None                 # e.g. "pcs", "kg", "nos"
    rate: float                             # price per unit before tax
    amount: float                           # quantity * rate (taxable value of this row)


class Invoice(BaseModel):
    """The full structured invoice. This is what the model must output."""
    invoice_number: str
    invoice_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")   # YYYY-MM-DD only
    seller: Party
    buyer: Party
    line_items: list[LineItem] = Field(min_length=1)            # at least one row
    subtotal: float                         # sum of all line item amounts (before tax)
    cgst: float = 0.0                       # tax amounts in rupees; 0 if not applicable
    sgst: float = 0.0
    igst: float = 0.0
    total: float                            # final payable amount


# ---- Quick self-test: runs only when you execute this file directly ----
if __name__ == "__main__":
    good = {
        "invoice_number": "INV-2024-0042",
        "invoice_date": "2024-03-15",
        "seller": {"name": "Sharma Traders", "gstin": "29ABCDE1234F1Z5"},
        "buyer": {"name": "Rao Enterprises"},
        "line_items": [
            {"description": "Steel bolts", "hsn": "7318", "quantity": 10,
             "unit": "box", "rate": 500, "amount": 5000},
            {"description": "Hex nuts", "hsn": "7318", "quantity": 2,
             "unit": "box", "rate": 1500, "amount": 3000},
        ],
        "subtotal": 8000, "cgst": 720, "sgst": 720, "igst": 0, "total": 9440,
    }
    inv = Invoice(**good)                   # Pydantic checks everything here
    print("GOOD invoice accepted:", inv.invoice_number)

    bad = dict(good, invoice_date="15/03/2024")   # wrong date style
    try:
        Invoice(**bad)
    except Exception as e:
        print("BAD invoice rejected, as expected:")
        print(e)

    # Save the blueprint as a JSON file, useful later for constrained decoding
    import json
    with open("outputs/invoice_schema.json", "w") as f:
        json.dump(Invoice.model_json_schema(), f, indent=2)
    print("Saved outputs/invoice_schema.json")