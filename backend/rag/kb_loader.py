"""
PULSE — Medical KB Loader (reads from pre-downloaded data/ files)
Run AFTER data_downloader.py has completed.

Usage:  python rag/kb_loader.py
"""

import os, sys, json, csv, time, re
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from rag.chromadb_client import get_medical_kb

KB       = get_medical_kb()
DATA_DIR = Path(__file__).parent.parent.parent / "data"


# ── Helper: batch upsert into ChromaDB ─────────────────────────────────────
def batch_upsert(docs, ids, metas, label="", batch=200):
    if not docs:
        print(f"  [{label}] No documents to upsert — skipping")
        return
    total = len(docs)
    for i in range(0, total, batch):
        KB.upsert(
            documents=docs[i:i+batch],
            ids=ids[i:i+batch],
            metadatas=metas[i:i+batch],
        )
        done = min(i + batch, total)
        pct  = int(done / total * 30)
        print(f"\r  [{label}] [{'#'*pct}{'.'*(30-pct)}] {done:,}/{total:,}", end="", flush=True)
    print()


# ════════════════════════════════════════════════════════════════════════════
# 1. ICD-10-CM 2025  — 74,260 codes
# ════════════════════════════════════════════════════════════════════════════
def load_icd10():
    f = DATA_DIR / "icd10" / "icd10cm_codes_2025.txt"
    if not f.exists():
        print("[ICD-10] File not found — run data_downloader.py first")
        return

    lines = f.read_text(encoding="utf-8", errors="ignore").splitlines()
    docs, ids, metas = [], [], []
    for line in lines:
        parts = line.strip().split(None, 1)
        if len(parts) != 2:
            continue
        code, desc = parts
        docs.append(f"ICD-10 code {code}: {desc}")
        ids.append(f"icd10_{code}")
        metas.append({"source": "icd10", "code": code, "type": "diagnosis_code"})

    print(f"[ICD-10] {len(docs):,} codes  -> ChromaDB ...")
    batch_upsert(docs, ids, metas, "ICD-10")
    print(f"[ICD-10] Done")


