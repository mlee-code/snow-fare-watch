"""Carrega a configuração de config.env + .env + variáveis de ambiente.

Ordem de prioridade (a última vence): config.env < .env < ambiente.
Nada de origem, destino, datas ou preço fica fixo no código.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class ConfigError(ValueError):
    """Configuração inválida."""


def parse_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        key = key.strip()
        if key.startswith("export "):
            key = key[len("export "):].strip()
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in "\"'":
            val = val[1:-1]
        values[key] = val
    return values


def _list(value: str) -> list[str]:
    return [v.strip().upper() for v in value.split(",") if v.strip()]


@dataclass
class Config:
    origin: str
    mode: str
    destination_countries: list[str]
    destination_airports: list[str]
    travel_from: date
    travel_to: date
    trip_min: int
    trip_max: int
    adults: int
    max_stops: int
    currency: str
    target_price: float
    alert_drop_pct: float
    provider: str
    travelpayouts_token: str = field(default="", repr=False)
    telegram_bot_token: str = field(default="", repr=False)
    telegram_chat_id: str = field(default="", repr=False)
    request_delay: float = 1.0
    cache_ttl_hours: float = 12.0
    root: Path = ROOT

    @property
    def telegram_enabled(self) -> bool:
        return bool(self.telegram_bot_token and self.telegram_chat_id)


IATA = re.compile(r"^[A-Z]{3}$")


def _int(raw: dict[str, str], key: str, default: str) -> int:
    try:
        return int(raw.get(key) or default)
    except ValueError as exc:
        raise ConfigError(f"{key} deve ser um número inteiro (recebido: {raw.get(key)!r})") from exc


def _float(raw: dict[str, str], key: str, default: str) -> float:
    try:
        return float((raw.get(key) or default).replace(",", "."))
    except ValueError as exc:
        raise ConfigError(f"{key} deve ser um número (recebido: {raw.get(key)!r})") from exc


def _date(raw: dict[str, str], key: str) -> date:
    try:
        return date.fromisoformat(raw.get(key, ""))
    except ValueError as exc:
        raise ConfigError(f"{key} deve estar no formato AAAA-MM-DD (recebido: {raw.get(key)!r})") from exc


def build_config(raw: dict[str, str], root: Path = ROOT) -> Config:
    origin = raw.get("ORIGIN", "").strip().upper()
    if not IATA.match(origin):
        raise ConfigError(f"ORIGIN deve ser um código IATA de 3 letras (recebido: {origin!r})")

    mode = (raw.get("MODE") or "fixed").strip().lower()
    if mode not in ("fixed", "discover"):
        raise ConfigError(f"MODE deve ser 'fixed' ou 'discover' (recebido: {mode!r})")

    airports = _list(raw.get("DESTINATION_AIRPORTS", ""))
    bad = [a for a in airports if not IATA.match(a)]
    if bad:
        raise ConfigError(f"DESTINATION_AIRPORTS tem códigos inválidos: {', '.join(bad)}")

    travel_from = _date(raw, "TRAVEL_FROM")
    travel_to = _date(raw, "TRAVEL_TO")
    if travel_from > travel_to:
        raise ConfigError("TRAVEL_FROM deve ser anterior a TRAVEL_TO")

    trip = (raw.get("TRIP_LENGTH_DAYS") or "7-14").replace(" ", "")
    m = re.match(r"^(\d+)(?:-(\d+))?$", trip)
    if not m:
        raise ConfigError(f"TRIP_LENGTH_DAYS deve ser 'N' ou 'MIN-MAX' (recebido: {trip!r})")
    trip_min = int(m.group(1))
    trip_max = int(m.group(2) or m.group(1))
    if trip_min < 1 or trip_min > trip_max:
        raise ConfigError("TRIP_LENGTH_DAYS inválido: o mínimo deve ser >= 1 e <= máximo")

    currency = (raw.get("CURRENCY") or "BRL").strip().upper()
    if not IATA.match(currency):
        raise ConfigError(f"CURRENCY deve ter 3 letras (recebido: {currency!r})")

    adults = _int(raw, "ADULTS", "1")
    if not 1 <= adults <= 9:
        raise ConfigError("ADULTS deve estar entre 1 e 9")
    max_stops = _int(raw, "MAX_STOPS", "2")
    if max_stops < 0:
        raise ConfigError("MAX_STOPS não pode ser negativo")
    target = _float(raw, "TARGET_PRICE", "0")
    if target <= 0:
        raise ConfigError("TARGET_PRICE deve ser maior que zero")

    provider = (raw.get("PROVIDER") or "travelpayouts").strip().lower()

    return Config(
        origin=origin,
        mode=mode,
        destination_countries=_list(raw.get("DESTINATION_COUNTRIES", "")),
        destination_airports=airports,
        travel_from=travel_from,
        travel_to=travel_to,
        trip_min=trip_min,
        trip_max=trip_max,
        adults=adults,
        max_stops=max_stops,
        currency=currency,
        target_price=target,
        alert_drop_pct=_float(raw, "ALERT_DROP_PCT", "15"),
        provider=provider,
        travelpayouts_token=raw.get("TRAVELPAYOUTS_TOKEN", "").strip(),
        telegram_bot_token=raw.get("TELEGRAM_BOT_TOKEN", "").strip(),
        telegram_chat_id=raw.get("TELEGRAM_CHAT_ID", "").strip(),
        request_delay=_float(raw, "REQUEST_DELAY_SECONDS", "1.0"),
        cache_ttl_hours=_float(raw, "CACHE_TTL_HOURS", "12"),
        root=root,
    )


def load_raw(root: Path = ROOT) -> dict[str, str]:
    raw: dict[str, str] = {}
    raw.update(parse_env_file(root / "config.env"))
    raw.update(parse_env_file(root / ".env"))
    raw.update({k: v for k, v in os.environ.items() if k.isupper()})
    return raw


def load_config(root: Path = ROOT, overrides: dict[str, str] | None = None) -> Config:
    raw = load_raw(root)
    if overrides:
        raw.update(overrides)
    return build_config(raw, root)
