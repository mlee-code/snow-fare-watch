"""Planilha .xlsx e gráficos PNG em reports/, gerados a partir do SQLite."""
from __future__ import annotations

from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.dates import DateFormatter  # noqa: E402
from openpyxl import Workbook  # noqa: E402
from openpyxl.styles import Font, PatternFill  # noqa: E402
from openpyxl.utils import get_column_letter  # noqa: E402

from snowfare import storage  # noqa: E402

# Paleta categórica validada (ordem fixa; a cor segue o destino, nunca a posição no ranking)
PALETTE = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
INK, INK2, GRID, BASE = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
MONTHS = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


def color_map(codes: list[str]) -> dict[str, str]:
    return {c: (PALETTE[i] if i < len(PALETTE) else "#9c9c9c") for i, c in enumerate(codes)}


def _style(ax, title: str, ylabel: str = "") -> None:
    ax.set_title(title, loc="left", color=INK, fontsize=12, fontweight="bold", pad=12)
    ax.set_ylabel(ylabel, color=INK2)
    ax.tick_params(colors=INK2, labelsize=9)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(BASE)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def write_xlsx(summary: dict, rows: list[dict], path: Path) -> None:
    wb = Workbook()
    head_fill = PatternFill("solid", fgColor="DCE9F9")
    cur = summary["currency"]

    ws = wb.active
    ws.title = "Melhores por destino"
    ws.append(["Destino", "Cidade", "País", "Estação", f"Preço ({cur})", "Ida", "Volta", "Cia",
               "Escalas", f"Mín. histórico ({cur})", f"Média ({cur})", f"Máx. ({cur})",
               "Tendência 7d (%)", "Nota da neve", "Link"])
    for d in summary["destinations"]:
        c, s = d["current"] or {}, d["stats"] or {}
        ws.append([d["iata"], d["city"], d["country_name"], d["region"], c.get("price"),
                   c.get("depart_date"), c.get("return_date"), c.get("airline"), c.get("stops"),
                   s.get("min"), s.get("avg"), s.get("max"), d["trend_7d_pct"], d["snow_score"],
                   c.get("link")])

    ws2 = wb.create_sheet("Histórico")
    ws2.append(["Dia da consulta", "Destino", "Ida", "Volta", f"Preço ({cur})", "Moeda", "Cia",
                "Escalas", "Voo"])
    for r in rows:
        ws2.append([r["query_date"], r["destination"], r["depart_date"], r["return_date"],
                    r["price"], r["currency"], r["airline"], r["stops"], r["flight_number"]])

    ws3 = wb.create_sheet("Resumo por mês")
    ws3.append(["Mês de ida", "Destino", f"Menor ({cur})", f"Média ({cur})", f"Maior ({cur})",
                "Ofertas"])
    agg: dict[tuple[str, str], list[float]] = defaultdict(list)
    for r in rows:
        agg[(r["depart_date"][:7], r["destination"])].append(r["price"])
    for (month, dest), vals in sorted(agg.items()):
        ws3.append([month, dest, min(vals), round(sum(vals) / len(vals), 2), max(vals), len(vals)])

    for sheet in wb.worksheets:
        for cell in sheet[1]:
            cell.font = Font(bold=True)
            cell.fill = head_fill
        sheet.freeze_panes = "A2"
        for i, col in enumerate(sheet.columns, 1):
            width = max(len(str(c.value or "")) for c in list(col)[:200])
            sheet.column_dimensions[get_column_letter(i)].width = min(max(10, width + 2), 45)
        for row in sheet.iter_rows(min_row=2):
            for cell in row:
                if isinstance(cell.value, float):
                    cell.number_format = "#,##0"
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)


