# Deploying Backend on Render & Frontend on Vercel

## 1. Backend on Render

1. Push your repository to GitHub.
2. In Render, choose **New -> Blueprint** (uses [render.yaml](../render.yaml)) or **New -> Web Service** with:
   - **Root Directory**: `backend`
   - **Runtime**: Python 3.12 (`backend/runtime.txt`)
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT`
   - **Health Check Path**: `/api/v1/health`
3. Configure these environment variables in Render Dashboard:
   - `ENVIRONMENT=production`
   - `DEBUG=false`
   - `COOKIE_SECURE=true`
   - `COOKIE_SAMESITE=none` (required for cross-site cookies between Vercel and Render)
   - `SECRET_KEY` & `JWT_SECRET_KEY` (at least 32 chars; auto-generated if using `render.yaml`)
   - `DATABASE_URL` (your NeonDB PostgreSQL URL with `?sslmode=require`)
   - `FRONTEND_URL=https://<your-vercel-app>.vercel.app`
   - `ALLOWED_ORIGINS=https://<your-vercel-app>.vercel.app`
   - Keep `INDEED_PRODUCTION_PUBLISHING_ENABLED=false` and `*_PROVIDER=mock` until external credentials are ready.

---

## 2. Frontend on Vercel

1. In Vercel, import the same GitHub repository.
2. Set **Root Directory** to `frontend` (uses [frontend/vercel.json](../frontend/vercel.json) for SPA routing and security headers).
3. **Framework Preset**: `Vite` (`pnpm build`, output `dist`).
4. Set Environment Variable in Vercel:
   - `VITE_API_BASE_URL=https://<your-render-service>.onrender.com/api/v1`
5. Deploy, then copy your live Vercel URL into Render's `FRONTEND_URL` and `ALLOWED_ORIGINS`.

---

## 3. Initial Admin Setup (One-Time)

Run in Render Shell (or locally against your production NeonDB URL):
```bash
python -m app.cli.create_super_admin
```
