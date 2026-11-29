FROM python:3.11-slim

WORKDIR /app/backend

# System dependencies (PDF parsing, sentence-transformers / torch wheels)
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libgl1 \
    libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

# Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt

# Pre-download the embedding model so the container doesn't hit HF on first request
ENV HF_HOME=/root/.cache/huggingface
ENV SENTENCE_TRANSFORMERS_HOME=/root/.cache/huggingface
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2')"

# Application code
COPY . .

EXPOSE 8000

ENV PYTHONUNBUFFERED=1
ENV NVIDIA_API_KEY=""
ENV NVIDIA_MODEL=nvidia/nemotron-3-nano-omni-30b-a3b-reasoning
ENV NVIDIA_BASE_URL=https://integrate.api.nvidia.com/v1/chat/completions
ENV TEMPERATURE=0.0
ENV MAX_TOKENS=65536
ENV REASONING_BUDGET=16384
ENV TOP_P=0.95
ENV EMBEDDING_MODEL=sentence-transformers/all-MiniLM-L6-v2
ENV EMBEDDING_DIMENSION=384
ENV CHUNK_SIZE=1000
ENV CHUNK_OVERLAP=200
ENV TOP_K=5
ENV MIN_SCORE=0.0

# Entrypoint: ingest if index missing, then start the API
COPY entrypoint.sh /usr/local/bin/entrypoint.sh
RUN chmod +x /usr/local/bin/entrypoint.sh
ENTRYPOINT ["entrypoint.sh"]
