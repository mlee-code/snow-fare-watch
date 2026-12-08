"""Regras de alerta: abaixo do alvo, menor valor histórico e queda em relação à média."""
from __future__ import annotations

from dataclasses import dataclass, field

MIN_HISTORY_DAYS = 3  # dias anteriores necessários para comparar com histórico/média


@dataclass
class Alert:
    destination: str
    offer: dict
    reasons: list[str] = field(default_factory=list)
    prev_min: float | None = None
    prev_avg: float | None = None

    @property
    def key(self) -> str:
        o = self.offer
        return "|".join([o["origin"], o["destination"], o["depart_date"], o["return_date"],
                         o.get("airline") or "", str(round(o["price"]))])


def evaluate(today_offers: list[dict], history: dict[str, list[tuple[str, float]]], today: str,
             target_price: float, drop_pct: float) -> list[Alert]:
    """today_offers: ofertas da consulta de hoje; history: menores preços diários por destino."""
    best: dict[str, dict] = {}
    for o in today_offers:
        cur = best.get(o["destination"])
        if cur is None or o["price"] < cur["price"]:
            best[o["destination"]] = o

    alerts = []
    for dest, offer in sorted(best.items()):
        price = offer["price"]
        prev = [p for d, p in history.get(dest, []) if d < today]
        alert = Alert(dest, offer)
        if price <= target_price:
            alert.reasons.append("below_target")
        if len(prev) >= MIN_HISTORY_DAYS:
            alert.prev_min = min(prev)
            alert.prev_avg = sum(prev) / len(prev)
            if price < alert.prev_min:
                alert.reasons.append("historic_low")
            if price <= alert.prev_avg * (1 - drop_pct / 100):
                alert.reasons.append("drop")
        if alert.reasons:
            alerts.append(alert)
    return alerts


REASON_TEXT = {
    "below_target": "abaixo do preço-alvo",
    "historic_low": "menor preço já visto",
    "drop": "queda em relação à média",
}


def format_alert(alert: Alert, currency: str, city: str = "") -> str:
    o = alert.offer
    lines = [
        f"❄️ {o['origin']} → {o['destination']}{f' ({city})' if city else ''}",
        f"{currency} {o['price']:,.0f} ida e volta por pessoa".replace(",", "."),
        f"{o['depart_date']} → {o['return_date']} · {o.get('airline') or '?'} · {o.get('stops', 0)} escala(s)",
        "Motivo: " + ", ".join(REASON_TEXT[r] for r in alert.reasons),
    ]
    if alert.prev_avg:
        lines.append(f"Média anterior: {currency} {alert.prev_avg:,.0f}".replace(",", "."))
    if o.get("link"):
        lines.append(o["link"])
    return "\n".join(lines)
