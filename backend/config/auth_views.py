"""
Single-user passcode authentication endpoints using Django HttpOnly sessions.
"""
from django.conf import settings
from django.middleware.csrf import get_token
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from security.services import verify_passcode_with_lockout


def _is_auth_required() -> bool:
    return (not settings.DEBUG) or bool(getattr(settings, "APP_ACCESS_SECRET", ""))


class AuthStatusView(APIView):
    """GET /api/auth/status/ — Returns whether the browser session is unlocked."""

    permission_classes = [AllowAny]

    def get(self, request):
        auth_required = _is_auth_required()
        session_ok = bool(request.session.get("investtrack_authenticated", False))
        user_ok = bool(request.user and request.user.is_authenticated)
        authenticated = session_ok or user_ok or (not auth_required)

        # Ensure CSRF token cookie is issued for subsequent POST requests
        get_token(request)
        return Response(
            {
                "authenticated": authenticated,
                "auth_required": auth_required,
            },
            status=status.HTTP_200_OK,
        )


class AuthLoginView(APIView):
    """POST /api/auth/login/ — Verify single-user passcode and issue HttpOnly session."""

    permission_classes = [AllowAny]
    throttle_classes = []

    def post(self, request):
        configured_secret = getattr(settings, "APP_ACCESS_SECRET", "")
        if not configured_secret:
            return Response(
                {"detail": "APP_ACCESS_SECRET is not configured on the server."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        passcode = str(request.data.get("passcode") or "")
        result = verify_passcode_with_lockout(passcode, configured_secret)

        if result.outcome == "DB_ERROR":
            return Response(
                {"detail": "Authentication service temporarily unavailable."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        if result.outcome == "LOCKED":
            return Response(
                {
                    "detail": (
                        f"Too many failed passcode attempts. Try again in "
                        f"{result.retry_after_seconds} seconds."
                    ),
                    "retry_after_seconds": result.retry_after_seconds,
                },
                status=status.HTTP_429_TOO_MANY_REQUESTS,
                headers={"Retry-After": str(result.retry_after_seconds)},
            )

        if result.outcome != "AUTHENTICATED":
            return Response(
                {"detail": "Invalid passcode."},
                status=status.HTTP_403_FORBIDDEN,
            )

        request.session.cycle_key()
        request.session["investtrack_authenticated"] = True
        return Response({"authenticated": True}, status=status.HTTP_200_OK)


class AuthLogoutView(APIView):
    """POST /api/auth/logout/ — Flush the server-side session."""

    permission_classes = [AllowAny]

    def post(self, request):
        request.session.flush()
        return Response({"authenticated": False}, status=status.HTTP_200_OK)
