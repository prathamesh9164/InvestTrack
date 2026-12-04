"""
Core system views for InvestTrack (health check).
"""
from django.db import connections
from django.db.utils import OperationalError
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView


class HealthCheckView(APIView):
    """
    GET /api/v1/health/
    Verifies API availability and PostgreSQL database connectivity.
    """

    permission_classes = [AllowAny]

    def get(self, request):
        db_status = "ok"
        http_status = status.HTTP_200_OK

        try:
            with connections["default"].cursor() as cursor:
                cursor.execute("SELECT 1;")
                cursor.fetchone()
        except OperationalError as exc:
            db_status = f"error: {exc.__class__.__name__}"
            http_status = status.HTTP_503_SERVICE_UNAVAILABLE

        return Response(
            {
                "status": "ok" if http_status == status.HTTP_200_OK else "degraded",
                "service": "investtrack-backend",
                "database": db_status,
                "timezone": str(timezone.get_current_timezone()),
                "timestamp": timezone.localtime(timezone.now()).isoformat(),
            },
            status=http_status,
        )
