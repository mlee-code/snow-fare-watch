"""Interface comum das fontes de preço."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date


class ProviderError(RuntimeError):
    """Erro da fonte de preços (chave inválida, API fora do ar, resposta inesperada)."""


@dataclass
class Offer:
    origin: str
    destination: str
    depart_date: str          # AAAA-MM-DD
    return_date: str          # AAAA-MM-DD
    price: float              # por pessoa, ida e volta
    currency: str
    airline: str = ""
    flight_number: str = ""
    stops: int = 0            # maior número de escalas entre ida e volta
    duration_min: int = 0
    link: str = ""

    @property
    def trip_days(self) -> int:
        return (date.fromisoformat(self.return_date) - date.fromisoformat(self.depart_date)).days

    def to_dict(self) -> dict:
        return asdict(self)


class Provider:
    name = "base"

    def search(self, origin: str, destination: str, year: int, month: int) -> list[Offer]:
        """Ofertas de ida e volta com partida no mês informado."""
        raise NotImplementedError


def filter_offers(offers: list[Offer], cfg, today: date) -> list[Offer]:
    """Aplica janela de datas, duração da viagem e máximo de escalas do config."""
    out = []
    for o in offers:
        try:
            dep = date.fromisoformat(o.depart_date)
            ret = date.fromisoformat(o.return_date)
        except ValueError:
            continue
        if o.price <= 0 or dep < today or dep < cfg.travel_from or ret > cfg.travel_to + _grace(cfg):
            continue
        if not cfg.trip_min <= (ret - dep).days <= cfg.trip_max:
            continue
        if o.stops > cfg.max_stops:
            continue
        out.append(o)
    return out


def _grace(cfg):
    # A volta pode cair até TRIP_LENGTH máximo depois do fim da janela.
    from datetime import timedelta
    return timedelta(days=cfg.trip_max)
