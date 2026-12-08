"""Dados de exemplo determinísticos, para o modo --dry-run (sem chaves de API)."""
from __future__ import annotations

import calendar
import hashlib
import math
import random
from datetime import date

from snowfare.providers.base import Offer, Provider

AIRLINES = ["LA", "G3", "AD", "AR", "CM", "AC", "UA", "AA", "DL"]
BASE = {"S": 2400, "N": 5600}


def _seed(*parts) -> int:
    return int(hashlib.sha256("|".join(map(str, parts)).encode()).hexdigest()[:12], 16)


class MockProvider(Provider):
    name = "mock"

    def __init__(self, cfg, catalog=None, query_date: date | None = None):
        self.cfg = cfg
        self.catalog = catalog or {}
        self.query_date = query_date or date.today()

    def search(self, origin: str, destination: str, year: int, month: int) -> list[Offer]:
        dest = self.catalog.get(destination)
        hemi = getattr(dest, "hemisphere", "") or "S"
        rng = random.Random(_seed(origin, destination, year, month, self.query_date))
        base = BASE.get(hemi, 7000) * (0.75 + (_seed(destination) % 60) / 100)
        peak = 1.18 if month in (7, 12, 1) else 1.0           # alta temporada
        days = self.query_date.toordinal()
        wave = 1 + 0.08 * math.sin(days / 5 + _seed(destination) % 7)
        last_day = calendar.monthrange(year, month)[1]
        offers = []
        for _ in range(6):
            dep = date(year, month, rng.randint(1, last_day))
            length = rng.randint(self.cfg.trip_min, self.cfg.trip_max)
            ret = date.fromordinal(dep.toordinal() + length)
            price = round(base * peak * wave * rng.uniform(0.85, 1.25), 0)
            airline = rng.choice(AIRLINES)
            offers.append(Offer(
                origin=origin, destination=destination,
                depart_date=dep.isoformat(), return_date=ret.isoformat(),
                price=price, currency=self.cfg.currency, airline=airline,
                flight_number=str(rng.randint(100, 9999)), stops=rng.randint(0, 2),
                duration_min=rng.randint(300, 1800), link="",
            ))
        return offers
