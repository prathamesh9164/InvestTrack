from datetime import datetime
from decimal import Decimal, InvalidOperation

from .base import BaseProviderClient, NormalizedNAV, ProviderError


class MFapiProvider(BaseProviderClient):
    """MFapi.in adapter for Indian mutual fund scheme lookup and NAV history."""

    provider_name = "MFAPI"
    base_url = "https://api.mfapi.in"

    def search_schemes(self, query: str) -> list[dict[str, str]]:
        url = f"{self.base_url}/mf/search"
        payload = self._request_json("GET", url, params={"q": query.strip()})
        if not isinstance(payload, list):
            raise ProviderError("INVALID_RESPONSE", "MFapi search response must be a list.")
        return [
            {
                "scheme_code": str(item.get("schemeCode", "")),
                "scheme_name": str(item.get("schemeName", "")),
            }
            for item in payload
            if isinstance(item, dict) and item.get("schemeCode")
        ]

    def get_latest_nav(self, scheme_code: str) -> NormalizedNAV:
        clean_code = scheme_code.strip()
        url = f"{self.base_url}/mf/{clean_code}/latest"
        payload = self._request_json("GET", url)
        entries = self._parse_scheme_payload(clean_code, payload)
        if not entries:
            raise ProviderError(
                "INVALID_RESPONSE",
                f"MFapi returned no latest NAV for scheme {clean_code}.",
            )
        return entries[0]

    def get_historical_nav(self, scheme_code: str) -> list[NormalizedNAV]:
        clean_code = scheme_code.strip()
        url = f"{self.base_url}/mf/{clean_code}"
        payload = self._request_json("GET", url)
        return self._parse_scheme_payload(clean_code, payload)

    def _parse_scheme_payload(self, scheme_code: str, payload: dict) -> list[NormalizedNAV]:
        if not isinstance(payload, dict):
            raise ProviderError("INVALID_RESPONSE", "MFapi payload must be a JSON object.")
        meta = payload.get("meta") or {}
        scheme_name = str(meta.get("scheme_name") or "").strip()
        returned_code = str(meta.get("scheme_code") or "").strip()
        if returned_code and returned_code != scheme_code:
            raise ProviderError(
                "INVALID_RESPONSE",
                f"MFapi scheme code mismatch: expected {scheme_code}, got {returned_code}.",
            )

        rows = payload.get("data") or []
        if not isinstance(rows, list):
            raise ProviderError("INVALID_RESPONSE", "MFapi 'data' field must be a list.")

        parsed: list[NormalizedNAV] = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            date_str = str(row.get("date") or "").strip()
            nav_str = str(row.get("nav") or "").strip()
            try:
                nav_date = datetime.strptime(date_str, "%d-%m-%Y").date()
                nav_val = Decimal(nav_str)
            except (ValueError, InvalidOperation):
                continue

            parsed.append(
                NormalizedNAV(
                    scheme_code=scheme_code,
                    scheme_name=scheme_name,
                    nav_date=nav_date,
                    nav=nav_val,
                    data_source="MFAPI",
                )
            )
        return parsed
