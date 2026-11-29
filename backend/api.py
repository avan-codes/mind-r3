"""
mind-r3 RAG - FastAPI REST layer.

Connects the existing modular RAG pipeline (src.config, src.data_loader,
src.embedding, src.vector_store, src.retriever, src.search) to a REST API.

Endpoints:
    GET  /health          - service health
    GET  /status          - vector index status
    POST /ingest          - (re)build the FAISS index from data/documents/
    POST /ask             - ask a grounded question; returns answer + sources
"""

from __future__ import annotations

import logging
import os
import sys
from typing import List, Optional

# Allow running both as `python3 backend/api.py` and via uvicorn import from backend/.
_BACKEND_ROOT = os.path.dirname(os.path.abspath(__file__))
if _BACKEND_ROOT not in sys.path:
    sys.path.insert(0, _BACKEND_ROOT)

from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from src.config import (
    DATA_DIR,
    DOCUMENTS_DIR,
    EMBEDDINGS_PATH,
    RAGConfig,
    SIGNATURE_STATE_PATH,
    ensure_dirs,
    load_config,
)
from src.data_loader import (
    SUPPORTED_EXTENSIONS,
    discover_files,
    file_signature,
    is_file_changed,
    load_file,
    load_all_documents,
    load_file_signatures,
    save_file_signatures,
)
from src.embedding import EmbeddingPipeline, chunk_documents
from src.retriever import RAGRetriever
from src.search import rag_search
from src.vector_store import FAISSVectorStore

import shutil

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("mindr3.api")

app = FastAPI(
    title="mind-r3 RAG API",
    description="Document-based Retrieval-Augmented Generation API (NVIDIA Nemotron backend)",
    version="1.0.0",
)

