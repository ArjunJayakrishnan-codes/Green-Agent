#!/bin/sh
set -e

mkdir -p /app/data "${OLLAMA_MODELS:-/home/user/.ollama/models}"

if [ "${ENABLE_OLLAMA:-true}" = "true" ]; then
  echo "[GreenAgent] Starting local Ollama daemon..."
  ollama serve > /tmp/ollama.log 2>&1 &

  # Wait briefly for Ollama HTTP API
  i=0
  until curl -sf http://127.0.0.1:11434/api/tags > /dev/null 2>&1 || [ "$i" -ge 30 ]; do
    i=$((i + 1))
    sleep 1
  done

  if curl -sf http://127.0.0.1:11434/api/tags > /dev/null 2>&1; then
    echo "[GreenAgent] Ollama is online. Pulling configured models in background..."
    (
      for model in ${GREENAGENT_PULL_MODELS:-qwen2.5:0.5b}; do
        echo "[GreenAgent] Pulling $model..."
        ollama pull "$model" || echo "[GreenAgent] Warning: failed to pull $model"
      done
    ) &
  else
    echo "[GreenAgent] Warning: Ollama did not start within 30s; continuing without live inference."
  fi
fi

cd /app/backend
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-7860}"
