"""
URL configuration for InvestTrack.
"""
from django.conf import settings
from django.contrib import admin
from django.urls import include, path
from config.auth_views import AuthLoginView, AuthLogoutView, AuthStatusView
from config.cron_views import CronJobTriggerView
from config.views import HealthCheckView

urlpatterns = [
    path("api/health/", HealthCheckView.as_view(), name="api-health-check-v0"),
    path("api/v1/health/", HealthCheckView.as_view(), name="api-health-check"),
    path("api/auth/status/", AuthStatusView.as_view(), name="api-auth-status"),
    path("api/auth/login/", AuthLoginView.as_view(), name="api-auth-login"),
    path("api/auth/logout/", AuthLogoutView.as_view(), name="api-auth-logout"),
    path("api/cron/<str:job_name>/", CronJobTriggerView.as_view(), name="api-cron-trigger"),
    path("api/assets/", include("assets.urls")),
    path("api/transactions/", include("transactions.urls")),
    path("api/portfolio/", include("portfolio.urls")),
    path("api/mutual-funds/", include("mutual_funds.urls")),
    path("api/sips/", include("sip.urls")),
    path("api/market-data/", include("market_data.urls")),
    path("api/analytics/", include("analytics.urls")),
    path("api/reports/", include("reports.urls")),
]

if settings.DEBUG:
    urlpatterns.insert(0, path("admin/", admin.site.urls))
