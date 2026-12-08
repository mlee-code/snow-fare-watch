---
name: publish-site
description: Atualiza docs/data, faz commit e push e verifica o GitHub Pages do snow-fare-watch. Use quando pedirem para publicar ou atualizar o site.
---

# Publicar o site

1. Caminho completo (coleta → alertas → relatório → export → commit/push):
   `scripts/run_daily.sh` (ou `scripts/run_daily.sh --dry-run`).
   Só exportar, sem coletar: `PYTHONPATH=src .venv/bin/python -m snowfare export`.
2. Antes de qualquer commit manual, confira `git status`: só `docs/` pode entrar.
   Nunca `.env`, `*.db`, `logs/`, `reports/` (repositório público).
3. Mensagem de commit: `chore: atualiza preços AAAA-MM-DD`. Depois `git pull --rebase` e `git push origin main`.
4. Verifique o deploy:
   - `gh api repos/mlee-code/snow-fare-watch/pages/builds/latest -q .status` até `built`
   - `curl -s https://mlee-code.github.io/snow-fare-watch/data/summary.json | head -c 200` deve mostrar o `generated_at` novo.
