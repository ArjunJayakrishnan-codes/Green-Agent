# Deploy GreenAgent 100% Free (No Credit Card)

## Best Approach: **Render Free (Backend)** + **Vercel Free (Frontend)**

- **Cost:** **\$0/month** on both platforms (no credit card required).
- **What's live 24/7:** Full **Home, Carbon Lab, Compare, Telemetry, Experiments, History**, all your real recorded **`windows_emi`** benchmark runs, and **3× PNG / CSV / LaTeX** exports.
- **Note:** Render's free web service sleeps after 15 min idle (wakes in ~30–50s on first load) and cannot run a 7B Ollama model on 512 MB RAM. For **live Ollama inference + real `windows_emi`** during a presentation, use the optional Cloudflare Tunnel step below.

---

### Step 1 — Push Your Project to GitHub (Free)

To include your real recorded benchmark results on the deployed site, force-add `data/greenagent.db` (it is in `.gitignore` by default):

```powershell
git add -f data/greenagent.db
git add .
git commit -m "Ready for free Render + Vercel deployment"
git push origin main
```

---

### Step 2 — Deploy Backend on Render (Free)

1. Sign up at https://render.com with your GitHub account.
2. Click **New → Blueprint** (or **New → Web Service**) and select your **GreenAgent** repo.
3. Render automatically reads [render.yaml](render.yaml):
   - **Root Directory:** `backend`
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
   - **Plan:** **Free**
4. Click **Apply / Create Web Service** and copy your backend URL:
   `https://greenagent-api.onrender.com`

*(Verify it works by opening `https://greenagent-api.onrender.com/api/health`.)*

---

### Step 3 — Deploy Frontend on Vercel (Free)

1. Sign up at https://vercel.com with your GitHub account.
2. Click **Add New → Project** and select your **GreenAgent** repo.
3. Configure:
   - **Root Directory:** `frontend`
   - **Framework Preset:** `Vite`
   - **Environment Variable:**
     - **Name:** `VITE_API_BASE_URL`
     - **Value:** `https://greenagent-api.onrender.com` *(your Render URL, no trailing slash)*
4. Click **Deploy** — you'll get your live HTTPS link:
   `https://greenagent.vercel.app`

---

### Optional — Live Ollama + `windows_emi` During Demos (Free)

When presenting live from your own Windows laptop:

```powershell
cloudflared tunnel --url http://127.0.0.1:8010
```

Temporarily set Vercel's `VITE_API_BASE_URL` to the printed `https://*.trycloudflare.com` URL and redeploy — your public site will now execute real local Ollama inference with real hardware **`windows_emi`** power readings!
