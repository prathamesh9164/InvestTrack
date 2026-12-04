# InvestTrack — Security Architecture

## 1. Single-User Private Access Gate

InvestTrack uses a **server-side `HttpOnly` session** combined with a **same-origin Next.js server-side proxy** (`/api/proxy/[...path]`):

1. Browser requests go to `https://<app>.vercel.app/api/proxy/...` (same-origin).
2. The Next.js server-side route handler forwards requests to `BACKEND_API_URL` (Render Django backend), preserving `Cookie`, `Set-Cookie`, and `X-CSRFToken`.
3. Why same-origin proxy? Cross-origin cookies (`vercel.app` ↔ `onrender.com`) are frequently blocked by mobile Safari ITP and Chrome Privacy Sandbox. Same-origin proxying ensures reliable `HttpOnly` session cookies on both laptop and mobile.

## 2. Authentication & Authorization Endpoints

- `GET /api/auth/status/` — Checks whether the current `HttpOnly` session is unlocked and issues a CSRF cookie.
- `POST /api/auth/login/` — Verifies `passcode` against `APP_ACCESS_SECRET` using constant-time `hmac.compare_digest` (rate-limited at `10/minute` via `ScopedRateThrottle`), cycles session key, and sets `request.session["investtrack_authenticated"] = True`.
- `POST /api/auth/logout/` — Flushes the server-side session.
- `PrivateOwnerPermission` blocks all unauthenticated access to `/api/assets/*`, `/api/transactions/*`, `/api/portfolio/*`, `/api/mutual-funds/*`, `/api/sips/*`, `/api/market-data/*`, `/api/analytics/*`, and `/api/reports/*` when `DEBUG=False` or `APP_ACCESS_SECRET` is set.

## 3. Scheduled Job Security (`CRON_SECRET`)

- `POST /api/cron/<job_name>/` is protected by `CronSecretPermission`, requiring `X-Cron-Secret` to match `settings.CRON_SECRET` via `hmac.compare_digest`.
- Unauthorized or missing-header requests are rejected with `403 Forbidden`.

## 4. Credential Hygiene

- All secrets (`DATABASE_URL`, `DJANGO_SECRET_KEY`, `APP_ACCESS_SECRET`, `CRON_SECRET`, `UPSTOX_ANALYTICS_TOKEN`, `MASSIVE_API_KEY`) live exclusively in backend environment variables and GitHub Actions secrets.
- If any secret is ever accidentally committed to Git, rotate it immediately in the provider console and update Render/GitHub Secrets.
