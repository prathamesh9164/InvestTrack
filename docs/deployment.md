# InvestTrack — Zero-Cost Cloud Deployment Guide

Target monthly hosting cost: **₹0** (Vercel Hobby + Render Free Web Service + Neon Free PostgreSQL + GitHub Actions).

## 1. Free-Tier Limits & Billing Risk Check

| Platform | Plan | Key Limits | Credit Card Required? |
|---|---|---|---|
| **Vercel** | Hobby | Personal non-commercial use, 100 GB bandwidth/mo | No |
| **Render** | Free Web Service | Sleeps after 15m inactivity (~30–50s cold start), 750 hrs/mo, ephemeral disk | No |
| **Neon** | Free Tier | 0.5 GB PostgreSQL storage, 191.9 compute hrs/mo, scales to zero | No |
| **GitHub Actions** | Free | Unlimited on public repos; 2,000 mins/mo on private repos | No |

> **Important:** Never enable automatic paid upgrades on any platform.

## 2. Step-by-Step Deployment Order

### A. Neon Free PostgreSQL
1. Create a free Neon project (`investtrack`) in region `ap-southeast-1` (Singapore, closest to India) or `us-east-1`.
2. Copy the pooled or direct PostgreSQL connection string (`postgresql://...?sslmode=require`).

### B. Render Free Web Service (`backend/`)
1. Connect your GitHub repository in Render, or use [render.yaml](file:///b:/Stock-Portfolio-Manager/render.yaml).
2. Set **Root Directory**: `backend`
3. Set **Build Command**: `./build.sh`
4. Set **Start Command**: `gunicorn config.wsgi:application --bind 0.0.0.0:$PORT --workers 2 --timeout 120`
5. Set **Health Check Path**: `/api/health/`
6. Configure Backend Environment Variables in Render:
   - `DJANGO_DEBUG=False`
   - `DJANGO_SECRET_KEY=<long random secret>`
   - `DATABASE_URL=<Neon PostgreSQL URL with sslmode=require>`
   - `DJANGO_ALLOWED_HOSTS=<your-service>.onrender.com`
   - `CORS_ALLOWED_ORIGINS=https://<your-app>.vercel.app`
   - `CSRF_TRUSTED_ORIGINS=https://<your-app>.vercel.app`
   - `APP_ACCESS_SECRET=<strong personal passcode>`
   - `CRON_SECRET=<long random cron secret>`
   - `UPSTOX_ANALYTICS_TOKEN=<optional>`
   - `MASSIVE_API_KEY=<optional>`
   - `DJANGO_TIME_ZONE=Asia/Kolkata`

### C. Vercel Hobby (`frontend/`)
1. Import the GitHub repository in Vercel.
2. Set **Root Directory**: `frontend`
3. Framework Preset: **Next.js** (`npm run build`).
4. Configure Environment Variables in Vercel:
   - `BACKEND_API_URL=https://<your-service>.onrender.com/api` *(server-only, used by `/api/proxy`)*
   - `NEXT_PUBLIC_API_BASE_URL=/api/proxy`
   - `NEXT_PUBLIC_APP_NAME=InvestTrack`
5. Do **not** set `UPSTOX_ANALYTICS_TOKEN`, `MASSIVE_API_KEY`, `APP_ACCESS_SECRET`, or `CRON_SECRET` in Vercel.

### D. GitHub Actions Scheduled Jobs
In GitHub Repository **Settings → Secrets and variables → Actions**, add:
- `INVESTTRACK_BACKEND_URL`: `https://<your-service>.onrender.com`
- `CRON_SECRET`: exact same value as Render's `CRON_SECRET`
