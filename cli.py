#!/usr/bin/env python3
"""
Ollama RAG Chatbot - CLI Interface

Usage:
  python cli.py                                  # Interactive chat
  python cli.py --model mistral                  # Use a specific model
  python cli.py --no-rag                         # Disable RAG retrieval
  python cli.py --ingest path/to/file.pdf        # Ingest a document and exit

Commands during chat:
  exit / quit   Exit the chatbot
  reset         Clear conversation history
  docs          List ingested documents
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import ollama


def get_rag_components():
    """Lazily import RAG components so the CLI works without them if needed."""
    from app.rag import (
        add_document,
        list_documents,
        load_rules_system_prompt,
        retrieve_relevant,
    )
    from app.ollama_client import get_embedding
    return add_document, list_documents, load_rules_system_prompt, retrieve_relevant, get_embedding


def stream_response(model: str, messages: list[dict]) -> str:
    """Stream the assistant response to stdout. Returns the full text."""
    print("\nAssistant: ", end="", flush=True)
    full_response = ""
    stream = ollama.chat(model=model, messages=messages, stream=True)
    for chunk in stream:
        delta = chunk["message"]["content"]
        if delta:
            print(delta, end="", flush=True)
            full_response += delta
    print("\n")
    return full_response


def build_messages(
    history: list[dict],
    user_message: str,
    system_prompt: str | None = None,
) -> list[dict]:
    messages = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.extend(history)
    messages.append({"role": "user", "content": user_message})
    return messages


def do_ingest(file_path: str, embed_model: str) -> None:
    """Ingest a file into the RAG vector store."""
    path = Path(file_path)
    if not path.exists():
        print(f"Error: file not found: {file_path}", file=sys.stderr)
        sys.exit(1)

    add_document, _, _, _, _ = get_rag_components()
    suffix = path.suffix.lower()
    doc_type = "pdf" if suffix == ".pdf" else "rules"
    file_bytes = path.read_bytes()

    print(f"Ingesting '{path.name}' as type '{doc_type}'…")
    try:
        info = add_document(path.name, doc_type, file_bytes, embed_model)
        print(f"Done. {info.chunk_count} chunks stored (doc_id: {info.id})")
    except Exception as exc:
        print(f"Error during ingestion: {exc}", file=sys.stderr)
        sys.exit(1)


def print_docs() -> None:
    _, list_documents, _, _, _ = get_rag_components()
    docs = list_documents()
    if not docs:
        print("No documents ingested yet.")
        return
    print(f"\n{'ID':<38} {'Type':<8} {'Chunks':<8} Filename")
    print("-" * 80)
    for d in docs:
        print(f"{d.id:<38} {d.doc_type:<8} {d.chunk_count:<8} {d.filename}")
    print()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Ollama RAG Chatbot CLI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--model", default="llama3", help="Ollama LLM model (default: llama3)")
    parser.add_argument(
        "--embed-model", default="nomic-embed-text",
        help="Ollama embedding model (default: nomic-embed-text)",
    )
    parser.add_argument("--no-rag", action="store_true", help="Disable RAG retrieval")
    parser.add_argument("--ingest", metavar="FILE", help="Ingest a file and exit")
    args = parser.parse_args()

    if args.ingest:
        do_ingest(args.ingest, args.embed_model)
        return

    use_rag = not args.no_rag

    # Show startup info
    print(f"Ollama RAG Chatbot  |  model: {args.model}  |  RAG: {'on' if use_rag else 'off'}")
    if use_rag:
        try:
            _, list_documents, _, _, _ = get_rag_components()
            docs = list_documents()
            print(f"Documents in knowledge base: {len(docs)}")
        except Exception:
            print("Warning: could not load RAG components.")
            use_rag = False
    print("Commands: 'exit', 'reset', 'docs'\n")

    conversation: list[dict] = []

    while True:
        try:
            user_input = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye!")
            sys.exit(0)

        if not user_input:
            continue

        if user_input.lower() in ("exit", "quit"):
            print("Goodbye!")
            break

        if user_input.lower() == "reset":
            conversation = []
            print("Conversation history cleared.\n")
            continue

        if user_input.lower() == "docs":
            print_docs()
            continue

        # Build system prompt
        system_parts: list[str] = []

        if use_rag:
            try:
                _, _, load_rules_system_prompt, retrieve_relevant, get_embedding = get_rag_components()
                rules = load_rules_system_prompt()
                if rules:
                    system_parts.append(rules)
                query_embedding = get_embedding(user_input, args.embed_model)
                chunks = retrieve_relevant(query_embedding, n_results=5)
                if chunks:
                    context = "Relevant context from uploaded documents:\n" + "\n---\n".join(chunks)
                    system_parts.append(context)
                    print(f"[RAG: {len(chunks)} chunk(s) retrieved]")
            except Exception as exc:
                print(f"[RAG warning: {exc}]")
        else:
            try:
                from app.rag import load_rules_system_prompt
                rules = load_rules_system_prompt()
                if rules:
                    system_parts.append(rules)
            except Exception:
                pass

        system_prompt = "\n\n".join(system_parts) if system_parts else None
        messages = build_messages(conversation, user_input, system_prompt)

        try:
            response_text = stream_response(args.model, messages)
            conversation.append({"role": "user", "content": user_input})
            conversation.append({"role": "assistant", "content": response_text})
        except ollama.ResponseError as exc:
            print(f"Ollama error: {exc}\n")
        except Exception as exc:
            print(f"Unexpected error: {exc}\n")


if __name__ == "__main__":
    main()
