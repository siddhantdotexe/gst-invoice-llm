"""Asks a large LLM to turn ground-truth JSON into messy OCR-style invoice text."""
import argparse, json, os, random, time, datetime
from concurrent.futures import ThreadPoolExecutor, as_completed   # runs several API calls at once
from dotenv import load_dotenv
from google import genai
from truth import make_truth

load_dotenv()                                   # reads GEMINI_API_KEY from .env
MODEL = "gemini-3.5-flash-lite"                 # if you get "model not found", pick a current Flash model in AI Studio
client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
OUT = "data/raw/synthetic.jsonl"                # one JSON object per line

STYLES = [
    "a standard printed GST tax invoice with a table of items",
    "a small-shop thermal-printer bill, narrow, abbreviated item names",
    "a bilingual invoice with Hindi labels next to English ones (e.g. चालान संख्या, दिनांक, कुल राशि)",
    "a Hinglish invoice mixing Hindi words in English letters (e.g. 'Bill No', 'Kul Rakam', 'Tarikh')",
    "a invoice where the table columns are flattened into lines, as OCR often does",
]
NOISE = {
    "low": "Almost clean OCR, with only 1-2 tiny spacing or line-break problems.",
    "medium": "Typical OCR: some merged or split words, odd line breaks, stray symbols, misordered columns.",
    "high": "Bad OCR: many merged words, scrambled column order, garbage characters like | ~ _ , missing labels, extra header/footer junk (bank details, terms and conditions).",
}
DATE_FORMATS = ["%d/%m/%Y", "%d-%m-%Y", "%d %b %Y", "%d.%m.%y", "%B %d, %Y"]

PROMPT = """You are simulating OCR output of a scanned Indian GST invoice.

GROUND TRUTH (the invoice's real content):
{truth}

Write the raw OCR text of this invoice.
Style: {style}
Noise level: {noise}
Print the invoice date exactly as: {date}

STRICT RULES:
- Include every fact from the ground truth: names, GSTINs, invoice number, every line item, HSN, quantities, rates, amounts, subtotal, taxes and total.
- NEVER alter the digits or letters of GSTINs, invoice number, or any amount. Noise may only affect layout, spacing, labels, and extra junk text.
- Show only taxes that apply (CGST+SGST or IGST). If the buyer GSTIN is null, omit it.
- Amounts may use Indian grouping (1,23,456.00) or plain (123456.00).
- Output ONLY the invoice text. No explanations, no markdown, no code fences."""

def ask_llm(prompt: str) -> str:
    for attempt in range(5):                    # try up to 5 times instead of 3
        try:
            return client.models.generate_content(model=MODEL, contents=prompt).text.strip()
        except Exception as e:
            print(f"  API error (attempt {attempt+1}): {str(e)[:120]}")
            time.sleep(20 * (attempt + 1))      # wait 20s, 40s, 60s... so the per-minute limit can reset
    return ""


def make_one(i: int, sleep: float) -> dict:
    """Builds ONE invoice record (runs inside a worker thread)."""
    rng = random.Random(10_000 + i)                         # same seeds as before, so results are reproducible
    truth = make_truth(seed=i)
    style, noise = rng.choice(STYLES), rng.choice(list(NOISE))
    date_str = datetime.date.fromisoformat(truth["invoice_date"]).strftime(rng.choice(DATE_FORMATS))
    prompt = PROMPT.format(truth=json.dumps(truth, ensure_ascii=False, indent=1),
                           style=style, noise=NOISE[noise], date=date_str)
    text = ask_llm(prompt).replace("```", "").strip()
    time.sleep(sleep)                                       # small pause to be gentle on rate limits
    return {"id": i, "style": style, "noise": noise, "text": text, "truth": truth}

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=20)            # total invoices wanted
    ap.add_argument("--workers", type=int, default=5)       # how many calls run at once
    ap.add_argument("--sleep", type=float, default=0.5)     # pause per worker after each call
    args = ap.parse_args()

    os.makedirs("data/raw", exist_ok=True)
    done = set()                                            # ids already saved (resumable)
    if os.path.exists(OUT):
        with open(OUT, encoding="utf-8") as f:
            done = {json.loads(line)["id"] for line in f}

    todo = [i for i in range(args.n) if i not in done]
    print(f"{len(done)} already done, {len(todo)} to go")
    start = time.time()
    saved = 0
    with ThreadPoolExecutor(max_workers=args.workers) as pool, \
         open(OUT, "a", encoding="utf-8") as f:
        futures = [pool.submit(make_one, i, args.sleep) for i in todo]
        for k, fut in enumerate(as_completed(futures), 1):  # handle each result as it finishes
            rec = fut.result()
            if rec["text"]:                                 # skip failed calls
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                f.flush()                                   # save right away
                saved += 1
            if k % 10 == 0:
                print(f"{k}/{len(todo)} finished, {saved} saved, {time.time()-start:.0f}s elapsed")
    print(f"Done. {saved} new invoices in {time.time()-start:.0f}s")