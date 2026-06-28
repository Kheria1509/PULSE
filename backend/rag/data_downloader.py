"""
PULSE — Medical Data Downloader
Downloads all real medical datasets to data/ folder.
Run ONCE: python rag/data_downloader.py
Then run: python rag/kb_loader.py  (reads from those files, loads into ChromaDB)
"""

import ssl, json, time, zipfile, io, csv
import urllib.request, urllib.parse
from pathlib import Path

# ── Setup ──────────────────────────────────────────────────────────────────────
BASE   = Path(__file__).parent.parent.parent / "data"   # PULSE/data/
ICD_DIR    = BASE / "icd10"
SYN_DIR    = BASE / "synthea_patients"
RXNORM_DIR = BASE / "rxnorm"
NICE_DIR   = BASE / "nice_guidelines"

for d in [ICD_DIR, SYN_DIR, RXNORM_DIR, NICE_DIR]:
    d.mkdir(parents=True, exist_ok=True)

# SSL context: bypass corporate proxy cert issues
CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE

def get(url, timeout=60):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    return urllib.request.urlopen(req, context=CTX, timeout=timeout).read()

def bar(label, done, total):
    pct = int(done / total * 40)
    print(f"\r  [{label}] [{'#'*pct}{'.'*(40-pct)}] {done}/{total}", end="", flush=True)


# ══════════════════════════════════════════════════════════════════════════════
# 1. ICD-10-CM 2025  (CMS.gov — free, no login)
# ══════════════════════════════════════════════════════════════════════════════
def download_icd10():
    out = ICD_DIR / "icd10cm_codes_2025.txt"
    if out.exists():
        lines = out.read_text(encoding="utf-8", errors="ignore").splitlines()
        print(f"[ICD-10] Already exists: {out.name} ({len(lines):,} codes) — skipping")
        return

    print("[ICD-10] Downloading from CMS.gov ...")
    url = "https://www.cms.gov/files/zip/2025-code-descriptions-tabular-order.zip"
    try:
        data = get(url, timeout=90)
        zf   = zipfile.ZipFile(io.BytesIO(data))
        for name in zf.namelist():
            if name.lower().endswith(".txt") or name.lower().endswith(".csv"):
                dest = ICD_DIR / Path(name).name
                dest.write_bytes(zf.read(name))
                lines = dest.read_text(encoding="utf-8", errors="ignore").splitlines()
                print(f"  Saved: {dest.name}  ({len(lines):,} lines)")
        print("[ICD-10] Done")
    except Exception as e:
        print(f"[ICD-10] FAILED: {e}")


# ══════════════════════════════════════════════════════════════════════════════
# 2. Synthea Nov-2021 CSV (GitHub — synthetic patients, no PHI)
# ══════════════════════════════════════════════════════════════════════════════
SYNTHEA_FILES = [
    "patients.csv",
    "conditions.csv",
    "medications.csv",
    "allergies.csv",
    "procedures.csv",
    "observations.csv",
]

def download_synthea():
    # Check if already complete
    have = [f for f in SYNTHEA_FILES if (SYN_DIR / f).exists()]
    if len(have) == len(SYNTHEA_FILES):
        print(f"[Synthea] All {len(SYNTHEA_FILES)} CSV files already exist — skipping")
        return

    print("[Synthea] Downloading synthea_sample_data_csv_nov2021.zip from GitHub ...")
    url = "https://github.com/synthetichealth/synthea-sample-data/blob/main/downloads/synthea_sample_data_csv_nov2021.zip?raw=true"
    try:
        data = get(url, timeout=180)
        print(f"  Downloaded {len(data)//1024:,} KB")
        zf   = zipfile.ZipFile(io.BytesIO(data))
        for name in zf.namelist():
            fname = Path(name).name
            if fname in SYNTHEA_FILES:
                dest = SYN_DIR / fname
                dest.write_bytes(zf.read(name))
                lines = dest.read_text(encoding="utf-8", errors="ignore").splitlines()
                print(f"  Saved: {fname}  ({len(lines):,} rows)")
        print("[Synthea] Done")
    except Exception as e:
        print(f"[Synthea] FAILED: {e}")


