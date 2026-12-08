# snow-fare-watch

Monitor diário de passagens baratas para destinos de neve, saindo de um aeroporto configurável
(padrão GYN). Coleta preços (Travelpayouts), guarda o histórico em SQLite, alerta no Telegram, gera
planilha e gráficos e publica uma página estática no GitHub Pages.

Página: https://mlee-code.github.io/snow-fare-watch/ (GitHub Pages, branch `main`, pasta `/docs`)

## Regras
- **Origem, destinos, datas, moeda e preço-alvo mudam só no `config.env`.** Nunca coloque esses
  valores no código, nos testes de produção ou nos scripts.
- **O repositório é PÚBLICO.** Nunca faça commit de `.env`, tokens, chat id, `*.db`, `logs/`,
  `reports/` ou dados pessoais. Antes de commitar, confira `git status`.
- Em `docs/data/` só entra o resumo público gerado por `snowfare export`.
- A API Self-Service do Amadeus foi desativada em 07/2026; não a reintroduza. Novas fontes entram como
  um provider em `src/snowfare/providers/` (implemente `Provider.search` e registre em `get_provider`).
- Commits pequenos, em português, no formato `tipo: descrição` (feat, fix, docs, test, chore).

## Estrutura
- `config.env`: o que buscar · `.env`: segredos (fora do git) · `data/snow_destinations.json`: catálogo
- `src/snowfare/`: `config`, `catalog`, `net` (cache/retry), `storage` (SQLite), `alerts`, `telegram`,
  `summary`, `export`, `report`, `cli`
- `src/snowfare/providers/`: `travelpayouts` (real), `mock` (dry-run)
- `scripts/run_daily.sh`: job diário · `docs/`: página · `tests/`: pytest
- `.claude/skills/`: collect-prices, build-report, publish-site, explain-results

## Como rodar
```bash
PYTHONPATH=src .venv/bin/python -m snowfare check            # mostra o que será buscado
scripts/run_daily.sh --dry-run --no-publish                  # pipeline com dados de exemplo
scripts/run_daily.sh                                         # pipeline real + commit/push de docs/
.venv/bin/python -m pytest -q                                # testes
```
O `--dry-run` usa `data/prices-dryrun.db` e não envia alertas de preço.

## Job diário
- Cron do usuário (horário de Brasília):
  `CRON_TZ=America/Sao_Paulo` e
  `0 11 * * * /home/MLee/projects/snow-fare-watch/scripts/run_daily.sh >> /home/MLee/projects/snow-fare-watch/logs/cron.log 2>&1`
  (o cron do Ubuntu ignora `CRON_TZ` e usa o relógio do sistema em UTC: `0 11` = 08:00 em Brasília)
- Ordem: coleta → alertas → relatório → export → commit (`chore: atualiza preços AAAA-MM-DD`) →
  `git pull --rebase` → `git push`. Se a coleta ou o export falharem, não publica e manda alerta de
  falha no Telegram.
- Logs: `logs/run-AAAA-MM-DD.log` (30 dias) e `logs/cron.log`.
- Mudar o horário: `crontab -e` e edite `0 11` (em UTC = Brasília + 3h). Desligar: remova a linha do `run_daily.sh` com
  `crontab -e`.
- Alternativa: `.github/workflows/daily.yml` (manual por padrão; segredos nos GitHub Secrets).