def write_charts(summary: dict, history: dict, rows: list[dict], out: Path) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    cur = summary["currency"]
    dests = [d for d in summary["destinations"]]
    codes = [d["iata"] for d in sorted(dests, key=lambda d: d["iata"])]
    colors = color_map(codes)
    files = []
    plt.rcParams.update({"font.family": "DejaVu Sans", "figure.dpi": 110})

    # 1) Evolução do menor preço diário por destino
    fig, ax = plt.subplots(figsize=(10, 5))
    from datetime import date as _d
    for code in codes:
        pts = history["series"].get(code)
        if not pts:
            continue
        xs = [_d.fromisoformat(p[0]) for p in pts]
        ax.plot(xs, [p[1] for p in pts], color=colors[code], linewidth=2, label=code)
    ax.xaxis.set_major_formatter(DateFormatter("%d/%m"))
    ax.axhline(summary["target_price"], color=INK2, linestyle="--", linewidth=1)
    ax.annotate(f"alvo {cur} {summary['target_price']:,.0f}".replace(",", "."),
                xy=(0, summary["target_price"]), xycoords=("axes fraction", "data"),
                xytext=(4, 4), textcoords="offset points", color=INK2, fontsize=8)
    _style(ax, f"Evolução do menor preço por destino ({cur}, ida e volta)")
    ax.legend(frameon=False, ncol=min(8, len(codes)), fontsize=8, loc="upper left",
              bbox_to_anchor=(0, -0.08))
    fig.tight_layout()
    files.append(out / "evolucao.png")
    fig.savefig(files[-1])
    plt.close(fig)

    # 2) Comparação do menor preço atual entre destinos
    with_price = sorted([d for d in dests if d["current"]], key=lambda d: d["current"]["price"])
    fig, ax = plt.subplots(figsize=(10, 0.45 * len(with_price) + 1.5))
    labels = [f"{d['iata']} · {d['city']}" for d in with_price][::-1]
    vals = [d["current"]["price"] for d in with_price][::-1]
    ax.barh(labels, vals, color=PALETTE[0], height=0.6)
    for y, v in enumerate(vals):
        ax.text(v, y, f"  {v:,.0f}".replace(",", "."), va="center", color=INK, fontsize=8)
    ax.axvline(summary["target_price"], color=INK2, linestyle="--", linewidth=1)
    _style(ax, f"Menor preço atual por destino ({cur})")
    ax.grid(axis="y", visible=False)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    fig.tight_layout()
    files.append(out / "comparacao.png")
    fig.savefig(files[-1])
    plt.close(fig)

    # 3) Melhor mês para viajar (menor preço por mês de ida, histórico todo)
    by_month: dict[str, float] = {}
    for r in rows:
        m = r["depart_date"][:7]
        by_month[m] = min(by_month.get(m, float("inf")), r["price"])
    months = sorted(by_month)
    fig, ax = plt.subplots(figsize=(10, 4.5))
    labels = [f"{MONTHS[int(m[5:]) - 1]}/{m[2:4]}" for m in months]
    ax.bar(labels, [by_month[m] for m in months], color=PALETTE[0], width=0.6)
    if months:
        best_m = min(months, key=lambda m: by_month[m])
        i = months.index(best_m)
        ax.text(i, by_month[best_m], f"{by_month[best_m]:,.0f}\nmelhor".replace(",", "."),
                ha="center", va="bottom", color=INK, fontsize=8)
    _style(ax, f"Menor preço por mês de ida ({cur})")
    fig.tight_layout()
    files.append(out / "melhor_mes.png")
    fig.savefig(files[-1])
    plt.close(fig)

    # 4) Flutuação: faixa mín–máx com a média
    stats = sorted([d for d in dests if d["stats"]], key=lambda d: d["stats"]["min"])
    fig, ax = plt.subplots(figsize=(10, 0.45 * len(stats) + 1.5))
    for y, d in enumerate(stats[::-1]):
        s = d["stats"]
        ax.plot([s["min"], s["max"]], [y, y], color=colors.get(d["iata"], PALETTE[0]),
                linewidth=6, solid_capstyle="round", alpha=0.45)
        ax.plot([s["avg"]], [y], "o", color=colors.get(d["iata"], PALETTE[0]), markersize=8,
                markeredgecolor="white", markeredgewidth=2)
    ax.set_yticks(range(len(stats)))
    ax.set_yticklabels([f"{d['iata']} · {d['city']}" for d in stats[::-1]])
    _style(ax, f"Flutuação do menor preço diário: mín – máx, ponto = média ({cur})")
    ax.grid(axis="y", visible=False)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    fig.tight_layout()
    files.append(out / "flutuacao.png")
    fig.savefig(files[-1])
    plt.close(fig)
    return files


def build(con, cfg, summary: dict, history: dict, reports_dir: Path) -> list[Path]:
    rows = storage.all_prices(con, cfg.origin, cfg.currency)
    xlsx = reports_dir / "snow-fare-watch.xlsx"
    write_xlsx(summary, rows, xlsx)
    return [xlsx, *write_charts(summary, history, rows, reports_dir / "charts")]
