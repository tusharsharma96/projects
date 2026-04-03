from typing import Literal
from pydantic import BaseModel


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    message: str
    history: list[Message] = []
    model: str = "llama3"
    embed_model: str = "nomic-embed-text"
    use_rag: bool = True


class DocumentInfo(BaseModel):
    id: str
    filename: str
    doc_type: Literal["pdf", "rules"]
    chunk_count: int