# ════════════════════════════════════════════════════════════════════════════
# 2. Synthea CSV — patients + conditions + medications + allergies
# ════════════════════════════════════════════════════════════════════════════
def load_synthea():
    syn_dir = DATA_DIR / "synthea_patients"

    # --- patients.csv ---
    pf = syn_dir / "patients.csv"
    if pf.exists():
        docs, ids, metas = [], [], []
        seen = set()
        with open(pf, encoding="utf-8", errors="ignore") as fh:
            for row in csv.DictReader(fh):
                pid = (row.get("Id") or row.get("id") or "")[:8]
                if not pid or pid in seen:
                    continue
                seen.add(pid)
                fname    = row.get("FIRST","")
                lname    = row.get("LAST","")
                bdate    = row.get("BIRTHDATE","")
                gender   = row.get("GENDER","")
                race     = row.get("RACE","")
                city     = row.get("CITY","")
                state    = row.get("STATE","")
                marital  = row.get("MARITAL","")
                ethnicity= row.get("ETHNICITY","")
                docs.append(
                    f"Synthea patient {fname} {lname} (ID:{pid}). "
                    f"DOB:{bdate}, Gender:{gender}, Race:{race}, "
                    f"Ethnicity:{ethnicity}. Location:{city},{state}. "
                    f"Marital:{marital}. Synthetic demographic record."
                )
                ids.append(f"syn_pat_{pid}")
                metas.append({"source":"synthea","type":"patient",
                              "patient_id":pid,"gender":gender,"city":city})
        print(f"[Synthea/patients]  {len(docs):,} records -> ChromaDB ...")
        batch_upsert(docs, ids, metas, "Patients")
        print(f"[Synthea/patients]  Done")

    # --- conditions.csv ---
    cf = syn_dir / "conditions.csv"
    if cf.exists():
        docs, ids, metas = [], [], []
        seen = set()
        with open(cf, encoding="utf-8", errors="ignore") as fh:
            for i, row in enumerate(csv.DictReader(fh)):
                pid  = (row.get("PATIENT") or "")[:8]
                code = row.get("CODE","")
                desc = row.get("DESCRIPTION","")
                uid  = f"syn_cond_{pid}_{code}_{i}"
                if uid in seen or not desc:
                    continue
                seen.add(uid)
                start = row.get("START","")
                docs.append(
                    f"Synthea condition: Patient {pid} diagnosed with "
                    f"{desc} (ICD/SNOMED:{code}) on {start}."
                )
                ids.append(uid)
                metas.append({"source":"synthea","type":"condition",
                              "patient_id":pid,"code":code,"description":desc})
        print(f"[Synthea/conditions] {len(docs):,} records -> ChromaDB ...")
        batch_upsert(docs, ids, metas, "Conditions")
        print(f"[Synthea/conditions] Done")

    # --- medications.csv ---
    mf = syn_dir / "medications.csv"
    if mf.exists():
        docs, ids, metas = [], [], []
        seen = set()
        with open(mf, encoding="utf-8", errors="ignore") as fh:
            for i, row in enumerate(csv.DictReader(fh)):
                pid   = (row.get("PATIENT") or "")[:8]
                code  = row.get("CODE","")
                desc  = row.get("DESCRIPTION","")
                uid   = f"syn_med_{pid}_{code}_{i}"
                if uid in seen or not desc:
                    continue
                seen.add(uid)
                reason = row.get("REASONDESCRIPTION","")
                docs.append(
                    f"Synthea medication: Patient {pid} prescribed "
                    f"{desc} (RxNorm:{code}). Reason: {reason}."
                )
                ids.append(uid)
                metas.append({"source":"synthea","type":"medication",
                              "patient_id":pid,"code":code,"description":desc})
        print(f"[Synthea/medications] {len(docs):,} records -> ChromaDB ...")
        batch_upsert(docs, ids, metas, "Medications")
        print(f"[Synthea/medications] Done")

    # --- allergies.csv ---
    af = syn_dir / "allergies.csv"
    if af.exists():
        docs, ids, metas = [], [], []
        seen = set()
        with open(af, encoding="utf-8", errors="ignore") as fh:
            for i, row in enumerate(csv.DictReader(fh)):
                pid   = (row.get("PATIENT") or "")[:8]
                desc  = row.get("DESCRIPTION","")
                uid   = f"syn_alg_{pid}_{i}"
                if uid in seen or not desc:
                    continue
                seen.add(uid)
                docs.append(
                    f"Synthea allergy: Patient {pid} has allergy to {desc}."
                )
                ids.append(uid)
                metas.append({"source":"synthea","type":"allergy",
                              "patient_id":pid,"description":desc})
        print(f"[Synthea/allergies]  {len(docs):,} records -> ChromaDB ...")
        batch_upsert(docs, ids, metas, "Allergies")
        print(f"[Synthea/allergies]  Done")


# ════════════════════════════════════════════════════════════════════════════
# 3. RxNorm JSON — 4,110 real drug entries
# ════════════════════════════════════════════════════════════════════════════
def load_rxnorm():
    f = DATA_DIR / "rxnorm" / "rxnorm_drugs.json"
    if not f.exists():
        print("[RxNorm] File not found — run data_downloader.py first")
        return

    entries = json.loads(f.read_text(encoding="utf-8"))
    docs, ids, metas = [], [], []
    seen = set()
    for e in entries:
        uid = f"rx_{e['generic']}_{e['rxcui']}_{e['tty']}"
        if uid in seen:
            continue
        seen.add(uid)
        docs.append(
            f"Drug: {e['name']} (RxCUI:{e['rxcui']}, type:{e['tty']}). "
            f"Generic name: {e['generic']}."
        )
        ids.append(uid)
        metas.append({"source":"rxnorm","rxcui":e['rxcui'],
                      "drug_name":e['name'],"generic":e['generic'],
                      "tty":e['tty'],"type":"medication"})

    print(f"[RxNorm] {len(docs):,} drug entries -> ChromaDB ...")
    batch_upsert(docs, ids, metas, "RxNorm")
    print(f"[RxNorm] Done")


