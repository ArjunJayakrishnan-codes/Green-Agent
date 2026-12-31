# Stage 1: Build React + Vite frontend
FROM node:20-alpine AS frontend-build
WORKDIR /build
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# Stage 2: FastAPI + SQLite + Ollama + built SPA (Free Hugging Face Spaces Docker)
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=7860 \
    HOME=/home/user \
    OLLAMA_HOST=127.0.0.1:11434 \
    OLLAMA_MODELS=/home/user/.ollama/models \
    GREENAGENT_HOST=0.0.0.0 \
    GREENAGENT_PORT=7860 \
    GREENAGENT_STATIC_DIR=/app/static \
    GREENAGENT_DATABASE_URL=sqlite:////app/data/greenagent.db \
    GREENAGENT_OLLAMA_BASE_URL=http://127.0.0.1:11434 \
    GREENAGENT_CORS_ORIGINS=* \
    ENABLE_OLLAMA=true \
    GREENAGENT_SMALL_MODEL=qwen2.5:0.5b \
    GREENAGENT_MEDIUM_MODEL=qwen2.5:1.5b-instruct \
    GREENAGENT_LARGE_MODEL=qwen2.5:3b \
    GREENAGENT_PULL_MODELS="qwen2.5:0.5b qwen2.5:1.5b-instruct"

# System dependencies + Ollama
RUN apt-get update && apt-get install -y --no-install-recommends \
      curl ca-certificates zstd procps \
    && curl -fsSL https://ollama.com/install.sh | sh \
    && rm -rf /var/lib/apt/lists/*

# Hugging Face Spaces runs as UID 1000
RUN useradd -m -u 1000 user
WORKDIR /app

# Python dependencies
COPY backend/requirements.txt ./backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt

# App code & built frontend
COPY backend/ ./backend/
COPY --from=frontend-build /build/dist ./static
COPY scripts/start_space.sh ./start_space.sh
RUN chmod +x ./start_space.sh \
    && mkdir -p /app/data /home/user/.ollama/models \
    && chown -R user:user /app /home/user

USER user
EXPOSE 7860

CMD ["/app/start_space.sh"]
