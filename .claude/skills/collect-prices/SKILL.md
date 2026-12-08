---
name: collect-prices
description: Roda a coleta de preços do snow-fare-watch e valida os dados salvos no SQLite. Use quando pedirem para coletar, atualizar ou checar preços.
---

# Coletar preços

1. Confira a configuração (não altere origem/destinos aqui; isso é só no `config.env`):
   `PYTHONPATH=src .venv/bin/python -m snowfare check`
   - `travelpayouts_token=VAZIO` → sem chave: use `--dry-run` ou peça para preencher o `.env`.
2. Colete:
   `PYTHONPATH=src .venv/bin/python -m snowfare collect` (ou `collect --dry-run`)
   - Código 0 = ok; 2 = config inválido; 3 = fonte falhou/sem ofertas.
3. Valide no banco (`data/prices.db`, ou `data/prices-dryrun.db` no dry-run):
   `sqlite3 data/prices.db "SELECT query_date, destination, COUNT(*), MIN(price) FROM prices WHERE query_date=(SELECT MAX(query_date) FROM prices) GROUP BY 2"`
   - Esperado: uma linha por destino com preço > 0. Destino sem linha = sem oferta na fonte (normal em rotas pouco buscadas).
4. Rode os testes se mexeu no código: `.venv/bin/python -m pytest -q`.

Nunca imprima ou commite o conteúdo do `.env`.
