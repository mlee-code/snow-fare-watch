"""Travelpayouts / Aviasales Data API (gratuita, preços de buscas recentes em cache).

Docs: https://support.travelpayouts.com/hc/en-us/articles/203956163
Endpoint usado: GET /aviasales/v3/prices_for_dates
"""
from __future__ import annotations

import logging
import time

from snowfare.net import HttpError, get_json
from snowfare.providers.base import Offer, Provider, ProviderError

log = logging.getLogger(__name__)

API_URL = "https://api.travelpayouts.com/aviasales/v3/prices_for_dates"
SITE = "https://www.aviasales.com"


def parse_response(payload: dict, currency: str) -> list[Offer]:
    if not isinstance(payload, dict) or not payload.get("success", False):
        raise ProviderError(f"resposta inesperada do Travelpayouts: {str(payload)[:200]}")
    offers = []
    for item in payload.get("data") or []:
        try:
            dep = str(item["departure_at"])[:10]
            ret = str(item.get("return_at") or "")[:10]
            if not ret:
                continue  # só ida e volta
            link = item.get("link") or ""
            offers.append(Offer(
                origin=item.get("origin_airport") or item["origin"],
                destination=item.get("destination_airport") or item["destination"],
                depart_date=dep,
                return_date=ret,
                price=float(item["price"]),
                currency=(payload.get("currency") or currency).upper(),
                airline=item.get("airline") or "",
                flight_number=str(item.get("flight_number") or ""),
                stops=max(int(item.get("transfers") or 0), int(item.get("return_transfers") or 0)),
                duration_min=int(item.get("duration") or 0),
                link=(SITE + link) if link.startswith("/") else link,
            ))
        except (KeyError, TypeError, ValueError) as exc:
            log.warning("item ignorado (formato inesperado): %s", exc)
    return offers


class TravelpayoutsProvider(Provider):
    name = "travelpayouts"

    def __init__(self, cfg):
        if not cfg.travelpayouts_token:
            raise ProviderError("TRAVELPAYOUTS_TOKEN vazio no .env")
        self.cfg = cfg
        self._last = 0.0

    def search(self, origin: str, destination: str, year: int, month: int) -> list[Offer]:
        wait = self.cfg.request_delay - (time.monotonic() - self._last)
        if wait > 0:
            time.sleep(wait)  # respeita o limite de requisições
        params = {
            "origin": origin,
            "destination": destination,
            "departure_at": f"{year:04d}-{month:02d}",
            "one_way": "false",
            "direct": "true" if self.cfg.max_stops == 0 else "false",
            "currency": self.cfg.currency.lower(),
            "sorting": "price",
            "unique": "false",
            "limit": 100,
        }
        try:
            payload = get_json(API_URL, params, {"X-Access-Token": self.cfg.travelpayouts_token},
                               cache_dir=self.cfg.root / "data" / "cache",
                               ttl_hours=self.cfg.cache_ttl_hours)
        except HttpError as exc:
            if exc.status in (401, 403):
                raise ProviderError("token do Travelpayouts recusado (confira TRAVELPAYOUTS_TOKEN)") from exc
            raise ProviderError(str(exc)) from exc
        finally:
            self._last = time.monotonic()
        return parse_response(payload, self.cfg.currency)
