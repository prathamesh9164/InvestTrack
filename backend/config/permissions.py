"""
Custom permissions for InvestTrack single-owner private deployment.
"""
import hmac
from django.conf import settings
from rest_framework.permissions import BasePermission


class PrivateOwnerPermission(BasePermission):
    """
    Protects financial endpoints when deployed online.

    Requests are permitted when ANY of the following holds:
    1. An authenticated Django session from single-user passcode login
       (`request.session['investtrack_authenticated'] == True`) or Django user.
    2. A valid `X-API-Key` header matching `settings.INVESTTRACK_API_KEY`.
    3. Local development (`DEBUG=True`) with neither `INVESTTRACK_API_KEY`
       nor `APP_ACCESS_SECRET` configured.
    """

    def has_permission(self, request, view):
        if request.user and request.user.is_authenticated:
            return True

        if request.session.get("investtrack_authenticated") is True:
            return True

        configured_key = getattr(settings, "INVESTTRACK_API_KEY", "")
        provided_key = request.headers.get("X-API-Key", "")
        if configured_key:
            return bool(provided_key) and hmac.compare_digest(provided_key, configured_key)

        has_passcode = bool(getattr(settings, "APP_ACCESS_SECRET", ""))
        return bool(settings.DEBUG) and not has_passcode
