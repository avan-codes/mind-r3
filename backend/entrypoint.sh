#!/bin/sh
set -e

# If no persisted FAISS index exists, try to ingest from mounted documents.
# Requires NVIDIA_API_KEY (checked by cli.py) and at least one document.
if [ ! -f storage/faiss/index.faiss ]; then
    if [ -n "$NVIDIA_API_KEY" ] && [ -d data/documents ] && [ "$(ls -A data/documents 2>/dev/null)" ]; then
        echo "No FAISS index found; running ingestion from data/documents..."
        python3 cli.py ingest --full || echo "Ingestion failed or produced no chunks; continuing without index."
    else
        echo "No FAISS index found and no documents/key available; skipping ingestion."
    fi
fi

exec python3 api.py
