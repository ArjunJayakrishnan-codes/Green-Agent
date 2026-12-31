# Deploying GreenAgent 100% Free

The best **\$0/month, no-credit-card** option that runs **everything** (React frontend + FastAPI backend + SQLite + Ollama) on a single public HTTPS URL is **Hugging Face Spaces (Docker, CPU Basic: 2 vCPU / 16 GB RAM free)**.

---

## Option A — Hugging Face Spaces (Everything in One Free URL)

1. Create a free account at https://huggingface.co/join.
2. Click **New Space**:
   - **Owner:** your username
   - **Space name:** `greenagent`
   - **SDK:** **Docker** (choose *Blank*)
   - **Hardware:** **CPU basic · 2 vCPU · 16 GB · FREE**
   - **Visibility:** Public (or Private)
3. Push this repository to the Space git remote (or upload files in the Space UI):
   ```bash
   git init
   git remote add space https://huggingface.co/spaces/<YOUR_USERNAME>/greenagent
   git add .
   git commit -m "Deploy GreenAgent"
   git push space main
   ```
4. *(Optional)* In Space **Settings → Variables and secrets**, customize:
   - `GREENAGENT_SMALL_MODEL` = `qwen2.5:0.5b`
   - `GREENAGENT_MEDIUM_MODEL` = `qwen2.5:1.5b-instruct`
   - `GREENAGENT_LARGE_MODEL` = `qwen2.5:3b` *(or `qwen2.5:7b`, slower on 2 vCPU)*
   - `GREENAGENT_PULL_MODELS` = `qwen2.5:0.5b qwen2.5:1.5b-instruct`
   - `ENABLE_OLLAMA` = `true` *(set `false` if you only want instant dashboard/history view)*
5. Hugging Face builds the [Dockerfile](Dockerfile) automatically and serves everything at:
   `https://<YOUR_USERNAME>-greenagent.hf.space`

> **Note on Energy Metering:** On your local Windows laptop, CodeCarbon reads hardware energy via **`windows_emi`**. Inside free Linux cloud containers, `windows_emi` is unavailable so CodeCarbon transparently falls back to CPU TDP estimation.

> **Keeping Your Recorded Local Benchmark Results:** To display your existing local benchmark runs immediately on launch, include `data/greenagent.db` (it is in `.gitignore` by default, so run `git add -f data/greenagent.db` before pushing if you want your recorded dataset bundled).

---

## Option B — Local Laptop + Free Cloudflare Tunnel (Live `windows_emi` + Your Local 7B Model)

If you want your live demos to use your own laptop's Ollama models **and** real **`windows_emi`** hardware energy counters for free:

1. Deploy only `frontend/` to **Vercel** or **Cloudflare Pages** (free).
2. Set `VITE_API_BASE_URL` to your Cloudflare Tunnel URL.
3. Run:
   ```powershell
   cloudflared tunnel --url http://127.0.0.1:8010
   ```
