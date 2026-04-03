from __future__ import annotations

import json
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from app.models import ChatRequest, DocumentInfo
from app.ollama_client import build_messages, get_embedding, stream_chat
from app.rag import (
    add_document,
    delete_document,
    list_documents,
    load_rules_system_prompt,
    retrieve_relevant,
    save_rules_system_prompt,
)

import ollama as _ollama

app = FastAPI(title="Ollama RAG Chatbot")

_STATIC_DIR = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=str(_STATIC_DIR)), name="static")


@app.get("/", response_class=HTMLResponse)
async def root():
    return (_STATIC_DIR / "index.html").read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# Chat
# ---------------------------------------------------------------------------

@app.post("/chat/stream")
async def chat_stream(request: ChatRequest):
    """SSE streaming chat endpoint with optional RAG augmentation."""

    system_parts: list[str] = []

    # 1. System rules from rules.md
    rules = load_rules_system_prompt()
    if rules:
        system_parts.append(rules)

    # 2. RAG context retrieval
    if request.use_rag:
        try:
            query_embedding = get_embedding(request.message, request.embed_model)
            chunks = retrieve_relevant(query_embedding, n_results=5)
            if chunks:
                context = "Relevant context from uploaded documents:\n" + "\n---\n".join(chunks)
                system_parts.append(context)
        except Exception:
            pass  # RAG failure is non-fatal; continue without context

    system_prompt = "\n\n".join(system_parts) if system_parts else None
    messages = build_messages(request.history, request.message, system_prompt)

    def event_generator():
        try:
            for text in stream_chat(request.model, messages):
                data = json.dumps({"type": "chunk", "content": text})
                yield f"data: {data}\n\n"
            yield f"data: {json.dumps({'type': 'done'})}\n\n"
        except Exception as exc:
            yield f"data: {json.dumps({'type': 'error', 'content': str(exc)})}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------

@app.get("/models")
async def list_models():
    try:
        result = _ollama.list()
        names = [m["name"] for m in result.get("models", [])]
        return {"models": names}
    except Exception as exc:
        return {"models": [], "error": str(exc)}


# ---------------------------------------------------------------------------
# Documents
# ---------------------------------------------------------------------------

_ALLOWED_EXTENSIONS = {".pdf", ".txt", ".md"}


@app.post("/documents/upload", response_model=DocumentInfo)
async def upload_document(
    file: UploadFile = File(...),
    embed_model: str = "nomic-embed-text",
):
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in _ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{suffix}'. Allowed: {', '.join(_ALLOWED_EXTENSIONS)}",
        )
    doc_type = "pdf" if suffix == ".pdf" else "rules"
    file_bytes = await file.read()
    try:
        info = add_document(file.filename or "upload", doc_type, file_bytes, embed_model)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Ingestion failed: {exc}")
    return info


@app.get("/documents", response_model=list[DocumentInfo])
async def get_documents():
    return list_documents()


@app.delete("/documents/{doc_id}")
async def remove_document(doc_id: str):
    deleted = delete_document(doc_id)
    if deleted == 0:
        raise HTTPException(status_code=404, detail="Document not found.")
    return {"deleted_chunks": deleted}


# ---------------------------------------------------------------------------
# System rules
# ---------------------------------------------------------------------------

@app.get("/rules/system")
async def get_system_rules():
    from app.rag import _RULES_PATH
    if _RULES_PATH.exists():
        return {"content": _RULES_PATH.read_text(encoding="utf-8")}
    return {"content": ""}


@app.post("/rules/system")
async def set_system_rules(payload: dict):
    content = payload.get("content", "")
    save_rules_system_prompt(content)
    return {"status": "saved"}
