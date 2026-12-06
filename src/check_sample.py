"""Quick sanity check: did the LLM keep the key facts intact in the messy text?"""
import json

bad = 0
rows = [json.loads(l) for l in open("data/raw/synthetic.jsonl", encoding="utf-8")]
for r in rows:
    t, truth = r["text"], r["truth"]
    problems = []
    if truth["invoice_number"] not in t:                     # invoice number must appear exactly
        problems.append("invoice_number")
    if truth["seller"]["gstin"] not in t:                    # seller GSTIN must appear exactly
        problems.append("seller_gstin")
    g = truth["buyer"]["gstin"]
    if g and g not in t:                                     # buyer GSTIN only if one exists
        problems.append("buyer_gstin")
    if problems:
        bad += 1
        print(f"id {r['id']} ({r['noise']}): missing {problems}")

print(f"{bad} of {len(rows)} invoices had a problem")

# Print one noisy example to read by eye
ex = next(r for r in rows if r["noise"] == "high")
print("\n--- HIGH NOISE EXAMPLE ---\n", ex["text"])
print("\n--- ITS TRUTH ---\n", json.dumps(ex["truth"], indent=1, ensure_ascii=False)[:800])