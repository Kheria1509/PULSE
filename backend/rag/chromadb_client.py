"""
PULSE — ChromaDB Client
Three collections: session_memory, patient_history, medical_kb

Embedding model: BAAI/bge-small-en-v1.5
  - 133 MB, 512 dimensions
  - Significantly better retrieval than MiniLM for medical/clinical text
  - Trained specifically for retrieval (not just similarity)
  - Fast on CPU (i3-compatible)
  - Upgrade path: BAAI/bge-base-en-v1.5 (438MB) or PubMedBERT when RAM allows
"""

import os
import chromadb
from chromadb.config import Settings
from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction
from dotenv import load_dotenv

load_dotenv()

CHROMA_PERSIST_DIR  = os.getenv("CHROMA_PERSIST_DIR", "./chroma_data")
EMBEDDING_MODEL     = os.getenv("EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5")

_client     = None
_embed_fn   = None

def get_embedding_fn():
    """Lazy-load embedding model — downloaded once, cached locally by sentence-transformers."""
    global _embed_fn
    if _embed_fn is None:
        print(f"[ChromaDB] Loading embedding model: {EMBEDDING_MODEL}")
        _embed_fn = SentenceTransformerEmbeddingFunction(
            model_name=EMBEDDING_MODEL,
            device="cpu",          # i3 CPU — no GPU needed
            normalize_embeddings=True,  # required for cosine similarity
        )
    return _embed_fn

def get_chroma_client():
    global _client
    if _client is None:
        _client = chromadb.PersistentClient(
            path=CHROMA_PERSIST_DIR,
            settings=Settings(anonymized_telemetry=False)
        )
    return _client

def _safe_get_collection(name: str):
    client = get_chroma_client()
    try:
        return client.get_or_create_collection(
            name,
            embedding_function=get_embedding_fn(),
            metadata={"hnsw:space": "cosine"}
        )
    except ValueError as e:
        if "Embedding function conflict" in str(e):
            print(f"[ChromaDB] Embedding conflict for '{name}'. Deleting and recreating collection...")
            client.delete_collection(name)
            return client.get_or_create_collection(
                name,
                embedding_function=get_embedding_fn(),
                metadata={"hnsw:space": "cosine"}
            )
        raise e

def get_session_memory():
    return _safe_get_collection("session_memory")

def get_patient_history():
    return _safe_get_collection("patient_history")

def get_medical_kb():
    return _safe_get_collection("medical_kb")


def store_session_turn(session_id, patient_id, role, content, turn_index):
    col = get_session_memory()
    col.upsert(
        ids=[f"{session_id}__turn_{turn_index}_{role}"],
        documents=[content],
        metadatas=[{"session_id": session_id, "patient_id": patient_id, "role": role, "turn_index": turn_index}]
    )

def retrieve_session_context(session_id, query, n_results=5):
    try:
        results = get_session_memory().query(
            query_texts=[query], n_results=n_results,
            where={"session_id": session_id}
        )
        return results.get("documents", [[]])[0]
    except Exception:
        return []

def retrieve_patient_history(patient_id, query, n_results=5):
    try:
        results = get_patient_history().query(
            query_texts=[query], n_results=n_results,
            where={"patient_id": patient_id}
        )
        docs = results.get("documents", [[]])[0]
        metas = results.get("metadatas", [[]])[0]
        return [{"content": d, "metadata": m} for d, m in zip(docs, metas)]
    except Exception:
        return []

def retrieve_medical_kb(query, n_results=5):
    try:
        results = get_medical_kb().query(query_texts=[query], n_results=n_results)
        docs = results.get("documents", [[]])[0]
        metas = results.get("metadatas", [[]])[0]
        return [{"content": d, "metadata": m} for d, m in zip(docs, metas)]
    except Exception:
        return []
