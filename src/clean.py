"""Validates synthetic invoices. Keeps good ones, logs why bad ones were rejected."""
import json, os, re
from collections import Counter
from pydantic import ValidationError
from schema import Invoice
from truth import CHARS, gstin_check_char

# Valid GST state codes (01-38 minus unused ones, plus 97 other territory, 99 centre)
VALID_STATE_CODES = {f"{i:02d}" for i in range(1, 39)} | {"97", "99"}

IN = "data/raw/synthetic.jsonl"
OUT_GOOD = "data/clean/clean.jsonl"
OUT_BAD = "data/clean/rejected.jsonl"
OUT_LOG = "outputs/cleaning_report.json"


def gstin_ok(g: str) -> bool:
    """True if the 15th character matches the checksum of the first 14."""
    return len(g) == 15 and all(c in CHARS for c in g) and gstin_check_char(g[:14]) == g[14]


def indian_group(x: float) -> str:
    """Format 1234567.5 as '12,34,567.50' (Indian digit grouping)."""
    whole, frac = f"{x:.2f}".split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:]); head = head[:-2]
        if head:
            parts.insert(0, head)
        whole = ",".join(parts + [tail])
    return f"{whole}.{frac}"


def amount_in_text(x: float, text: str) -> bool:
    """Is this amount printed in the text in any common format (commas ignored)?"""
    t = text.replace(",", "")                     # drop commas so bad grouping doesn't matter
    forms = {f"{x:.2f}", f"{x}", f"{x:.2f}".rstrip("0").rstrip("."),
             str(int(x)) if x == int(x) else f"{x}"}
    return any(f in t for f in forms)


def check(rec: dict) -> list[str]:
    """Returns a list of problems. Empty list = invoice is clean."""
    problems = []
    truth, text = rec["truth"], rec["text"]

    # Rule 1: schema
    try:
        inv = Invoice(**truth)
    except ValidationError:
        return ["schema_invalid"]          # nothing else can be trusted

    # Rules 2-3: GSTIN checksum and state code
    gstins = [g for g in (inv.seller.gstin, inv.buyer.gstin) if g]
    for g in gstins:
        if not gstin_ok(g):
            problems.append("gstin_checksum")
        if g[:2] not in VALID_STATE_CODES:
            problems.append("gstin_state_code")

    # Rule 4: quantity * rate = amount for each line
    for li in inv.line_items:
        if abs(li.quantity * li.rate - li.amount) > 0.011:
            problems.append("line_math")
            break

    # Rule 5: lines add up to subtotal
    if abs(sum(li.amount for li in inv.line_items) - inv.subtotal) > 0.011:
        problems.append("subtotal_mismatch")

    # Rule 6: CGST+SGST (equal) or IGST, never both
    has_split = inv.cgst > 0 or inv.sgst > 0
    has_igst = inv.igst > 0
    if has_split and has_igst:
        problems.append("both_taxes")
    elif has_split and abs(inv.cgst - inv.sgst) > 0.011:
        problems.append("cgst_ne_sgst")
    elif not has_split and not has_igst:
        problems.append("no_tax")

    # Rule 7: tax type must match the GSTIN states
    if inv.seller.gstin and inv.buyer.gstin:
        same_state = inv.seller.gstin[:2] == inv.buyer.gstin[:2]
        if same_state and has_igst:
            problems.append("igst_but_same_state")
        if not same_state and has_split:
            problems.append("cgst_sgst_but_diff_state")

    # Rule 8: grand total
    if abs(inv.subtotal + inv.cgst + inv.sgst + inv.igst - inv.total) > 0.011:
        problems.append("total_mismatch")

    # Rule 9: key facts must be visible in the text
    if inv.invoice_number not in text:
        problems.append("text_missing_invoice_no")
    for g in gstins:
        if g not in text:
            problems.append("text_missing_gstin")
    if not amount_in_text(inv.total, text):
        problems.append("text_missing_total")

    # Rule 10: text sanity
    if len(text) < 80:
        problems.append("text_too_short")

    return problems


if __name__ == "__main__":
    os.makedirs("data/clean", exist_ok=True)
    os.makedirs("outputs", exist_ok=True)

    # Read-only on the raw file, so it is safe while generation is still running
    rows = []
    with open(IN, encoding="utf-8") as f:
        for line in f:
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                pass                       # a half-written last line; ignore it

    reasons, kept, rejected = Counter(), [], []
    seen_ids = set()
    for rec in rows:
        if rec["id"] in seen_ids:          # skip accidental duplicates
            continue
        seen_ids.add(rec["id"])
        problems = check(rec)
        if problems:
            rejected.append({**rec, "problems": sorted(set(problems))})
            reasons.update(set(problems))  # count each reason once per invoice
        else:
            kept.append(rec)

    with open(OUT_GOOD, "w", encoding="utf-8") as f:
        for r in kept:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with open(OUT_BAD, "w", encoding="utf-8") as f:
        for r in rejected:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    total = len(kept) + len(rejected)
    report = {"total_checked": total, "kept": len(kept), "rejected": len(rejected),
              "rejection_rate_percent": round(100 * len(rejected) / total, 2) if total else 0,
              "reasons": dict(reasons.most_common())}
    with open(OUT_LOG, "w") as f:
        json.dump(report, f, indent=2)

    print(json.dumps(report, indent=2))