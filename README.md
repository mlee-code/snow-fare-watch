# snow-fare-watch

Monitor de passagens baratas para ver neve. Todo dia ele busca voos de ida e volta saindo de um
aeroporto configurável (padrão **GYN**, Goiânia) para destinos de neve na América do Sul, no Canadá,
nos EUA e em outros lugares. Ele guarda o histórico, manda alertas no Telegram, gera planilha e
gráficos e publica uma página no GitHub Pages.

**Página:** https://mlee-code.github.io/snow-fare-watch/ (GitHub Pages, branch `main`, pasta `/docs`)

> **Por que não Amadeus?** A API Self-Service do Amadeus foi desativada em 17/07/2026 e só a versão
> Enterprise (com contrato) continua. A fonte padrão agora é a **Travelpayouts / Aviasales Data API**,
> que é gratuita. A coleta fica atrás de uma interface (`src/snowfare/providers/`), então dá para trocar
> por SerpApi, Kiwi etc. sem mexer no resto.

## 1. Chaves e segredos (`.env`)

O repositório é **público**. Os segredos ficam só no `.env`, que está no `.gitignore`.

```bash
cp .env.example .env
chmod 600 .env
```

- **TRAVELPAYOUTS_TOKEN**: crie uma conta gratuita em <https://www.travelpayouts.com>, abra
  *Tools → API* no painel e copie o token da API de dados.
- **TELEGRAM_BOT_TOKEN**: no Telegram, fale com o **@BotFather**, envie `/newbot` e copie o token.
- **TELEGRAM_CHAT_ID**: mande qualquer mensagem para o seu bot e abra
  `https://api.telegram.org/bot<TOKEN>/getUpdates`. O número em `"chat":{"id": ...}` é o chat id.
  Para testar: `PYTHONPATH=src .venv/bin/python -m snowfare test-telegram`.

## 2. O que buscar (`config.env`)

Tudo o que muda a busca fica no `config.env`, sem mexer no código:

| Campo | Exemplo | O que faz |
|---|---|---|
| `ORIGIN` | `GYN` | aeroporto de saída (IATA) |
| `MODE` | `fixed` / `discover` | `fixed` = só `DESTINATION_AIRPORTS`; `discover` = catálogo inteiro dos países |
| `DESTINATION_AIRPORTS` | `SCL,BRC,YVR` | destinos no modo `fixed` |
| `DESTINATION_COUNTRIES` | `CL,AR,CA,US` | países no modo `discover` (vazio = todos) |
| `TRAVEL_FROM` / `TRAVEL_TO` | `2026-12-15` / `2027-09-30` | janela da viagem |
| `TRIP_LENGTH_DAYS` | `7-14` | duração da viagem (mín-máx) |
| `ADULTS` | `1` | adultos (os preços são por pessoa) |
| `MAX_STOPS` | `2` | máximo de escalas por trecho |
| `CURRENCY` | `BRL` | moeda |
| `TARGET_PRICE` | `2500` | alerta quando o preço ficar abaixo disto |
| `ALERT_DROP_PCT` | `15` | alerta quando cair este % abaixo da média |
| `PROVIDER` | `travelpayouts` | fonte de preços (`mock` = dados de exemplo) |

Cada destino só é buscado nos seus meses de neve que caem dentro da janela: no Sul, jun-set; no
Norte, dez-mar. Os destinos ficam em `data/snow_destinations.json` (aeroporto, estação, meses de neve e
nota da neve). Para incluir um lugar novo, acrescente-o ali e coloque o código em `DESTINATION_AIRPORTS`.

Para conferir o que será buscado: `PYTHONPATH=src .venv/bin/python -m snowfare check`.

## 3. Rodar localmente

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt

scripts/run_daily.sh --dry-run --no-publish   # dados de exemplo, sem chaves e sem publicar
scripts/run_daily.sh --no-publish             # dados reais, sem publicar
.venv/bin/python -m pytest -q                 # testes
```

Comandos avulsos (`PYTHONPATH=src .venv/bin/python -m snowfare <comando> [--dry-run]`):
`check`, `collect`, `alerts`, `report`, `export`, `explain`, `test-telegram`.

O `--dry-run` usa dados de exemplo em um banco separado (`data/prices-dryrun.db`) e não manda alertas
de preço. A página mostra uma faixa amarela avisando que são dados de exemplo.

Saídas:
- `data/prices.db`: histórico completo em SQLite (fora do git)
- `reports/snow-fare-watch.xlsx` e `reports/charts/*.png`: planilha e gráficos (fora do git)
- `docs/data/summary.json` e `docs/data/history.json`: resumo público que alimenta a página

## 4. Job diário (VPS)

`scripts/run_daily.sh` faz, nesta ordem: **coleta → alertas no Telegram → planilha e gráficos →
exportação para `docs/data/` → commit e push**.

- Se a coleta ou a exportação falhar, **nada é publicado**: o erro vai para o log, um alerta de
  falha vai para o Telegram e o script sai com erro. Falhas nos alertas ou na planilha só geram aviso,
  e o site é atualizado mesmo assim.
- Um lock (`flock`) impede duas execuções ao mesmo tempo.
- O commit inclui só `docs/` (mensagem `chore: atualiza preços AAAA-MM-DD`) e só acontece quando há
  mudança. Depois vêm `git pull --rebase` e `git push` na `main`.
- O push usa o `gh` como gerenciador de credenciais (`gh auth setup-git`), sem pedir senha.

**Crontab instalado** (todo dia às 08:00, horário de Brasília):

```
CRON_TZ=America/Sao_Paulo
0 11 * * * /home/MLee/projects/snow-fare-watch/scripts/run_daily.sh >> /home/MLee/projects/snow-fare-watch/logs/cron.log 2>&1
```

O `cron` do Ubuntu ignora `CRON_TZ` e usa o relógio do sistema, que está em UTC. Por isso o horário
está em UTC: `0 11` = 08:00 em Brasília, já que o Brasil não tem horário de verão. A linha `CRON_TZ`
fica só como documentação (e passa a valer se a máquina usar `cronie`).

- **Logs:** `logs/run-AAAA-MM-DD.log` (detalhado, guardado por 30 dias) e `logs/cron.log` (uma linha
  por execução).
- **Rodar manualmente:** `scripts/run_daily.sh` (ou com `--dry-run`).
- **Mudar o horário:** `crontab -e` e troque `0 11` (minuto e hora, **em UTC** = Brasília + 3h). Ex.: `30 9` = 06:30 em Brasília.
- **Desligar:** `crontab -e` e apague (ou comente com `#`) a linha do `run_daily.sh`.

Se a máquina estiver desligada às 08:00, o job daquele dia não roda; ele volta no dia seguinte.

### Alternativa: GitHub Actions

`.github/workflows/daily.yml` roda o mesmo script na nuvem. Por padrão ele só roda manualmente, para
não duplicar com a VPS. Para usar:
1. Em *Settings → Secrets and variables → Actions*, crie `TRAVELPAYOUTS_TOKEN`, `TELEGRAM_BOT_TOKEN`
   e `TELEGRAM_CHAT_ID`.
2. Descomente o bloco `schedule` do workflow e remova a linha do crontab da VPS.

O histórico SQLite fica no cache do Actions, que pode ser apagado após 7 dias sem uso. Por isso a VPS é
a opção principal.

## 5. Página

https://mlee-code.github.io/snow-fare-watch/: melhor preço em destaque, ranking, filtros por país e
mês de ida, gráficos de flutuação, de melhor mês e de evolução, mapa dos destinos e data da última
atualização. É HTML/CSS/JS puro em `docs/`, com Chart.js e Leaflet via CDN, sem backend.

## Estrutura

```
config.env                 o que buscar (editável)
.env                       segredos (fora do git)
data/snow_destinations.json catálogo de destinos de neve
src/snowfare/              código (config, catálogo, storage, alertas, relatórios, export, CLI)
src/snowfare/providers/    fontes de preço (travelpayouts, mock)
scripts/run_daily.sh       job diário
docs/                      página do GitHub Pages (+ docs/data/*.json)
reports/                   planilha e gráficos gerados (fora do git)
tests/                     testes (pytest)
```

## Limitações conhecidas

- A Travelpayouts mostra preços **de buscas recentes de outros usuários (cache de até ~48h)**, não
  uma cotação ao vivo. O preço pode mudar na hora da compra, e rotas pouco buscadas saindo de GYN podem
  ficar sem oferta em alguns dias.
- Os preços são por pessoa. `ADULTS` aparece na página, mas não multiplica o valor.
- O parser da Travelpayouts foi testado com respostas de exemplo no formato documentado. A primeira
  coleta real deve ser conferida (`collect` + skill `collect-prices`).
