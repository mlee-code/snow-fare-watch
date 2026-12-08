"""Catálogo de destinos de neve e cálculo dos meses a buscar."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from snowfare.config import Config


@dataclass
class Destination:
    iata: str
    city: str
    country: str
    country_name: str = ""
    region: str = ""
    hemisphere: str = ""
    snow_months: list[int] = field(default_factory=lambda: list(range(1, 13)))
    snow_score: int = 0
    snow_note: str = ""
    lat: float | None = None
    lon: float | None = None

    def to_public(self) -> dict:
        return {
            "iata": self.iata, "city": self.city, "country": self.country,
            "country_name": self.country_name, "region": self.region,
            "hemisphere": self.hemisphere, "snow_months": self.snow_months,
            "snow_score": self.snow_score, "snow_note": self.snow_note,
            "lat": self.lat, "lon": self.lon,
        }


def load_catalog(root: Path) -> dict[str, Destination]:
    data = json.loads((root / "data" / "snow_destinations.json").read_text(encoding="utf-8"))
    return {d["iata"]: Destination(**d) for d in data["destinations"]}


def select_destinations(cfg: Config, catalog: dict[str, Destination]) -> list[Destination]:
    """fixed: aeroportos listados (ou países, se a lista estiver vazia); discover: catálogo inteiro."""
    countries = set(cfg.destination_countries)
    if cfg.mode == "fixed" and cfg.destination_airports:
        out = []
        for code in cfg.destination_airports:
            out.append(catalog.get(code) or Destination(iata=code, city=code, country="??"))
        return [d for d in out if d.iata != cfg.origin]
    return [d for d in catalog.values()
            if (not countries or d.country in countries) and d.iata != cfg.origin]


def search_months(dest: Destination, cfg: Config, today: date) -> list[tuple[int, int]]:
    """Meses (ano, mês) que estão na janela da viagem, na temporada de neve e não no passado."""
    start = max(cfg.travel_from, today)
    months = []
    y, m = start.year, start.month
    while (y, m) <= (cfg.travel_to.year, cfg.travel_to.month):
        if m in dest.snow_months:
            months.append((y, m))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return months
