"""Deliberately breaks good invoices to prove the validator catches each type of error."""
import json, copy
from clean import check

rec = json.loads(open("data/clean/clean.jsonl", encoding="utf-8").readline())
print("Original problems:", check(rec))           # expect []

def broken(edit):
    r = copy.deepcopy(rec); edit(r); return check(r)

print("Bad GSTIN checksum:", broken(lambda r: r["truth"]["seller"].update(
    gstin=r["truth"]["seller"]["gstin"][:-1] + ("A" if r["truth"]["seller"]["gstin"][-1] != "A" else "B"))))
print("Wrong subtotal:    ", broken(lambda r: r["truth"].update(subtotal=r["truth"]["subtotal"] + 5)))
print("Wrong total:       ", broken(lambda r: r["truth"].update(total=r["truth"]["total"] + 1)))
print("Both taxes:        ", broken(lambda r: r["truth"].update(igst=100.0)))
print("Missing from text: ", broken(lambda r: r.update(text="short")))

print("CGST and IGST both:", broken(lambda r: r["truth"].update(cgst=50.0, sgst=50.0, igst=50.0,
      total=round(r["truth"]["subtotal"] + 150.0, 2))))   # total kept consistent on purpose