# ══════════════════════════════════════════════════════════════════════════════
# 3. RxNorm — NLM public REST API (no key needed)
#    Downloads drug info for 100 common medications and saves to JSON
# ══════════════════════════════════════════════════════════════════════════════
DRUGS = [
    # Cardiovascular
    "aspirin","warfarin","clopidogrel","atorvastatin","simvastatin","lisinopril",
    "ramipril","amlodipine","bisoprolol","metoprolol","carvedilol","furosemide",
    "spironolactone","digoxin","amiodarone","losartan","candesartan","valsartan",
    "nitroglycerin","isosorbide",
    # Diabetes
    "metformin","insulin","glibenclamide","glipizide","sitagliptin","dapagliflozin",
    "empagliflozin","liraglutide","pioglitazone",
    # Respiratory
    "salbutamol","albuterol","ipratropium","tiotropium","fluticasone","budesonide",
    "montelukast","prednisolone","dexamethasone","theophylline",
    # Pain / Neuro
    "paracetamol","ibuprofen","naproxen","codeine","tramadol","morphine","fentanyl",
    "gabapentin","pregabalin","amitriptyline","sumatriptan","topiramate",
    # Psychiatry
    "sertraline","fluoxetine","citalopram","escitalopram","venlafaxine","mirtazapine",
    "diazepam","lorazepam","zopiclone","quetiapine","olanzapine","risperidone",
    # Antibiotics
    "amoxicillin","amoxicillin-clavulanate","azithromycin","doxycycline","ciprofloxacin",
    "metronidazole","trimethoprim","nitrofurantoin","cefalexin","flucloxacillin",
    "clarithromycin","co-amoxiclav",
    # GI / Endocrine
    "omeprazole","lansoprazole","pantoprazole","ranitidine","ondansetron","metoclopramide",
    "levothyroxine","carbimazole","hydrocortisone",
    # Other
    "cetirizine","loratadine","fexofenadine","iron","folic acid","vitamin d",
]

RXNORM_BASE = "https://rxnav.nlm.nih.gov/REST"

def download_rxnorm():
    out = RXNORM_DIR / "rxnorm_drugs.json"
    if out.exists():
        existing = json.loads(out.read_text())
        print(f"[RxNorm] Already exists: {len(existing):,} drug entries — skipping")
        return

    print(f"[RxNorm] Fetching {len(DRUGS)} drugs from NLM API ...")
    all_entries = []
    seen = set()

    for i, drug in enumerate(DRUGS):
        bar("RxNorm", i + 1, len(DRUGS))
        try:
            url  = f"{RXNORM_BASE}/drugs.json?name={urllib.parse.quote(drug)}"
            resp = json.loads(get(url, timeout=15))
            groups = resp.get("drugGroup", {}).get("conceptGroup", [])
            for grp in groups:
                tty = grp.get("tty", "")
                for concept in grp.get("conceptProperties", []):
                    rxcui = concept.get("rxcui", "")
                    name  = concept.get("name", drug)
                    uid   = f"{drug}_{rxcui}_{tty}"
                    if uid in seen:
                        continue
                    seen.add(uid)
                    all_entries.append({
                        "generic": drug, "rxcui": rxcui,
                        "name": name, "tty": tty
                    })
        except Exception:
            # Save fallback minimal entry
            uid = f"fb_{drug}"
            if uid not in seen:
                seen.add(uid)
                all_entries.append({"generic": drug, "rxcui": "", "name": drug, "tty": "fallback"})
        time.sleep(0.12)

    out.write_text(json.dumps(all_entries, indent=2), encoding="utf-8")
    print(f"\n[RxNorm] Saved {len(all_entries):,} entries -> {out.name}")


