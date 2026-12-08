#!/usr/bin/env bash
# Execução diária do snow-fare-watch:
#   coleta → alertas (Telegram) → planilha e gráficos → JSON em docs/data/ → commit e push (GitHub Pages)
#
# Uso: scripts/run_daily.sh [--dry-run] [--no-publish]
#   --dry-run     dados de exemplo (sem chaves de API), banco separado data/prices-dryrun.db
#   --no-publish  não faz commit nem push
#
# Se a coleta ou a exportação falhar, nada é publicado: o erro vai para o log,
# um alerta é enviado ao Telegram e o script sai com código diferente de zero.
set -euo pipefail

REPO="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/.." && pwd -P)"
cd "$REPO"
export PATH="/usr/local/bin:/usr/bin:/bin:${PATH:-}"
export PYTHONPATH="$REPO/src"
export GIT_TERMINAL_PROMPT=0
export TZ=America/Sao_Paulo   # logs e datas no horário de Brasília
TODAY="$(TZ=America/Sao_Paulo date +%F)"

DRY_RUN=""
PUBLISH=1
for arg in "$@"; do
  case "$arg" in
    --dry-run) DRY_RUN="--dry-run" ;;
    --no-publish) PUBLISH=0 ;;
    -h|--help) sed -n '2,12p' "$0"; exit 0 ;;
    *) echo "opção desconhecida: $arg" >&2; exit 64 ;;
  esac
done

mkdir -p "$REPO/logs" "$REPO/data"
LOG="$REPO/logs/run-$TODAY.log"
ts() { date '+%Y-%m-%d %H:%M:%S'; }
log() { echo "$(ts) [run_daily] $*"; }

# --- impede duas execuções ao mesmo tempo
exec 9>"$REPO/data/run_daily.lock"
if ! flock -n 9; then
  echo "$(ts) [run_daily] outra execução em andamento; saindo" | tee -a "$LOG"
  exit 0
fi

# --- logs: tudo vai para logs/run-AAAA-MM-DD.log; no terminal, também aparece na tela.
#     fd 3 guarda a saída original (cron.log) para uma linha de resumo no final.
exec 3>&1
if [ -t 1 ]; then
  exec > >(tee -a "$LOG") 2>&1
else
  exec >>"$LOG" 2>&1
fi

# --- rotação: mantém 30 dias de logs diários e no máximo ~1 MB de cron.log
find "$REPO/logs" -name 'run-*.log' -type f -mtime +30 -delete || true
if [ -f "$REPO/logs/cron.log" ] && [ "$(stat -c %s "$REPO/logs/cron.log")" -gt 1048576 ]; then
  tail -n 2000 "$REPO/logs/cron.log" >"$REPO/logs/cron.log.tmp" && mv "$REPO/logs/cron.log.tmp" "$REPO/logs/cron.log"
fi

