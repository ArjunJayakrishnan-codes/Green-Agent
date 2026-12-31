# GreenAgent — Energy-Transparent, Complexity-Aware Local LLM Orchestration

GreenAgent is a functional research prototype that routes user tasks to the smallest capable local LLM (via Ollama) to reduce energy consumption and estimated carbon emissions while enforcing lightweight quality checks, quality-driven escalation, and per-task **sustainability receipts**.

---

## Methodology Overview

GreenAgent implements a **complexity-aware, constrained carbon-aware routing** framework for local LLM orchestration:

- **Zero-hardcode dynamic tiering**: model parameter scale is inferred directly from Ollama metadata and paired with empirical per-token energy/latency profiles.
- **Constrained routing objective**: enforces quality/accuracy floors, p95 latency SLOs, per-request carbon estimation, and an online soft carbon-budget multiplier ($\lambda$).
- **Real measurement & escalation**: uses serialized CodeCarbon energy tracking (`windows_emi` / RAPL / honest fallback), heuristic & subprocess-verified quality checks, quality-driven escalation, fair same-task baselines, and auditable per-task sustainability receipts.

---

## Architecture

```
GreenAgent/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI app, lifespan, CORS, error handling
│   │   ├── config.py            # Environment-driven Pydantic Settings (.env)
│   │   ├── schemas.py           # Typed Pydantic request/response schemas
│   │   ├── db/
│   │   │   ├── database.py      # SQLite engine (WAL mode, FK enforcement)
│   │   │   └── models.py        # TaskRecord, ExecutionAttemptRecord, SustainabilityReceiptRecord
│   │   ├── services/
│   │   │   ├── complexity.py    # Lightweight rule-based ComplexityClassifier (LOW/MEDIUM/HIGH)
│   │   │   ├── router.py        # Constrained carbon-aware ModelRouter (decoupled from API)
│   │   │   ├── ollama_client.py # Async httpx Ollama client with timeouts & error typing
│   │   │   ├── energy.py        # Serialized CodeCarbon tracker (+ honest psutil TDP fallback)
│   │   │   ├── quality.py       # Heuristic QualityEvaluator (completeness, syntax, refusal cues)
│   │   │   ├── receipt.py       # SustainabilityReceipt generator
│   │   │   ├── metrics.py       # SQLite telemetry aggregation & baseline comparison math
│   │   │   └── orchestrator.py  # End-to-end intake -> route -> measure -> escalate -> persist
│   │   └── api/routes.py        # REST API endpoints
│   ├── tests/                   # Unit tests (mocked Ollama) + live Ollama integration test
│   ├── requirements.txt
│   └── pyproject.toml
├── frontend/                    # React + Vite + TypeScript + Tailwind + Recharts dashboard
├── .env.example
└── README.md
```

---

## Prerequisites

- **Python** 3.11+ (tested on Python 3.13.5)
- **Node.js** 18+ and npm (tested on Node v20.18.0)
- **Ollama** installed and running locally (`http://localhost:11434`)
- CPU-only execution supported (no GPU required)

---

## Setup & Installation

### 1. Configure Environment

```powershell
Copy-Item .env.example .env
```

Edit `.env` to change model names, Ollama URL, carbon intensity, country code (`CODECARBON_COUNTRY_ISO_CODE`), or carbon budget.

### 2. Pull Local Ollama Models

```powershell
ollama pull qwen2.5:0.5b
ollama pull qwen2.5:3b
ollama pull qwen2.5:7b
```

*(Models are fully configurable via `MODEL_SMALL`, `MODEL_MEDIUM`, and `MODEL_LARGE` in `.env`.)*

### 3. Install Backend Dependencies

```powershell
cd backend
pip install -r requirements.txt
```

### 4. Install Frontend Dependencies

```powershell
cd frontend
npm install
```

---

## Running GreenAgent

### Start Ollama (if not already running)

```powershell
ollama serve
```

### Start Backend (Terminal 1)

```powershell
cd backend
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

API docs: http://localhost:8000/docs

### Start Frontend Dashboard (Terminal 2)

```powershell
cd frontend
npm run dev
```

Dashboard URL: http://localhost:5173

---

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/api/tasks` | Submit a task (`async_mode: true` returns `202` for live polling; `false` returns `201` on completion). Supports `run_baseline: true`. |
| `GET` | `/api/tasks/{task_id}` | Full task state, live execution stage, complexity, routing candidates, attempts, baseline comparison, and receipt. |
| `GET` | `/api/tasks/{task_id}/receipt` | Structured JSON Sustainability Receipt. |
| `POST` | `/api/tasks/{task_id}/baseline` | Execute the largest available model on the exact same prompt for a fair paired baseline. |
| `GET` | `/api/history` | Paginated SQLite task history with optional `category`, `complexity`, `status` filters. |
| `GET` | `/api/metrics` | Aggregate energy, carbon, latency (avg/p95), escalation rate, quality acceptance, paired baseline savings, model stats, and time series. |
| `GET` | `/api/models` | Locally installed Ollama models vs configured tiers. |
| `GET` | `/api/health` | Health status of FastAPI, SQLite, Ollama, and CodeCarbon backend mode. |

---

## Testing

### Unit Tests (mocked Ollama)

```powershell
cd backend
pytest -m "not integration" -v
```

### Live Integration Test (real Ollama + real CodeCarbon)

```powershell
cd backend
pytest -m integration -v
```

*(Automatically skips if local Ollama is unreachable.)*

---

## Measurement Honesty & Known Limitations

1. **System-wide Energy Scope:** On Windows 11 with compatible Intel CPUs, CodeCarbon 3.x uses the **Windows Energy Meter Interface (`windows_emi`)** for hardware CPU energy counters, while RAM energy uses CodeCarbon's constant power estimation model. Measurements reflect **whole-machine power**, including background OS activity, not power strictly isolated to the Ollama subprocess.
2. **Serialization Gate:** Concurrent inference requests are serialized via an `asyncio.Lock` around energy measurement so overlapping tasks do not produce corrupted per-task attribution. Any lock wait time is recorded separately as `queue_wait_ms`.
3. **Carbon Intensity:** Calculated using CodeCarbon's offline regional emission factor (configured via `CODECARBON_COUNTRY_ISO_CODE`, e.g. `IND` ≈ 670 gCO₂eq/kWh) unless overridden via `CARBON_INTENSITY_G_PER_KWH_OVERRIDE`.
4. **Heuristic Quality Evaluator:** Checks non-emptiness, completeness/truncation, repetition, Python AST syntax (when applicable), structural cues, and refusal/uncertainty markers. It **cannot guarantee semantic correctness or factual accuracy**.
5. **Fair Baseline Overhead:** Running a paired same-task baseline (`run_baseline: true`) executes the largest available model on the identical prompt, which increases latency and energy during benchmarking. Reference savings (when shown without paired runs) are explicitly labeled as estimates against the observed average energy of completed `MODEL_LARGE` runs.
6. **Cold-start Routing Priors:** Until at least 2 completed runs exist per model in SQLite, routing uses labeled cold-start priors (`data_source: "configured_prior"`), then progressively blends observed history (`"observed_history"`).
