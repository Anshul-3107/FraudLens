"""Display currency rates and conversational assistant endpoints."""
from django.utils import timezone
from rest_framework import permissions
from rest_framework.response import Response
from rest_framework.views import APIView

from ..serializers import RichieChatSerializer
from .request import logger, request_id


class ExchangeRatesView(APIView):
    """Provides cached real-time exchange rates against base USD.

    Refreshes from European Central Bank (Frankfurter API) with fallback to
    reliable benchmark rates, cached for 1 hour to handle network resilience.
    """
    permission_classes = [permissions.AllowAny]
    authentication_classes = []

    _CACHE_KEY = "fraudlens_exchange_rates_usd_v2"
    _CACHE_TTL_SECONDS = 3600

    def get(self, request):
        from ..fx import cached_rates

        payload = cached_rates(
            self._CACHE_KEY, lambda: self._fetch(request),
            lambda result: 300 if result["source"] == "fallback" else self._CACHE_TTL_SECONDS,
        )
        return Response(payload)

    def _fetch(self, request):
        from ..fx import FALLBACK, valid_rate
        from datetime import date, timedelta
        import json
        import urllib.request

        # Attempt to fetch live rates from ECB (Frankfurter API)
        rates = dict(FALLBACK)
        source = "fallback"

        try:
            req = urllib.request.Request(
                "https://api.frankfurter.dev/v1/latest?base=USD",
                headers={"User-Agent": "FraudLens-Backend/1.0"},
            )
            with urllib.request.urlopen(req, timeout=3.5) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                live_rates = data.get("rates", {})
                age = timezone.now().date() - date.fromisoformat(data["date"])
                if data["base"] != "USD" or not timedelta(0) <= age <= timedelta(days=7):
                    raise ValueError("Unexpected FX base or date")
                required = FALLBACK.keys() - {"USD"}
                if not all(valid_rate(live_rates.get(code)) for code in required):
                    raise ValueError("Incomplete FX quote")
                rates.update({code: live_rates[code] for code in required})
                source = "live_ecb"
        except Exception as exc:
            logger.warning("Exchange rate fallback type=%s request_id=%s", type(exc).__name__, request_id(request))

        payload = {
            "base": "USD",
            "rates": rates,
            "source": source,
            "updated_at": timezone.now().isoformat(),
        }

        return payload


class RichieChatView(APIView):
    """Conversational endpoint for Richie, the FraudLens AI assistant."""
    permission_classes = [permissions.IsAuthenticated]
    throttle_scope = "richie_chat"

    def post(self, request):
        serializer = RichieChatSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        message = serializer.validated_data["message"]
        history = serializer.validated_data["history"]
        from ..chat_service import ask_richie

        reply = ask_richie(
            user=request.user,
            user_message=message,
            chat_history=history,
        )

        return Response({
            "reply": reply,
            "sender": "richie",
            "timestamp": timezone.now().isoformat(),
        })