# ══════════════════════════════════════════════════════════════════════════════
# 4. NICE Guidelines — scrape text from nice.org.uk public pages
# ══════════════════════════════════════════════════════════════════════════════
NICE_PAGES = [
    # ── Chest / Cardiac ───────────────────────────────────────────────────────
    ("CG95",   "https://www.nice.org.uk/guidance/cg95",   "Chest pain of recent onset (assessment & diagnosis)"),
    ("NG193",  "https://www.nice.org.uk/guidance/ng193",  "Acute coronary syndromes — NSTEMI and STEMI (2020)"),
    ("NG235",  "https://www.nice.org.uk/guidance/ng235",  "Hypertension in adults (2023)"),

    # ── Neurology / Head ──────────────────────────────────────────────────────
    ("CG150",  "https://www.nice.org.uk/guidance/cg150",  "Headaches in over 12s — diagnosis and management"),
    ("NG232",  "https://www.nice.org.uk/guidance/ng232",  "Head injury assessment and early management (May 2023 — replaces CG176)"),

    # ── Respiratory ───────────────────────────────────────────────────────────
    ("NG226",  "https://www.nice.org.uk/guidance/ng226",  "Chronic breathlessness in adults"),
    ("NG17",   "https://www.nice.org.uk/guidance/ng17",   "Asthma — diagnosis and monitoring (2021 update)"),
    ("NG185",  "https://www.nice.org.uk/guidance/ng185",  "COVID-19 rapid guideline: managing COVID-19"),

    # ── Sepsis / Infection ────────────────────────────────────────────────────
    ("NG253",  "https://www.nice.org.uk/guidance/ng253",  "Sepsis in adults aged 16 and over (Jan 2024 — replaces NG89/NG51)"),
    ("NG51",   "https://www.nice.org.uk/guidance/ng51",   "Sepsis — recognition, diagnosis and early management (archived PDF still live)"),

    # ── Paediatrics ───────────────────────────────────────────────────────────
    ("NG143",  "https://www.nice.org.uk/guidance/ng143",  "Fever in under 5s — assessment and initial management (2019 — replaces CG61)"),

    # ── Renal ─────────────────────────────────────────────────────────────────
    ("CG192",  "https://www.nice.org.uk/guidance/cg192",  "Acute kidney injury — prevention, detection and management"),

    # ── Cancer / General ──────────────────────────────────────────────────────
    ("NG12",   "https://www.nice.org.uk/guidance/ng12",   "Suspected cancer — recognition and referral (updated 2023)"),

    # ── Chronic Conditions ────────────────────────────────────────────────────
    ("NG87",   "https://www.nice.org.uk/guidance/ng87",   "Type 2 diabetes in adults — management (2022 update)"),
    ("NG222",  "https://www.nice.org.uk/guidance/ng222",  "Depression in adults — treatment and management (2022)"),
]

def scrape_nice_page(url):
    """Fetch NICE page and extract meaningful text paragraphs."""
    import re
    try:
        raw = get(url, timeout=30).decode("utf-8", errors="ignore")
        # Strip HTML tags
        text = re.sub(r"<script[^>]*>.*?</script>", "", raw, flags=re.S)
        text = re.sub(r"<style[^>]*>.*?</style>",  "", text, flags=re.S)
        text = re.sub(r"<[^>]+>", " ", text)
        text = re.sub(r"&nbsp;", " ", text)
        text = re.sub(r"&amp;",  "&", text)
        text = re.sub(r"&lt;",   "<", text)
        text = re.sub(r"&gt;",   ">", text)
        text = re.sub(r"\s{3,}", "\n\n", text)
        # Keep paragraphs with 20+ chars
        paras = [p.strip() for p in text.split("\n") if len(p.strip()) >= 20]
        return "\n\n".join(paras[:300])   # top 300 meaningful paragraphs
    except Exception as e:
        return f"[Scrape failed: {e}]"

def download_nice():
    print("[NICE] Scraping guideline pages from nice.org.uk ...")
    for i, (gid, url, title) in enumerate(NICE_PAGES):
        out = NICE_DIR / f"{gid}.txt"
        if out.exists():
            print(f"  {gid}: already saved — skip")
            continue
        print(f"  [{i+1}/{len(NICE_PAGES)}] {gid}: {title} ...")
        text = scrape_nice_page(url)
        header = f"NICE Guidance {gid}: {title}\nSource: {url}\n\n"
        out.write_text(header + text, encoding="utf-8")
        size = out.stat().st_size // 1024
        print(f"    Saved {out.name} ({size} KB)")
        time.sleep(1.0)   # polite crawl delay
    print("[NICE] Done")


# ══════════════════════════════════════════════════════════════════════════════
# Main
# ══════════════════════════════════════════════════════════════════════════════
if __name__ == "__main__":
    print("=" * 60)
    print("PULSE — Medical Data Downloader")
    print(f"Saving to: {BASE}")
    print("=" * 60)

    download_icd10()
    print()
    download_synthea()
    print()
    download_rxnorm()
    print()
    download_nice()
    print()

    # Final summary
    print("=" * 60)
    print("DOWNLOAD SUMMARY")
    print("=" * 60)
    for folder in [ICD_DIR, SYN_DIR, RXNORM_DIR, NICE_DIR]:
        files = list(folder.glob("*.*"))
        total_kb = sum(f.stat().st_size for f in files) // 1024
        print(f"  {folder.name:20s}: {len(files)} files  ({total_kb:,} KB)")
    print()
    print("All done. Now run:  python rag/kb_loader.py")
    print("=" * 60)