# ---------------------------------------------------------------------------
# CORS — lets a frontend on another origin (Vite/React dev server, etc.)
# call this API. Comma-separated origins via CORS_ALLOW_ORIGINS env var;
# defaults to common local dev ports. Set CORS_ALLOW_ORIGINS=* to allow all.
# ---------------------------------------------------------------------------
_cors_origins = os.getenv(
    "CORS_ALLOW_ORIGINS",
    "http://localhost:5173,http://localhost:3000,http://localhost:8080,"
    "http://127.0.0.1:5173,http://127.0.0.1:3000,http://127.0.0.1:8080",
)
allow_origins = ["*"] if _cors_origins.strip() == "*" else [
    o.strip() for o in _cors_origins.split(",") if o.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins="*",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------------------------------------------------------------------
# Request / Response models
# ---------------------------------------------------------------------------
class IngestResponse(BaseModel):
    status: str
    documents_loaded: int
    chunks_created: int
    embedding_dimension: int
    vectors_stored: int
    index_path: str


class AskRequest(BaseModel):
    question: str = Field(..., description="Your natural-language question")
    top_k: int = Field(5, ge=1, le=50, description="Max chunks to retrieve")
    min_score: float = Field(0.0, ge=0.0, le=1.0, description="Min similarity [0,1]")
    return_context: bool = Field(False, description="Include full retrieved context")


class SourceOut(BaseModel):
    filename: Optional[str]
    page: Optional[int]
    similarity: float
    distance: float
    excerpt: str
    doc_id: Optional[str]


class AskResponse(BaseModel):
    answer: str
    sources: List[SourceOut]
    retrieval_scores: List[float]
    retrieval_confidence: float
    context: Optional[str] = None


class StatusResponse(BaseModel):
    index_exists: bool
    vectors: int
    dimension: int
    storage_folder: str


class DocumentInfo(BaseModel):
    filename: str
    file_type: Optional[str] = None
    num_chunks: int = 0
    pages: Optional[int] = None
    on_disk: bool = False
    size_bytes: Optional[int] = None


class DocumentsListResponse(BaseModel):
    documents: List[DocumentInfo]


class UploadResponse(BaseModel):
    status: str
    filename: str
    saved_path: str
    size_bytes: int
    reindexed: bool
    chunks_added: int = 0
    vectors_total: int = 0


class DeleteResponse(BaseModel):
    status: str
    filename: str
    chunks_removed: int
    vectors_total: int


class IngestMode(str):
    FULL = "full"
    INCREMENTAL = "incremental"


# ---------------------------------------------------------------------------
# Helpers (shared with app.py logic)
# ---------------------------------------------------------------------------
def _get_config() -> RAGConfig:
    config = load_config()
    if config.nvidia_api_key is None:
        raise HTTPException(
            status_code=500,
            detail="NVIDIA_API_KEY not configured. Add an nvapi- key to ~/Desktop/API_KEYs "
            "or export NVIDIA_API_KEY.",
        )
    return config


# --------------------------------------------------------------------------- #
# Ingestion (full or incremental / delta)
# --------------------------------------------------------------------------- #
def _embed_and_add(store, emb, chunks) -> int:
    """Chunk-embed a list of Documents and add them to the store. Returns chunks added."""
    if not chunks:
        return 0
    embeddings = emb.embed_chunks(chunks, batch_size=32)
    store.add(embeddings, chunks)
    return len(chunks)


def _run_ingest(config, incremental: bool = True) -> dict:
    """Run ingestion. When incremental, only (re)embed new/changed files and
    add() them to the existing index; when False, rebuild from scratch."""
    ensure_dirs()
    DOCUMENTS_DIR.mkdir(parents=True, exist_ok=True)

    emb = EmbeddingPipeline(config)
    dim = emb.get_embedding_dimension()
    store = FAISSVectorStore(dimension=dim)

    if not incremental or not store.exists():
        # Full rebuild from scratch.
        documents = load_all_documents(DATA_DIR)
        if not documents:
            raise HTTPException(
                status_code=400,
                detail=f"No documents found in {DATA_DIR}. Add PDF/TXT/CSV/HTML/XLSX/JSON files.",
            )
        chunks = chunk_documents(
            documents,
            chunk_size=config.chunk_size,
            chunk_overlap=config.chunk_overlap,
        )
        if not chunks:
            raise HTTPException(status_code=400, detail="No chunks produced from documents.")
        store.build([], [])  # reset
        embeddings = emb.embed_chunks(chunks, batch_size=32)
        store.add(embeddings, chunks)
        store.save()
        # Persist signatures for all files on disk.
        sigs = {str(p.resolve()): file_signature(p) for p in discover_files(DATA_DIR)}
        save_file_signatures(sigs)
        return {
            "status": "ok",
            "mode": "full",
            "documents_loaded": len(documents),
            "chunks_created": len(chunks),
            "embedding_dimension": dim,
            "vectors_stored": store.index.ntotal,
            "index_path": str(store.index_path),
        }

    # Incremental / delta: only (re)embed new or changed files.
    old_sigs = load_file_signatures()
    files = discover_files(DATA_DIR)
    changed: list = []
    for path in files:
        changed_flag, sig = is_file_changed(path, old_sigs)
        if changed_flag:
            changed.append((path, sig))

    if not changed:
        # Nothing to do; still persist signatures + store to keep state consistent.
        store.load() if not store.index.ntotal else None
        store.save()
        new_sigs = {str(p.resolve()): file_signature(p) for p in files}
        save_file_signatures(new_sigs)
        return {
            "status": "ok",
            "mode": "incremental",
            "documents_loaded": 0,
            "chunks_created": 0,
            "embedding_dimension": dim,
            "vectors_stored": store.index.ntotal,
            "index_path": str(store.index_path),
            "message": "No new or changed files; index up to date.",
        }

    documents_loaded = 0
    chunks_created = 0
    for path, sig in changed:
        # Remove any previously indexed chunks for this file (re-ingestion of a
        # changed file must not leave duplicate chunks behind).
        store.delete_by_source(path.name)
        try:
            file_docs = load_file(path)
        except Exception as exc:  # one bad file must not abort the run
            logger.error("Failed to load %s during incremental ingest: %s", path, exc)
            continue
        if not file_docs:
            continue
        documents_loaded += 1
        chunks = chunk_documents(
            file_docs,
            chunk_size=config.chunk_size,
            chunk_overlap=config.chunk_overlap,
        )
        chunks_created += _embed_and_add(store, emb, chunks)

    store.save()
    new_sigs = {str(p.resolve()): file_signature(p) for p in files}
    save_file_signatures(new_sigs)

    logger.info(
        "Incremental ingestion complete: %d files, %d chunks, %d total vectors",
        documents_loaded, chunks_created, store.index.ntotal,
    )
    return {
        "status": "ok",
        "mode": "incremental",
        "documents_loaded": documents_loaded,
        "chunks_created": chunks_created,
        "embedding_dimension": dim,
        "vectors_stored": store.index.ntotal,
        "index_path": str(store.index_path),
    }


# --------------------------------------------------------------------------- #
# Endpoints
# --------------------------------------------------------------------------- #
@app.get("/health", tags=["system"])
def health():
    return {"status": "ok", "service": "mind-r3-rag-api"}


@app.get("/status", response_model=StatusResponse, tags=["index"])
def status():
    config = _get_config()
    dim = EmbeddingPipeline(config).get_embedding_dimension()
    store = FAISSVectorStore(dimension=dim)
    exists = store.exists()
    vectors = 0
    if exists:
        store.load()
        vectors = store.index.ntotal
    return StatusResponse(
        index_exists=exists,
        vectors=vectors,
        dimension=dim,
        storage_folder=str(store.storage_folder),
    )


@app.post("/ingest", response_model=IngestResponse, tags=["index"])
def ingest(incremental: bool = Query(True, description="When true, only (re)embed new/changed files and add() to the existing index instead of a full rebuild.")):
    """Discover, load, chunk, embed and persist the FAISS index.

    Query params:
        incremental (bool, default true): delta indexing — only new/changed
            files are embedded and added to the existing index. When false, a
            full rebuild is performed.
    """
    result = _run_ingest(config=_get_config(), incremental=incremental)
    return IngestResponse(
        status=result["status"],
        documents_loaded=result["documents_loaded"],
        chunks_created=result["chunks_created"],
        embedding_dimension=result["embedding_dimension"],
        vectors_stored=result["vectors_stored"],
        index_path=result["index_path"],
    )


@app.get("/documents", response_model=DocumentsListResponse, tags=["documents"])
def list_documents():
    """List every chunk currently stored in the index, grouped by source file."""
    ensure_dirs()
    config = _get_config()
    dim = EmbeddingPipeline(config).get_embedding_dimension()
    store = FAISSVectorStore(dimension=dim)
    if not store.load():
        return DocumentsListResponse(documents=[])

    grouped = store.documents_by_source()
    documents = []
    for filename, chunks in grouped.items():
        disk_path = DOCUMENTS_DIR / filename
        on_disk = disk_path.exists()
        info = DocumentInfo(
            filename=filename,
            file_type=disk_path.suffix.lower().lstrip(".") if on_disk else None,
            num_chunks=len(chunks),
            pages=next((c["page"] for c in chunks if c.get("page") is not None), None),
            on_disk=on_disk,
            size_bytes=disk_path.stat().st_size if on_disk else None,
        )
        documents.append(info)
    documents.sort(key=lambda d: d.filename)
    return DocumentsListResponse(documents=documents)


@app.post("/upload", response_model=UploadResponse, tags=["documents"])
def upload_document(
    file: UploadFile = File(..., description="Document file to upload"),
    reindex: bool = Form(True, description="When true, run incremental ingest after saving the file."),
):
    """Upload a document to ``data/documents/`` and optionally re-index it.

    The file is saved to ``backend/data/documents/<filename>``. When ``reindex``
    is true (default), an incremental ingest runs so the new/changed document is
    embedded and added to the FAISS index without rebuilding the whole corpus.
    """
    ensure_dirs()
    DOCUMENTS_DIR.mkdir(parents=True, exist_ok=True)

    # Sanitize filename (no directory traversal).
    safe_name = Path(file.filename).name if file.filename else "uploaded_file"
    if not safe_name or safe_name in (".", ".."):
        safe_name = "uploaded_file"
    dest = DOCUMENTS_DIR / safe_name

    contents = file.file.read()
    with open(dest, "wb") as fh:
        fh.write(contents)
    file.file.close()

    size_bytes = dest.stat().st_size
    ext = dest.suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        return UploadResponse(
            status="warning",
            filename=safe_name,
            saved_path=str(dest),
            size_bytes=size_bytes,
            reindexed=False,
            chunks_added=0,
            vectors_total=0,
        )

    if not reindex:
        return UploadResponse(
            status="ok",
            filename=safe_name,
            saved_path=str(dest),
            size_bytes=size_bytes,
            reindexed=False,
            chunks_added=0,
            vectors_total=0,
        )

    config = _get_config()
    result = _run_ingest(config=config, incremental=True)
    return UploadResponse(
        status=result["status"],
        filename=safe_name,
        saved_path=str(dest),
        size_bytes=size_bytes,
        reindexed=True,
        chunks_added=result.get("chunks_created", 0),
        vectors_total=result["vectors_stored"],
    )


@app.delete("/documents/{filename}", response_model=DeleteResponse, tags=["documents"])
def delete_document(filename: str):
    """Remove every chunk belonging to a single document from the index.

    Rebuilds the FAISS index minus the deleted chunks (no re-embedding of the
    surviving corpus is required). Also removes the file's signature so it is
    treated as new on the next ingest if re-uploaded.
    """
    ensure_dirs()
    config = _get_config()
    dim = EmbeddingPipeline(config).get_embedding_dimension()
    store = FAISSVectorStore(dimension=dim)
    if not store.load():
        raise HTTPException(status_code=404, detail="No persisted FAISS index found.")

    removed = store.delete_by_source(filename)
    store.save()

    # Drop the file's signature so a re-upload is treated as a new file.
    sigs = load_file_signatures()
    key = str((DOCUMENTS_DIR / filename).resolve())
    sigs.pop(key, None)
    save_file_signatures(sigs)

    return DeleteResponse(
        status="ok",
        filename=filename,
        chunks_removed=removed,
        vectors_total=store.index.ntotal,
    )


@app.post("/ask", response_model=AskResponse, tags=["query"])
def ask(req: AskRequest):
    """Ask a grounded question against the persisted FAISS index."""
    ensure_dirs()
    config = _get_config()

    dim = EmbeddingPipeline(config).get_embedding_dimension()
    store = FAISSVectorStore(dimension=dim)
    if not store.load():
        raise HTTPException(
            status_code=409,
            detail="No persisted FAISS index found. Call POST /ingest first.",
        )

    emb = EmbeddingPipeline(config)
    retriever = RAGRetriever(store, emb, config)

    response = rag_search(
        req.question,
        retriever,
        config=config,
        top_k=req.top_k,
        min_score=req.min_score,
        return_context=req.return_context,
    )

    sources = [
        SourceOut(
            filename=s["filename"],
            page=s["page"],
            similarity=s["similarity"],
            distance=s["distance"],
            excerpt=s["excerpt"],
            doc_id=s["doc_id"],
        )
        for s in response["sources"]
    ]

    return AskResponse(
        answer=response["answer"],
        sources=sources,
        retrieval_scores=response["retrieval_scores"],
        retrieval_confidence=response["retrieval_confidence"],
        context=response.get("context") if req.return_context else None,
    )


# ---------------------------------------------------------------------------
# Dev entry point
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    import uvicorn

    uvicorn.run("api:app", host="0.0.0.0", port=8000, reload=False)
