"""Monta o resumo público (sem dados sensíveis) a partir do SQLite."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from snowfare import storage
from snowfare.catalog import Destination

TZ = ZoneInfo("America/Sao_Paulo")
PUBLIC_OFFER_FIELDS = ("price", "depart_date", "return_date", "airline", "stops", "link")


class NoDataError(RuntimeError):
    """Não há dados suficientes para publicar."""


def _public(o: dict) -> dict:
    return {k: o.get(k) for k in PUBLIC_OFFER_FIELDS}


def build_summary(con, cfg, destinations: list[Destination], mode: str, provider: str) -> dict:
    latest = storage.latest_query_date(con, cfg.origin, cfg.currency)
    if not latest:
        raise NoDataError("nenhum preço no banco para esta origem e moeda")
    mins = storage.daily_mins(con, cfg.origin, cfg.currency)
    today_offers = storage.offers_on(con, cfg.origin, cfg.currency, latest)
    if not today_offers:
        raise NoDataError(f"nenhuma oferta na consulta de {latest}")

    by_dest: dict[str, list[dict]] = {}
    for o in today_offers:
        by_dest.setdefault(o["destination"], []).append(o)

    items = []
    for d in destinations:
        series = mins.get(d.iata, [])
        offers = sorted(by_dest.get(d.iata, []), key=lambda o: o["price"])
        current = _public(offers[0]) if offers else None
        by_month: dict[str, dict] = {}
        for o in offers:
            m = o["depart_date"][:7]
            if m not in by_month:
                by_month[m] = _public(o)
        stats = None
        trend = None
        if series:
            vals = [p for _, p in series]
            stats = {"min": min(vals), "avg": round(sum(vals) / len(vals), 2), "max": max(vals),
                     "days": len(vals), "first_day": series[0][0]}
            if current:
                ref_day = (date.fromisoformat(latest) - timedelta(days=7)).isoformat()
                older = [p for dd, p in series if dd <= ref_day]
                if older:
                    trend = round((current["price"] / older[-1] - 1) * 100, 1)
        items.append({**d.to_public(), "current": current, "by_month": by_month,
                      "stats": stats, "trend_7d_pct": trend,
                      "is_historic_low": bool(current and stats and current["price"] <= stats["min"])})

    with_price = [i for i in items if i["current"]]
    if not with_price:
        raise NoDataError("nenhum destino com preço na última consulta")
    best = min(with_price, key=lambda i: i["current"]["price"])
    now = datetime.now(TZ)
    return {
        "generated_at": now.isoformat(timespec="seconds"),
        "query_date": latest,
        "mode": mode,
        "provider": provider,
        "origin": cfg.origin,
        "currency": cfg.currency,
        "target_price": cfg.target_price,
        "trip_length_days": [cfg.trip_min, cfg.trip_max],
        "adults": cfg.adults,
        "max_stops": cfg.max_stops,
        "travel_from": cfg.travel_from.isoformat(),
        "travel_to": cfg.travel_to.isoformat(),
        "best": {"iata": best["iata"], "city": best["city"], "country_name": best["country_name"],
                 "region": best["region"], **best["current"]},
        "destinations": sorted(items, key=lambda i: (i["current"] is None,
                                                     i["current"]["price"] if i["current"] else 0)),
    }


def build_history(con, cfg, destinations: list[Destination]) -> dict:
    mins = storage.daily_mins(con, cfg.origin, cfg.currency)
    wanted = {d.iata for d in destinations}
    return {"currency": cfg.currency,
            "series": {k: [[d, p] for d, p in v] for k, v in mins.items() if k in wanted}}
