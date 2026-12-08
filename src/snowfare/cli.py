"""Linha de comando: python -m snowfare <comando> [--dry-run].

Comandos: check, collect, alerts, report, export, explain, notify-failure, test-telegram.
--dry-run usa dados de exemplo (provider mock) e um banco separado (data/prices-dryrun.db).
"""
from __future__ import annotations

import argparse
import logging
import sys
from datetime import date, datetime, timedelta
from types import SimpleNamespace

from snowfare import alerts as alert_rules
from snowfare import storage, telegram
from snowfare.catalog import load_catalog, search_months, select_destinations
from snowfare.config import ROOT, ConfigError, load_config, load_raw
from snowfare.providers import ProviderError, get_provider
from snowfare.providers.base import filter_offers
from snowfare.providers.mock import MockProvider
from snowfare.summary import TZ, NoDataError, build_history, build_summary

log = logging.getLogger("snowfare")
BACKFILL_DAYS = 30


class Ctx:
    def __init__(self, dry_run: bool):
        self.cfg = load_config()
        self.dry_run = dry_run or self.cfg.provider == "mock"
        self.provider_name = "mock" if self.dry_run else self.cfg.provider
        self.catalog = load_catalog(self.cfg.root)
        self.destinations = select_destinations(self.cfg, self.catalog)
        db = "prices-dryrun.db" if self.dry_run else "prices.db"
        self.con = storage.connect(self.cfg.root / "data" / db)

    @property
    def mode(self) -> str:
        return "dry-run" if self.dry_run else "live"


def today_local() -> date:
    return datetime.now(TZ).date()


# ---------------------------------------------------------------- collect
def _collect_once(ctx: Ctx, provider, query_date: date) -> tuple[int, int, int]:
    cfg = ctx.cfg
    run_id = storage.start_run(ctx.con, datetime.now(TZ).isoformat(timespec="seconds"),
                               query_date.isoformat(), ctx.provider_name)
    queries = errors = 0
    offers = []
    for dest in ctx.destinations:
        for year, month in search_months(dest, cfg, query_date):
            queries += 1
            try:
                found = provider.search(cfg.origin, dest.iata, year, month)
            except ProviderError as exc:
                errors += 1
                log.error("%s→%s %04d-%02d: %s", cfg.origin, dest.iata, year, month, exc)
                if "token" in str(exc).lower():
                    raise  # chave inválida: não adianta continuar
                continue
            kept = filter_offers(found, cfg, query_date)
            log.info("%s→%s %04d-%02d: %d ofertas (%d após filtros)", cfg.origin, dest.iata,
                     year, month, len(found), len(kept))
            offers.extend(kept)
    storage.insert_offers(ctx.con, run_id, datetime.now(TZ).isoformat(timespec="seconds"),
                          query_date.isoformat(), ctx.provider_name, offers)
    ok = bool(offers) and errors < queries
    storage.finish_run(ctx.con, run_id, "ok" if ok else "failed", len(offers), errors)
    return queries, errors, len(offers)


def cmd_collect(ctx: Ctx, args) -> int:
    today = today_local()
    if not ctx.destinations:
        raise ConfigError("nenhum destino selecionado (confira MODE, DESTINATION_AIRPORTS e DESTINATION_COUNTRIES)")
    if not any(search_months(d, ctx.cfg, today) for d in ctx.destinations):
        raise ConfigError("nenhum destino tem mês de neve dentro de TRAVEL_FROM..TRAVEL_TO a partir de hoje")

    if ctx.dry_run:
        if storage.latest_query_date(ctx.con, ctx.cfg.origin, ctx.cfg.currency) is None:
            log.info("dry-run: criando %d dias de histórico de exemplo", BACKFILL_DAYS)
            for k in range(BACKFILL_DAYS, 0, -1):
                day = today - timedelta(days=k)
                _collect_once(ctx, MockProvider(ctx.cfg, ctx.catalog, day), day)
        provider = MockProvider(ctx.cfg, ctx.catalog, today)
    else:
        provider = get_provider(ctx.provider_name, ctx.cfg)

    queries, errors, n = _collect_once(ctx, provider, today)
    log.info("coleta: %d consultas, %d erros, %d ofertas salvas", queries, errors, n)
    if n == 0:
        log.error("coleta sem nenhuma oferta válida; nada será publicado")
        return 3
    if errors == queries:
        log.error("todas as consultas falharam")
        return 3
    return 0


# ---------------------------------------------------------------- alerts
def cmd_alerts(ctx: Ctx, args) -> int:
    cfg = ctx.cfg
    day = storage.latest_query_date(ctx.con, cfg.origin, cfg.currency)
    if not day:
        log.warning("sem dados para avaliar alertas")
        return 0
    found = alert_rules.evaluate(storage.offers_on(ctx.con, cfg.origin, cfg.currency, day),
                                 storage.daily_mins(ctx.con, cfg.origin, cfg.currency),
                                 day, cfg.target_price, cfg.alert_drop_pct)
    sent = skipped = 0
    for a in found:
        if storage.alert_already_sent(ctx.con, a.key):
            skipped += 1
            continue
        city = ctx.catalog[a.destination].city if a.destination in ctx.catalog else ""
        text = alert_rules.format_alert(a, cfg.currency, city)
        if ctx.dry_run:
            log.info("[dry-run] alerta (não enviado):\n%s", text)
            continue
        if telegram.send(cfg, text):
            storage.mark_alert_sent(ctx.con, a.key, datetime.now(TZ).isoformat(timespec="seconds"),
                                    a.destination, a.offer["price"], ",".join(a.reasons))
            sent += 1
    log.info("alertas: %d encontrados, %d enviados, %d repetidos ignorados", len(found), sent, skipped)
    return 0