# --- carrega .env e config.env sem sobrescrever o que já veio do ambiente
#     (ordem de prioridade: ambiente > .env > config.env). Não usa eval nem source.
load_env_file() {
  local file="$1" line key val
  [ -f "$file" ] || return 0
  while IFS= read -r line || [ -n "$line" ]; do
    line="${line#"${line%%[![:space:]]*}"}"
    [[ -z "$line" || "$line" == \#* || "$line" != *=* ]] && continue
    key="${line%%=*}"; key="${key#export }"; key="${key// /}"
    val="${line#*=}"; val="${val%$'\r'}"
    [[ "$key" =~ ^[A-Z_][A-Z0-9_]*$ ]] || continue
    if [[ ${#val} -ge 2 && ( ( "${val:0:1}" == '"' && "${val: -1}" == '"' ) || ( "${val:0:1}" == "'" && "${val: -1}" == "'" ) ) ]]; then
      val="${val:1:${#val}-2}"
    fi
    if [ -z "${!key+x}" ]; then export "$key=$val"; fi
  done <"$file"
  return 0
}
load_env_file "$REPO/.env"
load_env_file "$REPO/config.env"

# --- venv do projeto, se existir
if [ -x "$REPO/.venv/bin/python" ]; then
  PY="$REPO/.venv/bin/python"
else
  PY="$(command -v python3)"
fi

STAGE="início"
SOFT_FAILURES=()

fail() {
  local stage="$1" rc="${2:-1}"
  trap - ERR
  log "ERRO na etapa '$stage' (código $rc). Nada foi publicado."
  # desfaz qualquer JSON exportado pela metade nesta execução
  git -C "$REPO" checkout -- docs/data 2>/dev/null || true
  "$PY" -m snowfare notify-failure $DRY_RUN --stage "$stage" \
    --message "Código $rc. Log: $LOG" || log "aviso: alerta de falha não enviado (Telegram não configurado ou fora do ar)"
  echo "$(ts) [run_daily] FALHOU na etapa '$stage' (código $rc). Log: $LOG" >&3
  exit "$rc"
}
trap 'fail "$STAGE" $?' ERR

# etapa obrigatória: se falhar, para tudo
run() {
  STAGE="$1"; shift
  log "▶ $STAGE"
  local rc=0
  "$@" || rc=$?
  [ "$rc" -eq 0 ] || fail "$STAGE" "$rc"
}

# etapa opcional: se falhar, avisa e continua (os dados coletados continuam válidos)
run_soft() {
  STAGE="$1"; shift
  log "▶ $STAGE"
  local rc=0
  "$@" || rc=$?
  if [ "$rc" -ne 0 ]; then
    log "aviso: etapa '$STAGE' falhou (código $rc); seguindo"
    SOFT_FAILURES+=("$STAGE")
    "$PY" -m snowfare notify-failure $DRY_RUN --stage "$STAGE" \
      --message "Código $rc. O site será atualizado mesmo assim. Log: $LOG" || true
  fi
}

publish() {
  local branch
  branch="$(git rev-parse --abbrev-ref HEAD)"
  if [ "$branch" != "main" ]; then
    log "o repositório está na branch '$branch', não na main; publicação cancelada"
    return 1
  fi
  git add -- docs/ || return 1
  # trava de segurança: só arquivos de docs/ e nada que pareça segredo ou banco de dados
  local staged
  staged="$(git diff --cached --name-only)"
  if echo "$staged" | grep -Ev '^docs/' | grep -q .; then
    log "há arquivos fora de docs/ preparados para commit; publicação cancelada:"; echo "$staged"
    return 1
  fi
  if echo "$staged" | grep -Eiq '(\.env|\.db|\.sqlite|secret|token|\.log)$'; then
    log "arquivo suspeito em docs/; publicação cancelada:"; echo "$staged"
    return 1
  fi
  if git diff --cached --quiet -- docs/; then
    log "sem mudanças em docs/; nada a publicar"
    return 0
  fi
  local msg="chore: atualiza preços $TODAY"
  [ -n "$DRY_RUN" ] && msg="$msg (dry-run)"
  git commit -q -m "$msg" -- docs/ || return 1
  if ! git pull -q --rebase --autostash origin main; then
    git rebase --abort 2>/dev/null || true
    log "git pull --rebase falhou (conflito?)"
    return 1
  fi
  git push -q origin main || return 1
  log "publicado: $(git rev-parse --short HEAD) → https://mlee-code.github.io/snow-fare-watch/"
}

log "=== snow-fare-watch ${DRY_RUN:-live} em $REPO (python: $PY) ==="
run      "coleta"      "$PY" -m snowfare collect $DRY_RUN
run_soft "alertas"     "$PY" -m snowfare alerts $DRY_RUN
run_soft "relatórios"  "$PY" -m snowfare report $DRY_RUN
run      "exportação"  "$PY" -m snowfare export $DRY_RUN
if [ "$PUBLISH" -eq 1 ]; then
  run "publicação" publish
else
  log "publicação desativada (--no-publish)"
fi

trap - ERR
if [ "${#SOFT_FAILURES[@]}" -gt 0 ]; then
  echo "$(ts) [run_daily] concluído com avisos (${SOFT_FAILURES[*]}). Log: $LOG" >&3
  log "=== concluído com avisos: ${SOFT_FAILURES[*]} ==="
  exit 1
fi
log "=== concluído com sucesso ==="
echo "$(ts) [run_daily] OK ${DRY_RUN:-live}. Log: $LOG" >&3
