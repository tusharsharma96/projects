from __future__ import annotations

import ollama

from app.models import Message


def build_messages(
    history: list[Message],
    user_message: str,
    system_prompt: str | None = None,
) -> list[dict]:
    messages = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.extend({"role": m.role, "content": m.content} for m in history)
    messages.append({"role": "user", "content": user_message})
    return messages


def stream_chat(model: str, messages: list[dict]):
    """Generator that yields text chunks from Ollama streaming chat."""
    stream = ollama.chat(model=model, messages=messages, stream=True)
    for chunk in stream:
        delta = chunk["message"]["content"]
        if delta:
            yield delta


def get_embedding(text: str, model: str = "nomic-embed-text") -> list[float]:
    """Return an embedding vector for the given text using Ollama."""
    response = ollama.embeddings(model=model, prompt=text)
    return response["embedding"]
