---
name: explain-results
description: Resume em português, curto e para ler no celular, os melhores achados do snow-fare-watch (melhor preço, tendência, melhor mês, onde vale mais a pena). Use quando pedirem um resumo dos preços.
---

# Explicar os resultados

1. Gere os números: `PYTHONPATH=src .venv/bin/python -m snowfare explain`
   (acrescente `--dry-run` se ainda não houver coleta real; nesse caso avise que são dados de exemplo).
2. Responda em português, no máximo 6 linhas, sem tabela:
   - Melhor preço agora (destino, valor, datas).
   - Se algo está abaixo do preço-alvo ou no menor valor já visto.
   - Tendência dos últimos 7 dias (subindo/caindo) dos 2-3 mais baratos.
   - Mês de ida mais barato.
   - Onde vale mais a pena: pese preço e nota da neve (ex.: um pouco mais caro com neve 5/5 pode valer mais).
3. Valores no formato `R$ 2.595`. Não invente dados que não estejam na saída do comando.
