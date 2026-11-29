"""
mind-r3 RAG - command-line application.

Usage:
    python3 backend/cli.py ingest                 # build / refresh the FAISS index
    python3 backend/cli.py ask "your question"    # ask a question against the index
    python3 backend/cli.py ask "..." --top-k 8 --min-score 0.25
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from typing import List

# Allow running both as `python3 backend/cli.py` and via `python3 -m backend.cli`.
_BACKEND_ROOT = os.path.dirname(os.path.abspath(__file__))
if _BACKEND_ROOT not in sys.path:
    sys.path.insert(0, _BACKEND_ROOT)

from src.config import DATA_DIR, DOCUMENTS_DIR, ensure_dirs, load_config
from src.data_loader import (
    discover_files,
    file_signature,
    is_file_changed,
    load_all_documents,
    load_file,
    load_file_signatures,
    save_file_signatures,
)
from src.embedding import EmbeddingPipeline, chunk_documents
from src.retriever import RAGRetriever
from src.search import rag_search
from src.vector_store import FAISSVectorStore

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("mindr3.app")


def cmd_ingest(config, incremental: bool = True) -> int:
    ensure_dirs()
    logger.info("Starting ingestion from %s (incremental=%s)", DOCUMENTS_DIR, incremental)

    emb = EmbeddingPipeline(config)
    dim = emb.get_embedding_dimension()
    logger.info("Embedding dimension: %d", dim)

    store = FAISSVectorStore(dimension=dim)

    if not incremental or not store.exists():
        # Full rebuild from scratch.
        documents: List = load_all_documents(DATA_DIR)
        if not documents:
            logger.error("No documents loaded. Put files in %s and re-run.", DATA_DIR)
            return 1
        chunks = chunk_documents(
            documents,
            chunk_size=config.chunk_size,
            chunk_overlap=config.chunk_overlap,
        )
        if not chunks:
            logger.error("No chunks produced from documents.")
            return 1
        embeddings = emb.embed_chunks(chunks, batch_size=32)
        store.build(embeddings, chunks)
        store.save()
        logger.info("Full ingestion complete. Index saved to %s", store.storage_folder)
        return 0

    # Incremental / delta: only (re)embed new or changed files.
    old_sigs = load_file_signatures()
    files = discover_files(DATA_DIR)
    changed = []
    for path in files:
        changed_flag, sig = is_file_changed(path, old_sigs)
        if changed_flag:
            changed.append((path, sig))

    if not changed:
        logger.info("No new or changed files; index already up to date.")
        new_sigs = {str(p.resolve()): file_signature(p) for p in files}
        save_file_signatures(new_sigs)
        store.save()
        return 0

    documents_loaded = 0
    chunks_created = 0
    for path, _sig in changed:
        store.delete_by_source(path.name)
        try:
            file_docs = load_file(path)
        except Exception as exc:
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
        embeddings = emb.embed_chunks(chunks, batch_size=32)
        store.add(embeddings, chunks)
        chunks_created += len(chunks)
        logger.info("Indexed %s (%d chunks)", path.name, len(chunks))

    store.save()
    new_sigs = {str(p.resolve()): file_signature(p) for p in files}
    save_file_signatures(new_sigs)
    logger.info(
        "Incremental ingestion complete: %d files, %d chunks, %d total vectors",
        documents_loaded, chunks_created, store.index.ntotal,
    )
    return 0


def cmd_delete(config, filename: str) -> int:
    ensure_dirs()
    dim = EmbeddingPipeline(config).get_embedding_dimension()
    store = FAISSVectorStore(dimension=dim)
    if not store.load():
        logger.error("No persisted FAISS index found. Run 'ingest' first.")
        return 1
    removed = store.delete_by_source(filename)
    store.save()
    # Drop the file's signature so a re-upload is treated as a new file.
    sigs = load_file_signatures()
    sigs.pop(str((DOCUMENTS_DIR / filename).resolve()), None)
    save_file_signatures(sigs)
    logger.info("Deleted %d chunks for %s (%d vectors remaining)", removed, filename, store.index.ntotal)
    return 0


def cmd_ask(config, question: str, top_k: int, min_score: float, return_context: bool) -> int:
    ensure_dirs()
    # Load existing index (never re-embed if we can reuse it).
    dim = EmbeddingPipeline(config).get_embedding_dimension()
    store = FAISSVectorStore(dimension=dim)
    if not store.load():
        logger.error(
            "No persisted FAISS index found. Run 'ingest' first: python3 src/app.py ingest"
        )
        return 1

    emb = EmbeddingPipeline(config)
    retriever = RAGRetriever(store, emb, config)

    response = rag_search(
        question,
        retriever,
        config=config,
        top_k=top_k,
        min_score=min_score,
        return_context=return_context,
    )

    print("\n=== ANSWER ===")
    print(response["answer"])
    print(f"\nRetrieval confidence (heuristic): {response['retrieval_confidence']}")
    print(f"Retrieval scores: {response['retrieval_scores']}")
    print(f"Sources ({len(response['sources'])}):")
    for s in response["sources"]:
        loc = s["filename"] or "unknown"
        loc += f" (page {s['page']})" if s.get("page") is not None else ""
        print(f"  - {loc} | similarity={s['similarity']}")
        print(f"      excerpt: {s['excerpt']}")

    if return_context:
        print("\n=== FULL CONTEXT ===")
        print(response.get("context", ""))
    print()
    return 0


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="mind-r3 modular RAG (NVIDIA LLM backend)")
    sub = parser.add_subparsers(dest="command", required=True)

    p_ingest = sub.add_parser("ingest", help="Ingest documents and build the FAISS index")
    p_ingest.add_argument(
        "--full",
        action="store_true",
        help="Force a full rebuild instead of incremental/delta ingestion.",
    )
    p_ingest.set_defaults(
        func=lambda config, args: cmd_ingest(config, incremental=not args.full)
    )

    p_delete = sub.add_parser("delete", help="Delete all chunks of a document from the index")
    p_delete.add_argument("filename", help="Document filename to remove from the index")
    p_delete.set_defaults(func=lambda config, args: cmd_delete(config, args.filename))

    p_ask = sub.add_parser("ask", help="Ask a question against the persisted index")
    p_ask.add_argument("question", type=str, help="Your question")
    p_ask.add_argument("--top-k", type=int, default=5, help="Top-K chunks to retrieve")
    p_ask.add_argument("--min-score", type=float, default=0.0, help="Min similarity [0,1]")
    p_ask.add_argument("--context", action="store_true", help="Also print full retrieved context")
    p_ask.set_defaults(func=lambda config, args: cmd_ask(config, args.question, args.top_k, args.min_score, args.context))

    args = parser.parse_args(argv)
    config = load_config()
    if config.nvidia_api_key is None:
        logger.error(
            "NVIDIA_API_KEY not found. Add an nvapi- key to ~/Desktop/API_KEYs or export NVIDIA_API_KEY."
        )
        return 1
    return args.func(config, args)


if __name__ == "__main__":
    sys.exit(main())
