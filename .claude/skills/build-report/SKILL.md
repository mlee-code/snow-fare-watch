---
name: build-report
description: Gera a planilha .xlsx e os gráficos PNG do snow-fare-watch a partir do SQLite. Use quando pedirem relatório, planilha ou gráficos.
---

# Gerar relatório

1. `PYTHONPATH=src .venv/bin/python -m snowfare report` (acrescente `--dry-run` para os dados de exemplo).
2. Saídas (ficam fora do git):
   - `reports/snow-fare-watch.xlsx`: abas "Melhores por destino", "Histórico", "Resumo por mês".
   - `reports/charts/evolucao.png`, `comparacao.png`, `melhor_mes.png`, `flutuacao.png`.
3. Abra pelo menos um PNG para conferir se o gráfico saiu legível.
4. Se der "sem dados", rode antes a skill `collect-prices`.

Código: `src/snowfare/report.py`.