# ---------------------------------------------------------------- report / export
def _summary(ctx: Ctx) -> tuple[dict, dict]:
    return (build_summary(ctx.con, ctx.cfg, ctx.destinations, ctx.mode, ctx.provider_name),
            build_history(ctx.con, ctx.cfg, ctx.destinations))


def cmd_report(ctx: Ctx, args) -> int:
    from snowfare import report
    summary, history = _summary(ctx)
    for p in report.build(ctx.con, ctx.cfg, summary, history, ctx.cfg.root / "reports"):
        log.info("gerado %s", p.relative_to(ctx.cfg.root))
    return 0


def cmd_export(ctx: Ctx, args) -> int:
    from snowfare.export import export
    summary, history = _summary(ctx)
    for p in export(summary, history, ctx.cfg.root / "docs" / "data"):
        log.info("exportado %s", p.relative_to(ctx.cfg.root))
    return 0


def cmd_explain(ctx: Ctx, args) -> int:
    summary, _ = _summary(ctx)
    cur = summary["currency"]
    fmt = lambda v: f"{cur} {v:,.0f}".replace(",", ".")  # noqa: E731
    b = summary["best"]
    lines = [f"Dados de {summary['query_date']} ({summary['mode']}), saindo de {summary['origin']}.",
             f"Melhor preço: {b['city']} ({b['iata']}) por {fmt(b['price'])}, "
             f"{b['depart_date']} → {b['return_date']}, {b['airline']}, {b['stops']} escala(s)."]
    below = [d for d in summary["destinations"] if d["current"] and d["current"]["price"] <= summary["target_price"]]
    lines.append(f"Abaixo do alvo ({fmt(summary['target_price'])}): "
                 + (", ".join(f"{d['iata']} {fmt(d['current']['price'])}" for d in below) or "nenhum"))
    for d in summary["destinations"][:5]:
        if not d["current"]:
            continue
        t = d["trend_7d_pct"]
        trend = "sem tendência" if t is None else f"{'+' if t > 0 else ''}{t}% em 7 dias"
        lines.append(f"- {d['iata']} {d['city']}: {fmt(d['current']['price'])}, "
                     f"mín. histórico {fmt(d['stats']['min'])}, {trend}, neve {d['snow_score']}/5")
    months: dict[str, float] = {}
    for d in summary["destinations"]:
        for m, o in d["by_month"].items():
            months[m] = min(months.get(m, float("inf")), o["price"])
    if months:
        m = min(months, key=months.get)
        lines.append(f"Mês de ida mais barato agora: {m} ({fmt(months[m])}).")
    print("\n".join(lines))
    return 0


def cmd_check(ctx: Ctx, args) -> int:
    cfg = ctx.cfg
    today = today_local()
    print(f"origem={cfg.origin} modo={cfg.mode} provider={ctx.provider_name} moeda={cfg.currency} "
          f"alvo={cfg.target_price:.0f} janela={cfg.travel_from}..{cfg.travel_to} "
          f"duração={cfg.trip_min}-{cfg.trip_max}d escalas<={cfg.max_stops}")
    for d in ctx.destinations:
        months = ", ".join(f"{y}-{m:02d}" for y, m in search_months(d, cfg, today)) or "fora da temporada"
        print(f"  {d.iata} {d.city} ({d.country}): {months}")
    print(f"travelpayouts_token={'ok' if cfg.travelpayouts_token else 'VAZIO'} "
          f"telegram={'ok' if cfg.telegram_enabled else 'VAZIO'}")
    return 0


def cmd_test_telegram(ctx: Ctx, args) -> int:
    return 0 if telegram.send(ctx.cfg, "✅ snow-fare-watch: teste de alerta") else 1


# ---------------------------------------------------------------- failure alert (não valida o config)
def cmd_notify_failure(args) -> int:
    raw = load_raw(ROOT)
    cfg = SimpleNamespace(telegram_bot_token=raw.get("TELEGRAM_BOT_TOKEN", "").strip(),
                          telegram_chat_id=raw.get("TELEGRAM_CHAT_ID", "").strip())
    cfg.telegram_enabled = bool(cfg.telegram_bot_token and cfg.telegram_chat_id)
    prefix = "[dry-run] " if args.dry_run else ""
    text = (f"⚠️ {prefix}snow-fare-watch falhou na etapa '{args.stage}' "
            f"em {datetime.now(TZ):%Y-%m-%d %H:%M}.\n{args.message}\nNada foi publicado.")
    log.info("alerta de falha:\n%s", text)
    return 0 if telegram.send(cfg, text) else 1


COMMANDS = {"check": cmd_check, "collect": cmd_collect, "alerts": cmd_alerts,
            "report": cmd_report, "export": cmd_export, "explain": cmd_explain,
            "test-telegram": cmd_test_telegram}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="snowfare")
    parser.add_argument("command", choices=[*COMMANDS, "notify-failure"])
    parser.add_argument("--dry-run", action="store_true", help="dados de exemplo, sem chaves de API")
    parser.add_argument("--stage", default="?")
    parser.add_argument("--message", default="")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s", stream=sys.stderr)

    if args.command == "notify-failure":
        return cmd_notify_failure(args)
    try:
        ctx = Ctx(args.dry_run)
        return COMMANDS[args.command](ctx, args)
    except ConfigError as exc:
        log.error("configuração inválida: %s", exc)
        return 2
    except ProviderError as exc:
        log.error("fonte de preços: %s", exc)
        return 3
    except NoDataError as exc:
        log.error("sem dados: %s", exc)
        return 4
