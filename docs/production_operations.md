# InvestTrack — Production Operations

## 1. Background Jobs Without Redis/Celery
On the ₹0 free tier, GitHub Actions workflows in `.github/workflows/` trigger Django's idempotent jobs over HTTPS (`POST /api/cron/<job_name>/`):
- `sync-india-market.yml`: `10:30 UTC` (`16:00 IST`, Mon–Fri)
- `sync-us-market.yml`: `22:30 UTC` (`04:00 IST`, Tue–Sat — safely after US close in both EST & EDT)
- `sync-mf-nav-and-fx.yml`: `16:30 UTC` (`22:00 IST`, Mon–Fri)
- `daily-snapshot-and-sip.yml`: `22:45 UTC` (`04:15 IST`, Tue–Sat)

## 2. Management Commands (CLI / Manual Execution)
```bash
python manage.py sync_indian_stocks
python manage.py sync_us_stocks
python manage.py sync_mutual_fund_navs
python manage.py sync_exchange_rates
python manage.py generate_sip_installments
python manage.py generate_daily_snapshot
```

## 3. Troubleshooting
- **Render Cold Starts:** Free Web Services sleep after 15 minutes of inactivity; the first request takes ~30–50 seconds. GitHub Actions workflows use `--retry 3 --retry-delay 15 --max-time 90` to handle cold starts.
- **GitHub Actions Cron Jitter:** GitHub Actions may delay scheduled triggers by several minutes during peak UTC hours; all jobs are idempotent and safe to re-run manually via `workflow_dispatch`.
- **Upstox Token Expiry:** Upstox tokens expire daily; update `UPSTOX_ANALYTICS_TOKEN` in Render Environment Variables when needed.