# ════════════════════════════════════════════════════════════════════════════
# 4. NICE Guidelines — 10 real guideline text files
# ════════════════════════════════════════════════════════════════════════════
def load_nice():
    nice_dir = DATA_DIR / "nice_guidelines"
    files    = list(nice_dir.glob("*.txt"))
    if not files:
        print("[NICE] No files found — run data_downloader.py first")
        return

    docs, ids, metas = [], [], []
    for fp in sorted(files):
        gid  = fp.stem
        text = fp.read_text(encoding="utf-8", errors="ignore")
        # Split into ~500-char chunks for better retrieval granularity
        lines  = [l.strip() for l in text.splitlines() if len(l.strip()) > 30]
        chunks = []
        buf    = ""
        for line in lines:
            buf += line + " "
            if len(buf) > 500:
                chunks.append(buf.strip())
                buf = ""
        if buf.strip():
            chunks.append(buf.strip())

        for i, chunk in enumerate(chunks):
            uid = f"nice_{gid}_c{i}"
            docs.append(f"NICE {gid}: {chunk}")
            ids.append(uid)
            metas.append({"source":"nice","guideline":gid,"chunk":i,"type":"clinical_guideline"})

    print(f"[NICE] {len(docs):,} chunks from {len(files)} guidelines -> ChromaDB ...")
    batch_upsert(docs, ids, metas, "NICE")
    print(f"[NICE] Done")


# ════════════════════════════════════════════════════════════════════════════
# 5. SNOMED CT -> ICD-10-CM Mapping (Official NLM Release)
# ════════════════════════════════════════════════════════════════════════════
def load_snomed():
    snomed_dir = DATA_DIR / "snomed"
    tsv_file = snomed_dir / "snomed_map.tsv"
    
    if not tsv_file.exists():
        print("[SNOMED] snomed_map.tsv not found — check Downloads folder.")
        return

    print(f"[SNOMED] Parsing real NLM SNOMED mapping TSV...")
    docs, ids, metas = [], [], []
    seen_concepts = set()
    
    # We will limit to first 10,000 unique concepts for reasonable load times on local CPU
    # Can be removed for full production (139,000 concepts)
    LIMIT = 10000 
    
    with open(tsv_file, encoding="utf-8", errors="ignore") as f:
        reader = csv.DictReader(f, delimiter="\t")
        for row in reader:
            if row.get("active") != "1":
                continue
                
            concept_id = row.get("referencedComponentId")
            concept_name = row.get("referencedComponentName")
            icd_target = row.get("mapTarget")
            icd_name = row.get("mapTargetName")
            
            if not concept_id or not concept_name or concept_id in seen_concepts:
                continue
                
            seen_concepts.add(concept_id)
            
            # Create rich embedding document linking the clinical concept to its billing code
            doc = f"SNOMED Concept: {concept_name} (ID: {concept_id}). Maps to ICD-10: {icd_target} - {icd_name}."
            
            docs.append(doc)
            ids.append(f"snomed_{concept_id}")
            metas.append({
                "source": "snomed_icd10_map",
                "concept_id": concept_id,
                "concept_name": concept_name,
                "icd10_target": icd_target,
                "type": "clinical_concept"
            })
            
            if len(seen_concepts) >= LIMIT:
                print(f"[SNOMED] Reached limit of {LIMIT} concepts for this run.")
                break

    print(f"[SNOMED] {len(docs):,} mapped concepts -> ChromaDB ...")
    batch_upsert(docs, ids, metas, "SNOMED")
    print(f"[SNOMED] Done")


# ════════════════════════════════════════════════════════════════════════════
# Main
# ════════════════════════════════════════════════════════════════════════════
if __name__ == "__main__":
    print("=" * 60)
    print("PULSE — Medical KB Loader")
    print("=" * 60)

    # Fast loaders first
    load_snomed()
    print()
    load_nice()
    print()
    load_rxnorm()
    print()

    # Large loaders
    load_icd10()
    print()
    load_synthea()
    print()

    total = KB.count()
    print("=" * 60)
    print(f"medical_kb total documents: {total:,}")
    print("KB ready. Start the backend.")
    print("=" * 60)
