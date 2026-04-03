from __future__ import annotations

import io
import uuid
from pathlib import Path

import chromadb
import pypdf

from app.models import DocumentInfo
from app.ollama_client import get_embedding

_CHROMA_PATH = Path(__file__).parent.parent / "data" / "chroma"
_RULES_PATH = Path(__file__).parent.parent / "data" / "rules.md"

_client: chromadb.PersistentClient | None = None
_collection: chromadb.Collection | None = None


def _get_collection() -> chromadb.Collection:
    global _client, _collection
    if _collection is None:
        _CHROMA_PATH.mkdir(parents=True, exist_ok=True)
        _client = chromadb.PersistentClient(path=str(_CHROMA_PATH))
        _collection = _client.get_or_create_collection(
            name="documents",
            metadata={"hnsw:space": "cosine"},
        )
    return _collection


def chunk_text(text: str, chunk_size: int = 500, overlap: int = 50) -> list[str]:
    """Split text into overlapping chunks."""
    text = text.strip()
    if not text:
        return []
    chunks = []
    start = 0
    while start < len(text):
        end = start + chunk_size
        chunks.append(text[start:end])
        start += chunk_size - overlap
    return chunks


def parse_pdf(file_bytes: bytes) -> str:
    """Extract all text from a PDF given its raw bytes."""
    reader = pypdf.PdfReader(io.BytesIO(file_bytes))
    pages = [page.extract_text() or "" for page in reader.pages]
    return "\n".join(pages)


def add_document(
    filename: str,
    doc_type: str,
    file_bytes: bytes,
    embed_model: str = "nomic-embed-text",
) -> DocumentInfo:
    """Parse, chunk, embed, and store a document. Returns DocumentInfo."""
    if filename.lower().endswith(".pdf"):
        text = parse_pdf(file_bytes)
    else:
        text = file_bytes.decode("utf-8", errors="replace")

    chunks = chunk_text(text)
    if not chunks:
        raise ValueError("Document produced no text content.")

    doc_id = str(uuid.uuid4())
    collection = _get_collection()

    embeddings = [get_embedding(chunk, embed_model) for chunk in chunks]
    ids = [f"{doc_id}_{i}" for i in range(len(chunks))]
    metadatas = [
        {"doc_id": doc_id, "filename": filename, "doc_type": doc_type, "chunk_index": i}
        for i in range(len(chunks))
    ]

    collection.add(
        ids=ids,
        embeddings=embeddings,
        documents=chunks,
        metadatas=metadatas,
    )

    return DocumentInfo(
        id=doc_id,
        filename=filename,
        doc_type=doc_type,
        chunk_count=len(chunks),
    )


def retrieve_relevant(
    query_embedding: list[float],
    n_results: int = 5,
) -> list[str]:
    """Return the top-k most relevant text chunks for a query embedding."""
    collection = _get_collection()
    count = collection.count()
    if count == 0:
        return []

    results = collection.query(
        query_embeddings=[query_embedding],
        n_results=min(n_results, count),
        include=["documents"],
    )
    docs = results.get("documents", [[]])[0]
    return [d for d in docs if d]


def list_documents() -> list[DocumentInfo]:
    """Return a deduplicated list of all ingested documents."""
    collection = _get_collection()
    if collection.count() == 0:
        return []

    results = collection.get(include=["metadatas"])
    seen: dict[str, DocumentInfo] = {}
    for meta in results.get("metadatas", []):
        doc_id = meta["doc_id"]
        if doc_id not in seen:
            seen[doc_id] = DocumentInfo(
                id=doc_id,
                filename=meta["filename"],
                doc_type=meta["doc_type"],
                chunk_count=0,
            )
        seen[doc_id].chunk_count += 1
    return list(seen.values())


def delete_document(doc_id: str) -> int:
    """Delete all chunks for a given doc_id. Returns count deleted."""
    collection = _get_collection()
    results = collection.get(where={"doc_id": doc_id}, include=[])
    ids = results.get("ids", [])
    if ids:
        collection.delete(ids=ids)
    return len(ids)


def load_rules_system_prompt() -> str | None:
    """Read data/rules.md and return its content, or None if empty/missing."""
    if not _RULES_PATH.exists():
        return None
    content = _RULES_PATH.read_text(encoding="utf-8").strip()
    # Strip comment-only lines (markdown comments <!-- ... -->)
    lines = [line for line in content.splitlines() if not line.strip().startswith("<!--")]
    cleaned = "\n".join(lines).strip()
    return cleaned if cleaned else None


def save_rules_system_prompt(content: str) -> None:
    """Save content to data/rules.md."""
    _RULES_PATH.parent.mkdir(parents=True, exist_ok=True)
    _RULES_PATH.write_text(content, encoding="utf-8")
